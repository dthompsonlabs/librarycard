# How it is built, and why

One Python package does everything. `librarycard` opens the app, and `librarycard mcp` serves one assistant. Both use the same SQLite file and the same search code.

## What happens when an assistant asks

1. The assistant starts its own `librarycard mcp` process, with its card's token in the environment.
2. Each call looks up the token's fingerprint. A cancelled or unknown card is refused, and the attempt is recorded.
3. Search runs with the card's ID inside the SQL query.
4. The documents used are stamped on the card, and the passages go back with their names, versions and pages.

## Where things are

| File | Job |
|---|---|
| [`search.py`](../src/librarycard/search.py) | The access rule, scoring and refusal |
| [`assistants.py`](../src/librarycard/assistants.py) | The four things an assistant can do |
| [`store.py`](../src/librarycard/store.py) | Documents, versions, cards and the record |
| [`documents.py`](../src/librarycard/documents.py) | Reads files, with PDFs in a separate process |
| [`security.py`](../src/librarycard/security.py) | Refuses other hosts, other websites and oversized requests |
| [`web/src`](../web/src) | The interface |

## Decisions

**A small ranking index instead of SQLite's own.** The built-in one counts words in documents the card can't read. Mine is about 60 lines and counts only what is allowed. The cost is that it understands less about language.

**Compare every vector instead of using a vector database.** An index can drop allowed results once hidden ones are filtered out. Comparing all of them is exact, and quick at this size. A library with hundreds of thousands of passages would need something else.

**One process for each assistant.** That is how local MCP servers work, and it means one assistant never holds another's card. A remote server would need sign-in and a security review of its own.

**Old versions stay readable but not searchable.** A citation from last month still opens the words it quoted. Deleting a document removes every version.
