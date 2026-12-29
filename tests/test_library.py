from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable

import httpx
import pytest

from librarycard.assistants import Desk
from librarycard.database import Conflict, NotFound
from librarycard.library import Library
from librarycard.search import search
from tests.conftest import add, pdf


def test_the_same_name_becomes_a_new_version_and_the_old_one_is_not_searchable(library: Library) -> None:
    shelf = library.store.add_collection("Shared")
    first = add(library, shelf, "rules.md", "Lunch is at noon.")
    assert add(library, shelf, "rules.md", "Lunch is at noon.") == first
    assert library.store.document(first)["version"] == 1
    add(library, shelf, "rules.md", "Supper is at six.")
    assert not search(library.store, None, "lunch noon").hits
    assert search(library.store, None, "supper six").hits[0].version == 2
    assert library.store.document(first, 1)["text"] == "Lunch is at noon."
    assert library.store.document(first, 1)["current"] is False


def test_deleting_removes_every_trace(library: Library) -> None:
    shelf = library.store.add_collection("Shared")
    document = add(library, shelf, "zanzibar-plan.md", "The marmalade vault opens at dawn.")
    card = library.store.add_card("Reader", [shelf], False)["id"]
    library.set_meaning("lmstudio", "embed-small")
    library.index()
    library.store.record((card, "Reader"), "Searched", "vault", "read", [(document, "zanzibar-plan.md")])
    library.store.remove_document(document)
    assert not search(library.store, None, "marmalade vault").hits
    with pytest.raises(NotFound, match="was deleted"):
        library.store.document(document)
    assert library.store.activity()[0]["sources"] == [{"document_id": None, "name": "Deleted document"}]
    with library.store.db.connect() as db:
        for table in ("document", "version", "passage", "posting", "embedding"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0  # noqa: S608
    for file in library.settings.data_dir.iterdir():
        data = file.read_bytes()
        assert b"marmalade" not in data
        assert b"zanzibar" not in data


def test_pdf_pages_are_kept(library: Library) -> None:
    shelf = library.store.add_collection("Shared")
    add(library, shelf, "manual.pdf", pdf("Open the green valve first.", "Then press the orange button."))
    hit = search(library.store, None, "orange button").hits[0]
    assert (hit.page, hit.text) == (2, "Then press the orange button.")


@pytest.mark.parametrize(
    ("name", "data", "reason"),
    [
        ("a.exe", b"x", "Add a .txt"),
        ("a.txt", b"\xff\xfe\x00", "isn't plain text"),
        ("a.txt", b"  \n ", "No text was found"),
        ("a.pdf", b"hello", "isn't a PDF"),
        ("a.pdf", b"%PDF-1.4\nbroken", "damaged"),
        ("a.pdf", pdf(""), "may be a scan"),
        ("a.txt", b"x" * 2_000_001, "too much text"),
    ],
)
def test_unusable_files_are_refused_with_a_reason(library: Library, name: str, data: bytes, reason: str) -> None:
    shelf = library.store.add_collection("Shared")
    with pytest.raises(Conflict, match=reason):
        add(library, shelf, name, data)
    assert library.store.documents() == []


def test_hidden_characters_are_removed(library: Library) -> None:
    document = add(library, library.store.add_collection("Shared"), "a.txt", "safe\u202etxt\x00 here\r\nnext")
    assert library.store.document(document)["text"] == "safetxt here\nnext"


def test_tokens_are_never_stored(library: Library) -> None:
    token = library.store.add_card("Reader", [], False)["token"]
    assert library.store.card_for(token)
    with sqlite3.connect(library.store.db.path) as db:
        assert token not in "\n".join(db.iterdump())
    assert "token_hash" not in library.store.cards()[0]


def test_a_suggestion_is_saved_only_after_a_person_accepts_it(library: Library) -> None:
    shelf = library.store.add_collection("Shared")
    card = library.store.add_card("Reader", [shelf], True)["id"]
    assert library.store.suggest(card, "shared", "Gloves", "Wear nitrile gloves.")
    assert library.store.documents() == []
    waiting = library.store.suggestions()[0]
    library.store.decide(waiting["id"], True, "Glove rule", "Always wear nitrile gloves.")
    assert search(library.store, None, "nitrile").hits[0].document == "Glove rule.md"
    with pytest.raises(Conflict, match="already decided"):
        library.store.decide(waiting["id"], True, "Again", "x")


def test_a_card_cannot_suggest_outside_its_collections(library: Library) -> None:
    shelf, other = library.store.add_collection("Shared"), library.store.add_collection("Private")
    allowed = library.store.add_card("Reader", [shelf], True)["id"]
    silent = library.store.add_card("Silent", [shelf, other], False)["id"]
    assert not library.store.suggest(allowed, "Private", "x", "x")
    assert not library.store.suggest(allowed, "No such place", "x", "x")
    assert not library.store.suggest(silent, "Shared", "x", "x")
    library.store.revoke_card(allowed)
    assert not library.store.suggest(allowed, "Shared", "x", "x")


def test_search_by_meaning_respects_the_card_and_never_mixes_models(library: Library) -> None:
    shelf, other = library.store.add_collection("Shared"), library.store.add_collection("Private")
    add(library, shelf, "a.md", "Everyone gets a paid holiday.")
    add(library, other, "b.md", "The secret holiday is paid too.")
    card = library.store.add_card("Reader", [shelf], False)["id"]
    library.set_meaning("lmstudio", "embed-small")
    library.index()
    state = library.meaning()
    assert (state["ready"], state["total"]) == (2, 2)
    # "gibberish" matches no word, so only the meaning of "paid holiday" can find it.
    found = library.search(card, "gibberish nonsense unknown paid holiday")
    assert [hit["document"] for hit in found["hits"]] == ["a.md"]
    assert library.search(card, "secret zzz yyy")["hits"] == []
    with library.store.db.connect(write=True) as db:
        db.execute("UPDATE embedding SET model = 'another'")
    assert library.search(card, "gibberish nonsense unknown paid holiday")["hits"] == []
    library.set_meaning(None, "")
    assert library.meaning()["ready"] == 0


def test_a_stopped_model_server_falls_back_to_words(make_library: Callable[..., Library]) -> None:
    down = False

    def handler(request: httpx.Request) -> httpx.Response:
        if down:
            raise httpx.ConnectError("refused")
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.5]}]})

    library = make_library(handler)
    library.set_meaning("ollama", "embed")
    down = True
    add(library, library.store.add_collection("Shared"), "a.md", "The blue lamp.")
    found = library.search(None, "blue lamp")
    assert found["hits"]
    assert "Ollama is not running" in found["notice"]
    library.index()
    assert "Word search still works" in library.meaning()["problem"]
    with pytest.raises(Conflict, match="not running"):
        library.set_meaning("lmstudio", "x")


