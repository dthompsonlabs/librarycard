"""Application rules shared by the web page, the assistants' server and the command line."""

from __future__ import annotations

import base64
import binascii
import sqlite3
import threading
from array import array
from importlib import resources
from importlib.resources.abc import Traversable
from typing import Any, cast

from librarycard.config import Settings
from librarycard.database import Conflict, NotFound
from librarycard.documents import Unreadable, read
from librarycard.models import ModelError, Models, Place
from librarycard.search import Found, Hit, fetch, search, unit
from librarycard.store import Store

BATCH = 16
MEANING = "meaning"
ABOUT = {
    "Handbook": "How Harbor Lane Builders works",
    "Projects": "Briefs, notes and materials for each job",
    "Finance": "Prices, payments and cover",
    "Personal": "Nothing to do with work",
}


class Library:
    def __init__(self, settings: Settings, models: Models | None = None) -> None:
        self.settings = settings
        self.store = Store(settings.data_dir)
        self.models = models or Models(settings)
        self._indexing = threading.Lock()
        self._problem = ""
        self._closing = False

    def close(self) -> None:
        self._closing = True
        if self._indexing.acquire(timeout=5):  # let the current batch finish
            self._indexing.release()
        self.models.close()

    # Examples

    def seed(self) -> None:
        """Load the fictional library once, with two cards and a few real searches made through them."""
        if not self.settings.samples or self.store.setting("seeded"):
            return
        self.store.set_setting("seeded", True)
        if self.store.collections():
            return
        made = self.load_examples()
        writer = self.store.add_card("Writing assistant", [made["Handbook"], made["Projects"]], True)["id"]
        coder = self.store.add_card("Coding assistant", [made["Handbook"]], False)["id"]
        for card, name, question in (
            (coder, "Coding assistant", "How much can I spend without asking first?"),
            (writer, "Writing assistant", "What gloves should the crew wear at Alder Street?"),
            (coder, "Coding assistant", "What margin do we aim for on bathrooms?"),
            (writer, "Writing assistant", "When can Stoneway measure the counters?"),
            (writer, "Writing assistant", "How much budget should clients hold back for surprises?"),
        ):
            found = search(self.store, card, question, limit=1)
            sources = [(hit.document_id, hit.document) for hit in found.hits]
            self.store.record(
                (card, name), "Searched", question, "read" if sources else "nothing", sources, example=True
            )
        self.store.suggest(
            writer, "Projects", "Alder Street glove rule",
            "Use nitrile gloves at 218 Alder Street. Tom Nakamura has a severe reaction to latex.\n",
        )  # fmt: skip

    def load_examples(self) -> dict[str, str]:
        made = {}
        for folder in sorted(_folders(), key=lambda item: item.name):
            made[folder.name] = self.store.add_collection(folder.name, ABOUT.get(folder.name, ""))
            for file in sorted(folder.iterdir(), key=lambda item: item.name):
                self.store.add_document(made[folder.name], file.name, read(file.name, file.read_bytes()))
        return made

    # Documents

    def add_file(self, collection_id: str, name: str, content: str) -> dict[str, Any]:
        try:
            data = base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError):
            raise Conflict("The file arrived damaged. Try again.") from None
        try:
            parsed = read(name, data)
        except Unreadable as error:
            raise Conflict(f"{name}: {error}") from None
        result = self.store.add_document(collection_id, name, parsed)
        self.index_in_background()
        return result

    # Searching

    def _vector(self, query: str) -> tuple[str, list[float]] | None:
        choice = self.store.setting(MEANING)
        if not choice:
            return None
        vectors = self._embed(cast(Place, choice["place"]), choice["model"], [f"search_query: {query}"])
        return choice["model"], vectors[0]

    def search(self, card: str | None, query: str, limit: int = 5) -> dict[str, Any]:
        notice = ""
        try:
            meaning = self._vector(query)
        except ModelError as error:
            meaning, notice = None, f"Searched by words only. {error}."
        found: Found = search(self.store, card, query, limit, meaning)
        return found.as_dict() | {"notice": notice, "method": "words and meaning" if meaning else "words"}

    def read_source(self, card: str | None, source_id: str) -> Hit | None:
        with self.store.db.connect() as db:
            return fetch(db, card, source_id)

    # Search by meaning, which is optional and uses a model on this computer

    def _embed(self, place: Place, model: str, texts: list[str]) -> list[list[float]]:
        vectors = self.models.embed(place, model, texts)
        try:
            return [unit(vector) for vector in vectors]
        except ValueError:
            raise ModelError("The model sent a result that could not be used") from None

    def meaning(self) -> dict[str, Any]:
        choice = self.store.setting(MEANING)
        with self.store.db.connect() as db:
            total = db.execute("SELECT count(*) FROM passage").fetchone()[0]
            ready = _count_ready(db, choice["model"]) if choice else 0
        servers = self.models.available()
        return {"choice": choice, "total": total, "ready": ready, "problem": self._problem, "servers": servers}

    def set_meaning(self, place: Place | None, model: str) -> None:
        if place is None:
            self.store.set_setting(MEANING, None)
            with self.store.db.connect(write=True) as db:
                db.execute("DELETE FROM embedding")
            return
        try:
            self._embed(place, model, ["search_query: hello"])
        except ModelError as error:
            raise Conflict(str(error)) from None
        self.store.set_setting(MEANING, {"place": place, "model": model})
        self.index_in_background()

    def index_in_background(self) -> None:
        if self.store.setting(MEANING):
            threading.Thread(target=self.index, daemon=True).start()

    def index(self) -> None:
        """Give every current passage a vector. It can stop at any point and carry on later."""
        with self._indexing:
            self._problem = ""
            try:
                self._fill()
            except ModelError as error:
                self._problem = f"{error}. Word search still works."

    def _fill(self) -> None:
        while (
            not self._closing and (choice := self.store.setting(MEANING)) and (rows := self._missing(choice["model"]))
        ):
            texts = [f"search_document: {row['name']}\n{row['heading']}\n{row['text']}" for row in rows]
            vectors = self._embed(cast(Place, choice["place"]), choice["model"], texts)
            with self.store.db.connect(write=True) as db:
                if self.store.setting(MEANING) != choice:
                    continue  # turned off or changed while the model was working
                db.executemany(
                    "INSERT OR REPLACE INTO embedding SELECT id, ?, ? FROM passage WHERE id = ?",
                    [
                        (choice["model"], array("f", vector).tobytes(), row["id"])
                        for row, vector in zip(rows, vectors, strict=True)
                    ],
                )

    def _missing(self, model: str) -> list[sqlite3.Row]:
        with self.store.db.connect() as db:
            return db.execute(
                "SELECT p.id, p.heading, d.name, substr(v.text, p.start + 1, p.stop - p.start) AS text FROM passage p "
                "JOIN version v ON v.id = p.version_id JOIN document d ON d.id = v.document_id "
                "WHERE NOT EXISTS (SELECT 1 FROM embedding e WHERE e.passage_id = p.id AND e.model = ?) LIMIT ?",
                (model, BATCH),
            ).fetchall()


def _folders() -> list[Traversable]:
    return [item for item in resources.files("librarycard").joinpath("data/library").iterdir() if item.is_dir()]


def _count_ready(db: sqlite3.Connection, model: str) -> int:
    return int(db.execute("SELECT count(*) FROM embedding WHERE model = ?", (model,)).fetchone()[0])


__all__ = ["Conflict", "Library", "NotFound"]
