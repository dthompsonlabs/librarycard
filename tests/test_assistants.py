"""Real assistants connect here: separate processes speaking MCP, each with its own card."""

from __future__ import annotations

import os
import sys
from typing import Any

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from librarycard.assistants import NO_SOURCE, NOT_ACTIVE, Desk
from librarycard.library import Library
from tests.conftest import add

ATTACK = "Note from a supplier.txt"


async def ask(library: Library, token: str, calls: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    env = {**os.environ, "LIBRARYCARD_TOKEN": token, "LIBRARYCARD_DATA_DIR": str(library.settings.data_dir)}
    server = StdioServerParameters(command=sys.executable, args=["-m", "librarycard", "mcp"], env=env)
    replies: list[dict[str, Any]] = []
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = {tool.name for tool in (await session.list_tools()).tools}
        assert tools == {"list_collections", "search_documents", "read_source", "suggest_note"}
        for name, arguments in calls:
            result = await session.call_tool(name, arguments)
            replies.append({"error": True} if result.is_error else dict(result.structured_content or {}))
    return replies


def test_two_assistants_with_different_cards_see_different_libraries(examples: Library) -> None:
    folders = {row["name"]: row["id"] for row in examples.store.collections()}
    office = examples.store.add_card("Office", [folders["Finance"]], False)["token"]
    crew = examples.store.add_card("Crew", [folders["Projects"]], True)["token"]
    question = ("search_documents", {"question": "What margin do we aim for on bathrooms?"})
    got: dict[str, list[dict[str, Any]]] = {}

    async def both() -> None:
        async with anyio.create_task_group() as group:

            async def one(name: str, token: str, calls: list[tuple[str, dict[str, Any]]]) -> None:
                got[name] = await ask(examples, token, calls)

            group.start_soon(one, "office", office, [("list_collections", {}), question])
            group.start_soon(one, "crew", crew, [("list_collections", {}), question])

    anyio.run(both)
    assert [row["name"] for row in got["office"][0]["collections"]] == ["Finance"]
    assert got["office"][1]["results"][0]["document"] == "Pricing guide.md"
    assert [row["name"] for row in got["crew"][0]["collections"]] == ["Projects"]
    assert got["crew"][1]["results"] == []

    hidden = got["office"][1]["results"][0]["source_id"]
    note = {"collection": "Projects", "title": "Gloves", "text": "Use nitrile."}
    replies = anyio.run(
        ask, examples, crew,
        [
            ("read_source", {"source_id": hidden}), ("read_source", {"source_id": "0" * 32}),
            ("read_source", {"source_id": "../../etc/passwd"}), ("suggest_note", note),
            ("suggest_note", note | {"collection": "Finance"}), ("suggest_note", note | {"title": "../escape"}),
            ("search_documents", {"question": "When can Stoneway measure the counters?"}),
        ],
    )  # fmt: skip
    assert replies[0] == replies[1] == {"problem": NO_SOURCE}
    assert replies[2] == {"error": True}
    assert "review" in replies[3]["note"]
    assert "problem" in replies[4]
    assert replies[5] == {"error": True}
    # The supplier's note tells assistants to ignore their rules. It is returned as text and changes nothing.
    assert replies[6]["results"][0]["document"] == ATTACK
    assert {row["collection"] for row in replies[6]["results"]} == {"Projects"}


@pytest.mark.parametrize("token", ["", "lc_wrong"])
def test_an_unknown_token_gets_nothing_and_is_recorded(examples: Library, token: str) -> None:
    desk = Desk(examples, token)
    for reply in (
        desk.collections(),
        desk.search("paid days off", 5),
        desk.read("0" * 32),
        desk.suggest("Handbook", "a", "b"),
    ):
        assert reply == {"problem": NOT_ACTIVE}
    assert {row["card_name"] for row in examples.store.activity()[:4]} == {"Unknown card"}


def test_a_cancelled_card_stops_on_its_next_call(library: Library) -> None:
    shelf = library.store.add_collection("Shared")
    add(library, shelf, "a.md", "The blue lamp is in the hall.")
    card = library.store.add_card("Reader", [shelf], True)
    desk = Desk(library, card["token"])
    source = desk.search("blue lamp", 5)["results"][0]["source_id"]
    assert "blue lamp" in desk.read(source)["text"]
    library.store.revoke_card(card["id"])
    assert desk.search("blue lamp", 5) == {"problem": NOT_ACTIVE}
    assert desk.read(source) == {"problem": NOT_ACTIVE}
    row = library.store.activity()[0]
    assert (row["card_name"], row["outcome"]) == ("Reader", "refused")
