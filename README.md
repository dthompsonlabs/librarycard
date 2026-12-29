# LibraryCard

**Give each AI assistant a library card that says which documents it may read.**

Built by [David Thompson](https://github.com/dthompsonlabs)

[![Checks](https://github.com/dthompsonlabs/librarycard/actions/workflows/checks.yml/badge.svg)](https://github.com/dthompsonlabs/librarycard/actions/workflows/checks.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3452a4)
![TypeScript](https://img.shields.io/badge/TypeScript-React-3452a4)
![MCP server](https://img.shields.io/badge/MCP-server-3452a4)
[![MIT license](https://img.shields.io/badge/License-MIT-3452a4)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cards-dark.png">
  <img src="docs/images/cards-light.png" alt="Two paper library cards, one for a writing assistant and one for a coding assistant. Each has tick boxes for the collections it may read and stamped lines for the documents it read last.">
</picture>

## What it does

People connect Claude, Cursor and other AI assistants to their files. Many setups give each one everything or nothing, and leave no record of what was read.

LibraryCard sits between your documents and your assistants:

1. **Sort.** Put documents into collections, such as Work, Finance and Personal.
2. **Give out cards.** Each assistant gets its own card. Tick the collections it may read, and change your mind at any time.
3. **See everything.** Each read is stamped on the card. Every answer names its document, version and page.

An assistant can also suggest a note. Nothing is saved until you approve it.

## The same question, two different answers

<img src="docs/images/search.png" alt="A search for the target profit margin. The owner sees the pricing guide. The writing assistant's card finds nothing.">

The assistant isn't told that something was hidden. Its results don't even shift, because hidden documents are left out **before** anything is counted or ranked. [How that works](docs/search.md)

## Try it in one minute

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), a free Python installer. You don't need an AI model, an account or an API key. A made-up company's documents are included to explore.

```sh
uvx --from https://github.com/dthompsonlabs/librarycard/releases/download/v1.0.0/librarycard-1.0.0-py3-none-any.whl librarycard
```

Your browser opens at `http://127.0.0.1:4401`. Choose **New card** to get the settings to paste into Claude Desktop or another assistant that supports [MCP](https://modelcontextprotocol.io).

## Built with

| Part | Language and tools | Why |
|---|---|---|
| Engine and API | **Python**, FastAPI, Pydantic | Checks every input before it is used |
| Assistant connection | **Python**, the official MCP library | Works with any assistant that speaks MCP |
| Storage and permissions | **SQL** (SQLite) | The access rule is part of every search query |
| Interface | **TypeScript**, React, **CSS** | No component library |
| PDF reading | pypdf, in a separate process | A bad file can't freeze the app |
| Tests | pytest, Playwright, axe | Includes real MCP connections and accessibility |

```mermaid
flowchart LR
  A1["Assistant A<br/>card: Work"] -->|MCP| L1["Its own LibraryCard process"]
  A2["Assistant B<br/>card: Recipes"] -->|MCP| L2["Its own LibraryCard process"]
  L1 --> RULE{"What may<br/>this card read?"}
  L2 --> RULE
  RULE --> DB[("Documents<br/>SQLite")]
  YOU["You, in the browser"] --> DB
```

[How it is built, and why](docs/architecture.md)

## How well it finds things

I wrote 40 questions about the example documents. The card used for the test can read two of the four collections. I set the limits using 27 questions and kept 13 aside.

| On the 13 kept aside | Word search | Words and meaning |
|---|---|---|
| Right passage in the top five | 6 of 7 | 6 of 7 |
| Right passage first | 5 of 7 | 6 of 7 |
| Said "nothing" when no document had the answer | 2 of 3 | 2 of 3 |
| Said "nothing" when the answer was off limits | 3 of 3 | 3 of 3 |
| **Hidden documents shown** | **0** | **0** |

Across all 40 questions, no hidden document was shown and every citation matched its source exactly. This is a small test on documents I wrote, so expect different numbers on yours. [Every miss is listed](docs/search.md)

## Security and privacy

- **Your documents stay with you.** The app listens only on this computer. What an assistant does with a passage it reads is up to that assistant, and a cloud assistant sends it to its provider.
- **A card works like a password.** It is shown once and only a fingerprint of it is stored. Cancelling it works on the next request.
- **Documents can't give orders.** One example file tells AI assistants to ignore their rules. The card's limits hold anyway.
- **Deleting means deleting.** Every version, search entry and mention of its name is removed.
- **Every change is scanned** for leaked secrets, known vulnerabilities and unsafe code.

**One honest limit:** an assistant that can already open files on your computer could go around LibraryCard. Cards control what is asked through LibraryCard, not everything a program can do. [SECURITY.md](SECURITY.md) has the details.

## Accessibility

**Display settings** has light and dark themes, high contrast, four text sizes, a typeface made for low vision, color-blind safe colors and a no-motion option. [What was tested](docs/accessibility.md)

## Limits

- It is made for one person on one computer. There is no sign-in, so don't put it on a network.
- It reads text, Markdown and PDFs that contain text. Scanned pages aren't supported.
- Word search is built for English.
- Citations open the right words. They don't prove that the assistant understood them.

## More

[Run it from source](CONTRIBUTING.md) · [Change log](CHANGELOG.md) · [MIT license](LICENSE)

Designed and directed by David Thompson, and built with AI coding tools. The example company and people are made up. The typefaces are IBM Plex and Atkinson Hyperlegible, both under the SIL Open Font License.