@pytest.mark.parametrize("body", [{"data": []}, {"data": [{"index": 0, "embedding": [0, 0]}]}, {"data": "x"}, [], {}])
def test_unusable_model_replies_are_refused(make_library: Callable[..., Library], body: object) -> None:
    library = make_library(lambda _: httpx.Response(200, json=body))
    with pytest.raises(Conflict):
        library.set_meaning("lmstudio", "embed")


def test_examples_load_once_and_export(examples: Library) -> None:
    examples.seed()
    assert len(examples.store.documents()) == 26
    assert len(examples.store.cards()) == 2
    rows = [json.loads(line) for line in examples.store.export().splitlines()]
    assert len(rows) == 26
    assert {row["collection"] for row in rows} == {"Handbook", "Projects", "Finance", "Personal"}
    refused = [row for row in examples.store.activity() if row["outcome"] == "nothing"]
    assert refused[0]["detail"] == "What margin do we aim for on bathrooms?"


def test_deleting_an_accepted_note_removes_the_suggestion_too(library: Library) -> None:
    shelf = library.store.add_collection("Shared")
    desk = Desk(library, library.store.add_card("Reader", [shelf], True)["token"])
    desk.suggest("Shared", "Quokka plan", "The quokka hides in the marmalade vault.")
    library.store.decide(library.store.suggestions()[0]["id"], True, "Quokka plan", "The quokka hides.")
    source = desk.search("quokka hides", 5)["results"][0]["source_id"]
    desk.read(source)
    library.store.remove_document(library.store.documents()[0]["id"])
    assert library.store.suggestions()[0]["title"] == "Deleted document"
    data = b"".join(file.read_bytes() for file in library.settings.data_dir.iterdir()).lower()
    assert b"marmalade" not in data
    assert b"quokka plan" not in data


def test_a_heading_built_to_waste_time_is_read_quickly(library: Library) -> None:
    started = time.perf_counter()
    add(library, library.store.add_collection("Shared"), "a.md", "# a" + " " * 400_000 + "b")
    assert time.perf_counter() - started < 5


def test_a_busy_card_does_not_push_out_another(library: Library, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("librarycard.store.ACTIVITY_KEPT", 3)
    quiet, busy = (library.store.add_card(name, [], False)["id"] for name in ("Quiet", "Busy"))
    library.store.record((quiet, "Quiet"), "Searched", "", "nothing")
    for _ in range(9):
        library.store.record((busy, "Busy"), "Searched", "", "nothing")
    assert [row["card_name"] for row in library.store.activity()] == ["Busy"] * 3 + ["Quiet"]


def test_suggestions_are_cleaned_before_review(library: Library) -> None:
    shelf = library.store.add_collection("Shared")
    desk = Desk(library, library.store.add_card("Reader", [shelf], True)["token"])
    assert "problem" in desk.suggest("Shared", "   ", "text")
    desk.suggest("Shared", "Rule\u202e", "safe\u202etxt")
    assert (library.store.suggestions()[0]["title"], library.store.suggestions()[0]["text"]) == ("Rule", "safetxt")
