"""Measure search on the forty example questions, through a card that allows two of the four collections."""

from __future__ import annotations

import json
import tempfile
import time
from importlib import resources
from pathlib import Path
from typing import Any, cast

from librarycard.config import Settings
from librarycard.library import MEANING, Library
from librarycard.models import Place
from librarycard.search import search


def _questions() -> dict[str, Any]:
    text = resources.files("librarycard").joinpath("data/questions.json").read_text(encoding="utf-8")
    return cast(dict[str, Any], json.loads(text))


def _score(
    library: Library, card: str, questions: list[dict[str, Any]], words: bool, choice: dict[str, str] | None
) -> dict[str, Any]:
    total = {"answer": 0, "none": 0, "locked": 0}
    right = {"answer": 0, "none": 0, "locked": 0}
    first = leaks = exact = shown = 0
    times: list[float] = []
    misses: list[str] = []
    allowed = {"Handbook", "Projects"}
    for item in questions:
        started = time.perf_counter()
        meaning = library._vector(item["question"]) if choice else None
        found = search(library.store, card, item["question"], 5, meaning, words)
        times.append((time.perf_counter() - started) * 1000)
        total[item["kind"]] += 1
        for hit in found.hits:
            shown += 1
            leaks += hit.collection not in allowed
            exact += library.store.document(hit.document_id, hit.version)["text"][hit.start : hit.stop] == hit.text
        if item["kind"] == "answer":
            ok = any(hit.document == item["document"] and item["phrase"] in hit.text for hit in found.hits)
            first += (
                bool(found.hits) and found.hits[0].document == item["document"] and item["phrase"] in found.hits[0].text
            )
        else:
            ok = not found.hits
        right[item["kind"]] += ok
        if not ok:
            misses.append(item["question"])
    times.sort()
    return {
        "answered": f"{right['answer']} of {total['answer']}", "answered_first": f"{first} of {total['answer']}",
        "refused_no_answer": f"{right['none']} of {total['none']}", "refused_locked": f"{right['locked']} of {total['locked']}",
        "leaks": leaks, "exact_citations": f"{exact} of {shown}", "typical_ms": round(times[len(times) // 2], 1), "missed": misses,
    }  # fmt: skip


def measure(settings: Settings, place: Place | None = None, model: str = "") -> dict[str, Any]:
    data = _questions()
    with tempfile.TemporaryDirectory(prefix="librarycard-", ignore_cleanup_errors=True) as folder:
        library = Library(settings.model_copy(update={"data_dir": Path(folder)}))
        made = library.load_examples()
        card = library.store.add_card("Reader", [made[name] for name in data["collections"]], False)["id"]
        ways: dict[str, tuple[bool, dict[str, str] | None]] = {"words": (True, None)}
        if place:
            choice = {"place": place, "model": model}
            library.store.set_setting(MEANING, choice)
            library.index()
            state = library.meaning()
            if state["ready"] != state["total"]:
                raise SystemExit(state["problem"] or "The model did not finish")
            ways |= {"meaning": (False, choice), "words and meaning": (True, choice)}
        result: dict[str, Any] = {"model": model or None, "questions": len(data["questions"]), "ways": {}}
        for name, (words, chosen) in ways.items():
            result["ways"][name] = {
                part: _score(library, card, [q for q in data["questions"] if q["held_out"] is held], words, chosen)
                for part, held in (("tuning", False), ("held_out", True))
            }
        library.close()
        return result
