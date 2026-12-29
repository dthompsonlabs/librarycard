"""The web API behind the pages."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from librarycard.config import Settings
from librarycard.library import Library
from librarycard.server import build

Id = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
PathId = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]
Name = Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$")]
FILE_NAME = r"^[^/\\:*?\"<>|\x00-\x1f]+$"
FileName = Annotated[str, Field(min_length=1, max_length=150, pattern=FILE_NAME)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NewCollection(Input):
    name: Name
    about: str = Field(default="", max_length=200)


class NewFile(Input):
    name: FileName
    content: str = Field(max_length=14_000_000)


class CardRules(Input):
    collections: list[Id] = Field(max_length=200)
    can_suggest: bool = False


class NewCard(CardRules):
    name: Name


class Question(Input):
    query: str = Field(min_length=1, max_length=500)
    as_cards: list[Id | None] = Field(default=[None], min_length=1, max_length=2)


class Decision(Input):
    accept: bool
    title: str = Field(default="", max_length=100)
    text: str = Field(default="", max_length=5000)

    @model_validator(mode="after")
    def _usable_note(self) -> Decision:
        if self.accept and not (self.text and re.fullmatch(FILE_NAME, self.title)):
            raise ValueError('The note needs some text, and a title without / \\ : * ? " < > or |')
        return self


class Meaning(Input):
    place: Literal["lmstudio", "ollama"] | None = None
    model: str = Field(default="", max_length=200)


def routes(library: Library) -> APIRouter:
    api = APIRouter()
    store = library.store

    @api.get("/library")
    def everything() -> dict[str, Any]:
        return {"collections": store.collections(), "documents": store.documents()}

    @api.post("/collections", status_code=201)
    def add_collection(body: NewCollection) -> dict[str, str]:
        return {"id": store.add_collection(body.name, body.about)}

    @api.delete("/collections/{identity}", status_code=204)
    def remove_collection(identity: PathId) -> None:
        store.remove_collection(identity)

    @api.post("/collections/{identity}/files", status_code=201)
    def add_file(identity: PathId, body: NewFile) -> dict[str, Any]:
        return library.add_file(identity, body.name, body.content)

    @api.get("/documents/{identity}")
    def document(identity: PathId, version: Annotated[int | None, Query(ge=1, le=2**31)] = None) -> dict[str, Any]:
        return store.document(identity, version)

    @api.delete("/documents/{identity}", status_code=204)
    def remove_document(identity: PathId) -> None:
        store.remove_document(identity)

    @api.post("/search")
    def search(body: Question) -> list[dict[str, Any]]:
        return [library.search(card, body.query) for card in body.as_cards]

    @api.get("/cards")
    def cards() -> dict[str, Any]:
        return {"cards": store.cards(), "data_dir": str(library.settings.data_dir.resolve())}

    @api.post("/cards", status_code=201)
    def add_card(body: NewCard) -> dict[str, str]:
        return store.add_card(body.name, body.collections, body.can_suggest)

    @api.put("/cards/{identity}", status_code=204)
    def change_card(identity: PathId, body: CardRules) -> None:
        store.change_card(identity, body.collections, body.can_suggest)

    @api.delete("/cards/{identity}", status_code=204)
    def revoke_card(identity: PathId) -> None:
        store.revoke_card(identity)

    @api.get("/suggestions")
    def suggestions() -> list[dict[str, Any]]:
        return store.suggestions()

    @api.post("/suggestions/{identity}", status_code=204)
    def decide(identity: PathId, body: Decision) -> None:
        store.decide(identity, body.accept, body.title, body.text)
        library.index_in_background()

    @api.get("/activity")
    def activity() -> list[dict[str, Any]]:
        return store.activity()

    @api.get("/meaning")
    def meaning() -> dict[str, Any]:
        return library.meaning()

    @api.put("/meaning", status_code=204)
    def set_meaning(body: Meaning) -> None:
        library.set_meaning(body.place, body.model)

    @api.get("/export.jsonl")
    def export() -> Response:
        name = 'attachment; filename="librarycard.jsonl"'
        return Response(store.export(), media_type="application/x-ndjson", headers={"content-disposition": name})

    return api


def create_app(settings: Settings | None = None, library: Library | None = None) -> FastAPI:
    settings = settings or Settings()
    core = library or Library(settings)

    def start() -> None:
        core.seed()
        core.index_in_background()  # carry on if the app was closed part way

    return build(settings, routes(core), start, core.close)
