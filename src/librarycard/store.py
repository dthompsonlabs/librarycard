"""Collections, documents, cards and the reading record."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from librarycard.database import Conflict, Database, NotFound, new_id, now
from librarycard.documents import Content
from librarycard.text import split, terms

SCHEMA = """
CREATE TABLE IF NOT EXISTS collection (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, about TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS document (
  id TEXT PRIMARY KEY, collection_id TEXT NOT NULL REFERENCES collection (id), name TEXT NOT NULL COLLATE NOCASE,
  kind TEXT NOT NULL, UNIQUE (collection_id, name)
);
CREATE TABLE IF NOT EXISTS version (
  id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES document (id) ON DELETE CASCADE, number INTEGER NOT NULL,
  current INTEGER NOT NULL, sha256 TEXT NOT NULL, text TEXT NOT NULL, breaks TEXT NOT NULL, added_at TEXT NOT NULL,
  UNIQUE (document_id, number)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_current ON version (document_id) WHERE current = 1;
CREATE TABLE IF NOT EXISTS passage (
  id TEXT PRIMARY KEY, version_id TEXT NOT NULL REFERENCES version (id) ON DELETE CASCADE,
  start INTEGER NOT NULL, stop INTEGER NOT NULL, page INTEGER, heading TEXT NOT NULL, length INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS passage_version ON passage (version_id);
CREATE TABLE IF NOT EXISTS posting (
  passage_id TEXT NOT NULL REFERENCES passage (id) ON DELETE CASCADE, term TEXT NOT NULL, count INTEGER NOT NULL,
  PRIMARY KEY (passage_id, term)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS embedding (
  passage_id TEXT NOT NULL REFERENCES passage (id) ON DELETE CASCADE, model TEXT NOT NULL, vector BLOB NOT NULL,
  PRIMARY KEY (passage_id, model)
);
CREATE TABLE IF NOT EXISTS card (
  id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, token_hash TEXT NOT NULL UNIQUE,
  can_suggest INTEGER NOT NULL, created_at TEXT NOT NULL, revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS card_collection (
  card_id TEXT NOT NULL REFERENCES card (id) ON DELETE CASCADE,
  collection_id TEXT NOT NULL REFERENCES collection (id) ON DELETE CASCADE, PRIMARY KEY (card_id, collection_id)
);
CREATE TABLE IF NOT EXISTS suggestion (
  id TEXT PRIMARY KEY, card_id TEXT NOT NULL REFERENCES card (id) ON DELETE CASCADE,
  collection_id TEXT NOT NULL REFERENCES collection (id) ON DELETE CASCADE,
  title TEXT NOT NULL, text TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('waiting', 'accepted', 'refused')),
  created_at TEXT NOT NULL, decided_at TEXT, document_id TEXT REFERENCES document (id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS activity (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, card_id TEXT REFERENCES card (id) ON DELETE SET NULL,
  card_name TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK (outcome IN ('read', 'nothing', 'refused', 'saved')), example INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS activity_source (
  activity_id INTEGER NOT NULL REFERENCES activity (id) ON DELETE CASCADE,
  document_id TEXT REFERENCES document (id) ON DELETE SET NULL, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS setting (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
MAX_DOCUMENTS = 5000
MAX_WAITING = 50
ACTIVITY_KEPT = 1000  # for each card, so a busy one can't push out another's history
DELETED = "Deleted document"


def token_hash(token: str) -> str:
    # The token is 256 random bits, so a fast hash is enough. There is nothing to guess.
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, folder: Path) -> None:
        self.db = Database(folder, SCHEMA)

    # Collections and documents

    def collections(self) -> list[dict[str, Any]]:
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT c.*, (SELECT count(*) FROM document d WHERE d.collection_id = c.id) AS documents "
                "FROM collection c ORDER BY c.name"
            )
            return [dict(row) for row in rows]

    def add_collection(self, name: str, about: str = "") -> str:
        with self.db.connect(write=True) as db:
            if db.execute("SELECT 1 FROM collection WHERE name = ?", (name,)).fetchone():
                raise Conflict("You already have a collection with that name")
            identity = new_id()
            db.execute("INSERT INTO collection VALUES (?, ?, ?)", (identity, name, about))
            return identity

    def remove_collection(self, collection_id: str) -> None:
        with self.db.connect(write=True) as db:
            _one(db, "SELECT 1 FROM collection WHERE id = ?", collection_id, "That collection doesn't exist")
            if db.execute("SELECT 1 FROM document WHERE collection_id = ?", (collection_id,)).fetchone():
                raise Conflict("Delete the documents in this collection first")
            db.execute("DELETE FROM collection WHERE id = ?", (collection_id,))

    def documents(self) -> list[dict[str, Any]]:
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT d.id, d.name, d.kind, d.collection_id, v.number AS version, v.added_at, "
                "length(v.text) AS size, (SELECT count(*) FROM passage p WHERE p.version_id = v.id) AS passages "
                "FROM document d JOIN version v ON v.document_id = d.id AND v.current = 1 ORDER BY d.name"
            )
            return [dict(row) for row in rows]

    def add_document(self, collection_id: str, name: str, content: Content) -> dict[str, Any]:
        """Save a file. The same name in the same collection becomes a new version."""
        digest = hashlib.sha256(json.dumps([content.text, content.breaks]).encode()).hexdigest()
        with self.db.connect(write=True) as db:
            _one(db, "SELECT 1 FROM collection WHERE id = ?", collection_id, "That collection doesn't exist")
            return _save(db, collection_id, name, content, digest)

    def document(self, document_id: str, number: int | None = None) -> dict[str, Any]:
        with self.db.connect() as db:
            row = _one(
                db,
                "SELECT d.id, d.name, d.kind, d.collection_id, c.name AS collection, v.number AS version, v.current, "
                "v.text, v.breaks, v.added_at, (SELECT max(number) FROM version WHERE document_id = d.id) AS latest "
                "FROM document d JOIN collection c ON c.id = d.collection_id JOIN version v ON v.document_id = d.id "
                "WHERE d.id = ? AND CASE WHEN ? IS NULL THEN v.current = 1 ELSE v.number = ? END",
                document_id, "This document was deleted, or never existed", number, number,
            )  # fmt: skip
            return dict(row) | {"breaks": json.loads(row["breaks"]), "current": bool(row["current"])}

    def remove_document(self, document_id: str) -> None:
        """Remove every version, passage, index entry and vector, and its name from the reading record."""
        with self.db.connect(write=True) as db:
            _one(db, "SELECT 1 FROM document WHERE id = ?", document_id, "That document is already gone")
            db.execute("UPDATE activity_source SET name = ? WHERE document_id = ?", (DELETED, document_id))
            db.execute("UPDATE suggestion SET title = ? WHERE document_id = ?", (DELETED, document_id))
            db.execute("DELETE FROM document WHERE id = ?", (document_id,))
        with self.db.connect() as db:
            # Clear the write-ahead log too, so the deleted text doesn't linger in a side file.
            db.execute("COMMIT")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    # Cards

    def cards(self) -> list[dict[str, Any]]:
        with self.db.connect() as db:
            cards = [
                dict(row) for row in db.execute("SELECT * FROM card ORDER BY revoked_at IS NOT NULL, created_at, rowid")
            ]
            for card in cards:
                del card["token_hash"]
                card["can_suggest"] = bool(card["can_suggest"])
                allowed = db.execute("SELECT collection_id FROM card_collection WHERE card_id = ?", (card["id"],))
                card["collections"] = [row[0] for row in allowed]
                card["reads"] = [
                    dict(row)
                    for row in db.execute(
                        "SELECT a.at, a.example, s.name, s.document_id, a.id FROM activity a JOIN activity_source s "
                        "ON s.activity_id = a.id WHERE a.card_id = ? ORDER BY a.id DESC, s.rowid LIMIT 5",
                        (card["id"],),
                    )
                ]
            return cards

    def add_card(self, name: str, collections: list[str], can_suggest: bool) -> dict[str, str]:
        token = "lc_" + secrets.token_urlsafe(32)
        with self.db.connect(write=True) as db:
            if db.execute("SELECT 1 FROM card WHERE name = ?", (name,)).fetchone():
                raise Conflict("You already have a card with that name")
            identity = new_id()
            db.execute(
                "INSERT INTO card VALUES (?, ?, ?, ?, ?, NULL)", (identity, name, token_hash(token), can_suggest, now())
            )
            _set_collections(db, identity, collections)
        return {"id": identity, "token": token}

    def change_card(self, card_id: str, collections: list[str], can_suggest: bool) -> None:
        with self.db.connect(write=True) as db:
            card = _one(db, "SELECT revoked_at FROM card WHERE id = ?", card_id, "That card doesn't exist")
            if card["revoked_at"]:
                raise Conflict("This card was cancelled. Make a new one.")
            db.execute("UPDATE card SET can_suggest = ? WHERE id = ?", (can_suggest, card_id))
            _set_collections(db, card_id, collections)

    def revoke_card(self, card_id: str) -> None:
        with self.db.connect(write=True) as db:
            _one(db, "SELECT 1 FROM card WHERE id = ?", card_id, "That card doesn't exist")
            db.execute("UPDATE card SET revoked_at = coalesce(revoked_at, ?) WHERE id = ?", (now(), card_id))
            db.execute("DELETE FROM card_collection WHERE card_id = ?", (card_id,))
            db.execute("DELETE FROM suggestion WHERE card_id = ? AND status = 'waiting'", (card_id,))

    def card_for(self, token: str) -> sqlite3.Row | None:
        """Find the card for a token. A cancelled card is returned too, so its use can be recorded."""
        with self.db.connect() as db:
            row: sqlite3.Row | None = db.execute(
                "SELECT id, name, can_suggest, revoked_at FROM card WHERE token_hash = ?", (token_hash(token),)
            ).fetchone()
            return row

    # Suggestions

    def suggest(self, card_id: str, collection: str, title: str, text: str) -> bool:
        with self.db.connect(write=True) as db:
            row = db.execute(
                "SELECT c.id FROM collection c JOIN card_collection k ON k.collection_id = c.id "
                "JOIN card ON card.id = k.card_id AND card.can_suggest = 1 AND card.revoked_at IS NULL "
                "WHERE k.card_id = ? AND c.name = ?",
                (card_id, collection),
            ).fetchone()
            if row is None:
                return False
            waiting = "SELECT count(*) FROM suggestion WHERE card_id = ? AND status = 'waiting'"
            if db.execute(waiting, (card_id,)).fetchone()[0] >= MAX_WAITING:
                raise Conflict("Too many suggestions are already waiting for review")
            db.execute(
                "INSERT INTO suggestion VALUES (?, ?, ?, ?, ?, 'waiting', ?, NULL, NULL)",
                (new_id(), card_id, row["id"], title, text, now()),
            )
            return True

    def suggestions(self) -> list[dict[str, Any]]:
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT s.*, k.name AS card, c.name AS collection FROM suggestion s JOIN card k ON k.id = s.card_id "
                "JOIN collection c ON c.id = s.collection_id ORDER BY s.status = 'waiting' DESC, s.created_at DESC LIMIT 200"
            )
            return [dict(row) for row in rows]

    def decide(self, suggestion_id: str, accept: bool, title: str, text: str) -> None:
        """Accept a suggestion, with any edits, or refuse it. Only the first decision counts."""
        with self.db.connect(write=True) as db:
            row = _one(db, "SELECT * FROM suggestion WHERE id = ?", suggestion_id, "That suggestion doesn't exist")
            if row["status"] != "waiting":
                raise Conflict("This suggestion was already decided")
            document_id = None
            if accept:
                name = f"{title}.md"
                taken = "SELECT 1 FROM document WHERE collection_id = ? AND name = ?"
                if db.execute(taken, (row["collection_id"], name)).fetchone():
                    raise Conflict("A document with that title already exists. Change the title.")
                digest = hashlib.sha256(json.dumps([text, []]).encode()).hexdigest()
                document_id = _save(db, row["collection_id"], name, Content("markdown", text, []), digest)["id"]
            # The note now lives in the library, or nowhere. Keeping the first draft would outlive a deletion.
            db.execute(
                "UPDATE suggestion SET status = ?, decided_at = ?, title = ?, text = '', document_id = ? WHERE id = ?",
                ("accepted" if accept else "refused", now(), title or row["title"], document_id, suggestion_id),
            )

    # The reading record

    def record(
        self, card: tuple[str | None, str], action: str, detail: str, outcome: str,
        sources: list[tuple[str, str]] | None = None, example: bool = False,
    ) -> None:  # fmt: skip
        with self.db.connect(write=True) as db:
            row = db.execute(
                "INSERT INTO activity (at, card_id, card_name, action, detail, outcome, example) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (now(), *card, action, detail[:500], outcome, example),
            )
            db.executemany(
                "INSERT INTO activity_source SELECT ?, id, name FROM document WHERE id = ?",
                [(row.lastrowid, document) for document, _ in dict.fromkeys(sources or [])],
            )
            db.execute(
                "DELETE FROM activity WHERE card_id IS ? AND id <= "
                "(SELECT id FROM activity WHERE card_id IS ? ORDER BY id DESC LIMIT 1 OFFSET ?)",
                (card[0], card[0], ACTIVITY_KEPT),
            )

    def activity(self) -> list[dict[str, Any]]:
        with self.db.connect() as db:
            rows = [dict(row) for row in db.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 300")]
            for row in rows:
                sources = db.execute(
                    "SELECT document_id, name FROM activity_source WHERE activity_id = ?", (row["id"],)
                )
                row["sources"] = [dict(source) for source in sources]
            return rows

    # Settings and export

    def setting(self, key: str) -> Any:
        with self.db.connect() as db:
            row = db.execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def set_setting(self, key: str, value: Any) -> None:
        with self.db.connect(write=True) as db:
            db.execute("INSERT OR REPLACE INTO setting VALUES (?, ?)", (key, json.dumps(value)))

    def export(self) -> str:
        """Every current document as JSON Lines."""
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT c.name AS collection, d.name, v.number AS version, v.added_at, v.text FROM document d "
                "JOIN collection c ON c.id = d.collection_id JOIN version v ON v.document_id = d.id AND v.current = 1 "
                "ORDER BY c.name, d.name"
            )
            return "".join(json.dumps(dict(row), ensure_ascii=False) + "\n" for row in rows)


def _one(db: sqlite3.Connection, sql: str, identity: str, missing: str, *more: object) -> sqlite3.Row:
    row: sqlite3.Row | None = db.execute(sql, (identity, *more)).fetchone()
    if row is None:
        raise NotFound(missing)
    return row


def _set_collections(db: sqlite3.Connection, card_id: str, collections: list[str]) -> None:
    db.execute("DELETE FROM card_collection WHERE card_id = ?", (card_id,))
    for collection in dict.fromkeys(collections):
        _one(db, "SELECT 1 FROM collection WHERE id = ?", collection, "That collection doesn't exist")
        db.execute("INSERT INTO card_collection VALUES (?, ?)", (card_id, collection))


def _save(db: sqlite3.Connection, collection_id: str, name: str, content: Content, digest: str) -> dict[str, Any]:
    old = db.execute(
        "SELECT d.id, v.id AS version_id, v.number, v.sha256 FROM document d JOIN version v ON v.document_id = d.id "
        "AND v.current = 1 WHERE d.collection_id = ? AND d.name = ?",
        (collection_id, name),
    ).fetchone()
    if old and old["sha256"] == digest:
        return {"id": old["id"], "version": old["number"], "result": "unchanged"}
    if old is None and db.execute("SELECT count(*) FROM document").fetchone()[0] >= MAX_DOCUMENTS:
        raise Conflict(f"The library is full. The limit is {MAX_DOCUMENTS} documents.")
    document_id, number = (old["id"], old["number"] + 1) if old else (new_id(), 1)
    if old:
        # The old text stays for past citations, but nothing can find it by searching.
        db.execute("DELETE FROM passage WHERE version_id = ?", (old["version_id"],))
        db.execute("UPDATE version SET current = 0 WHERE id = ?", (old["version_id"],))
    else:
        db.execute("INSERT INTO document VALUES (?, ?, ?, ?)", (document_id, collection_id, name, content.kind))
    version_id = new_id()
    db.execute(
        "INSERT INTO version VALUES (?, ?, ?, 1, ?, ?, ?, ?)",
        (version_id, document_id, number, digest, content.text, json.dumps(content.breaks), now()),
    )
    for item in split(content.text, content.breaks):
        counts = Counter(terms(f"{name.rsplit('.', 1)[0]} {item.heading} {content.text[item.start : item.end]}"))
        page = 1 + sum(edge <= item.start for edge in content.breaks) if content.kind == "pdf" else None
        passage_id = new_id()
        row = (passage_id, version_id, item.start, item.end, page, item.heading, sum(counts.values()))
        db.execute("INSERT INTO passage VALUES (?, ?, ?, ?, ?, ?, ?)", row)
        db.executemany("INSERT INTO posting VALUES (?, ?, ?)", [(passage_id, *pair) for pair in counts.items()])
    return {"id": document_id, "version": number, "result": "updated" if old else "added"}
