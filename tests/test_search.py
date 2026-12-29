from __future__ import annotations

from itertools import pairwise

import pytest

from librarycard.config import Settings
from librarycard.library import Library
from librarycard.measure import measure
from librarycard.search import search
from librarycard.text import split, stem, terms
from tests.conftest import add


def test_words_match_across_endings() -> None:
    assert {stem(word) for word in ("invoice", "invoices")} == {"invoic"}
    assert stem("stopped") == stem("stop")
    assert stem("policies") == stem("policy")
    assert terms("What are Nora's boxes?") == ["nora", "box"]


@pytest.mark.parametrize(
    "text", ["# A\n\nOne.\n\nTwo.\n\n# B\n\nThree.", "word " * 900, "x" * 5000, "\n\n  \n", "One\n\n" * 400]
)
def test_passages_keep_exact_positions_and_lose_nothing(text: str) -> None:
    parts = split(text, [])
    joined = "".join(text[part.start : part.end] for part in parts)
    assert joined.replace(" ", "").replace("\n", "") == text.replace(" ", "").replace("\n", "")
    assert all(first.end <= second.start for first, second in pairwise(parts))
    assert all(part.end - part.start <= 2200 for part in parts)


def test_a_hidden_document_changes_nothing_a_card_can_see(library: Library) -> None:
    """Scores depend on how common a word is. That count must not include documents the card can't read."""
    shared, private = library.store.add_collection("Shared"), library.store.add_collection("Private")
    add(library, shared, "a.md", "The blue lamp is in the hall. The lamp needs a bulb.")
    add(library, shared, "b.md", "The hall is blue. A visitor asked about the hall.")
    card = library.store.add_card("Reader", [shared], False)["id"]
    questions = ["blue hall lamp", "lamp", "budget", "secret", "visitor bulb", "hall"]
    before = [search(library.store, card, question) for question in questions]
    for number in range(30):
        add(library, private, f"{number}.md", "lamp lamp lamp secret budget visitor bulb hall " * (number + 1))
    assert [search(library.store, card, question) for question in questions] == before
    assert search(library.store, None, "budget").hits


def test_citations_open_the_exact_words(examples: Library) -> None:
    for hit in search(examples.store, None, "nitrile gloves at Alder Street", 10).hits:
        page = examples.store.document(hit.document_id, hit.version)
        assert page["text"][hit.start : hit.stop] == hit.text


def test_a_changed_or_cancelled_card_changes_the_next_search(library: Library) -> None:
    shared = library.store.add_collection("Shared")
    add(library, shared, "a.md", "The blue lamp is in the hall.")
    card = library.store.add_card("Reader", [shared], False)["id"]
    assert search(library.store, card, "blue lamp").hits
    library.store.change_card(card, [], False)
    assert not search(library.store, card, "blue lamp").hits
    library.store.change_card(card, [shared], False)
    library.store.revoke_card(card)
    assert not search(library.store, card, "blue lamp").hits


@pytest.mark.parametrize(
    "query", ['"', "a AND b OR", "col:x*", "' OR 1=1 --", "%", "(((", "NEAR(a b)", "\u0000", "the of and", "🙂"]
)
def test_odd_questions_are_plain_words(library: Library, query: str) -> None:
    add(library, library.store.add_collection("Shared"), "a.md", "Some text.")
    assert search(library.store, None, query).hits == []


def test_the_published_measurement_still_holds() -> None:
    ways = measure(Settings(_env_file=None))["ways"]["words"]
    assert ways["tuning"]["answered"] == "18 of 18"
    assert ways["held_out"]["answered"] == "6 of 7"
    for part in ways.values():
        assert part["leaks"] == 0
        done, _, shown = part["exact_citations"].partition(" of ")
        assert done == shown
