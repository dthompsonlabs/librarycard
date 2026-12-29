"""Search that can only see what a card allows.

The list of allowed passages is worked out first, in SQL. Word counts, averages and
rankings are then built from that list alone. A document outside the card can't change
a score, an order or a count. Search time can still hint at how large the whole library is.
"""

from __future__ import annotations

import json
import math
import sqlite3
from array import array
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from operator import mul
from typing import Any

from librarycard.store import Store
from librarycard.text import terms

ALLOWED = """
WITH allowed AS MATERIALIZED (
  SELECT p.*, d.id AS document_id FROM document d
  JOIN version v ON v.document_id = d.id AND v.current = 1 JOIN passage p ON p.version_id = v.id
  WHERE :card IS NULL OR d.collection_id IN (
    SELECT k.collection_id FROM card_collection k JOIN card ON card.id = k.card_id
    WHERE k.card_id = :card AND card.revoked_at IS NULL)
)
"""
K1, B = 1.2, 0.75
WORDS_NEEDED = 0.5  # share of the question's word weight the best passage must hold
MEANING_NEEDED = 0.72  # closeness needed when the words alone do not match, set for nomic-embed-text-v1.5
MERGE = 60
POOL = 50


@dataclass(frozen=True)
class Hit:
    source_id: str
    document_id: str
    document: str
    collection: str
    version: int
    page: int | None
    heading: str
    start: int
    stop: int
    text: str
    matched: list[str]


@dataclass(frozen=True)
class Found:
    hits: list[Hit]
    reason: str  # why there is nothing, or empty

    def as_dict(self) -> dict[str, Any]:
        return {"hits": [asdict(hit) for hit in self.hits], "reason": self.reason}


def by_words(db: sqlite3.Connection, card: str | None, query: str) -> tuple[dict[str, float], float]:
    """BM25 scores for allowed passages, and how much of the question the best one covers."""
    wanted = Counter(terms(query))
    total, average = db.execute(f"{ALLOWED} SELECT count(*), avg(length) FROM allowed", {"card": card}).fetchone()  # noqa: S608  # nosec B608
    if not wanted or not total:
        return {}, 0.0
    rows = db.execute(
        f"{ALLOWED} SELECT a.id, a.length, t.term, t.count FROM allowed a JOIN posting t ON t.passage_id = a.id "  # noqa: S608  # nosec B608
        "WHERE t.term IN (SELECT value FROM json_each(:terms))",
        {"card": card, "terms": json.dumps(list(wanted))},
    ).fetchall()
    holding = Counter(row["term"] for row in rows)
    weight = {term: math.log(1 + (total - holding[term] + 0.5) / (holding[term] + 0.5)) for term in wanted}
    scores: dict[str, float] = defaultdict(float)
    covered: dict[str, float] = defaultdict(float)
    for row in rows:
        spread = K1 * (1 - B + B * row["length"] / average)
        scores[row["id"]] += weight[row["term"]] * row["count"] * (K1 + 1) / (row["count"] + spread)
        covered[row["id"]] += weight[row["term"]]
    best = max(scores, key=lambda key: (scores[key], key), default=None)
    return dict(scores), covered[best] / sum(weight.values()) if best else 0.0


def by_meaning(db: sqlite3.Connection, card: str | None, model: str, vector: list[float]) -> dict[str, float]:
    """Exact cosine closeness for allowed passages. Vectors from other models are never compared."""
    query = array("f", unit(vector))
    rows = db.execute(
        f"{ALLOWED} SELECT a.id, e.vector FROM allowed a JOIN embedding e ON e.passage_id = a.id WHERE e.model = :model",  # noqa: S608  # nosec B608
        {"card": card, "model": model},
    )
    scores = {}
    for row in rows:
        if len(row["vector"]) == len(query) * 4:
            scores[row["id"]] = sum(map(mul, query, array("f", row["vector"])))
    return scores


def unit(vector: list[float]) -> list[float]:
    size = math.sqrt(sum(value * value for value in vector))
    if not math.isfinite(size) or size == 0:
        raise ValueError("a vector must be finite and not zero")
    return [value / size for value in vector]


def search(
    store: Store, card: str | None, query: str, limit: int = 5,
    meaning: tuple[str, list[float]] | None = None, words: bool = True,
) -> Found:  # fmt: skip
    """Search as the owner (card is None) or as one card."""
    with store.db.connect() as db:
        lists: list[dict[str, float]] = []
        coverage = closeness = 0.0
        if words:
            scores, coverage = by_words(db, card, query)
            lists.append(scores)
        if meaning:
            near = by_meaning(db, card, *meaning)
            closeness = max(near.values(), default=0.0)
            lists.append(near)
        if coverage < WORDS_NEEDED and closeness < MEANING_NEEDED:
            return Found([], "Nothing here answers that reliably.")
        merged: dict[str, float] = defaultdict(float)
        for scores in lists:
            for place, key in enumerate(sorted(scores, key=lambda item: (-scores[item], item))[:POOL]):
                merged[key] += 1 / (MERGE + place)
        order = sorted(merged, key=lambda item: (-merged[item], item))[:limit]
        return Found([hit for key in order if (hit := fetch(db, card, key, query))], "")


def fetch(db: sqlite3.Connection, card: str | None, source_id: str, query: str = "") -> Hit | None:
    """One passage, through the same rule. A hidden passage and a made-up one look the same."""
    row = db.execute(
        f"{ALLOWED} SELECT a.*, d.name, c.name AS collection, v.number, "  # noqa: S608  # nosec B608
        "substr(v.text, a.start + 1, a.stop - a.start) AS text FROM allowed a JOIN document d ON d.id = a.document_id "
        "JOIN collection c ON c.id = d.collection_id JOIN version v ON v.id = a.version_id WHERE a.id = :id",
        {"card": card, "id": source_id},
    ).fetchone()
    if row is None:
        return None
    wanted = set(terms(query))
    matched = [word for word in dict.fromkeys(row["text"].split()) if wanted & set(terms(word))] if wanted else []
    return Hit(
        source_id=row["id"], document_id=row["document_id"], document=row["name"], collection=row["collection"],
        version=row["number"], page=row["page"], heading=row["heading"], start=row["start"], stop=row["stop"],
        text=row["text"], matched=[word.strip(".,;:!?()\"'") for word in matched][:20],
    )  # fmt: skip
