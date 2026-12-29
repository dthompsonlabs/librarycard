# Security

## Report a problem

Please use [private vulnerability reporting](https://github.com/dthompsonlabs/librarycard/security/advisories/new) instead of a public issue. Only the latest release gets fixes.

## What is protected, and how

| Risk | Protection | Tested in |
|---|---|---|
| A card reads outside its collections | The rule is part of every search and read query. A hidden source and a made-up one get the same reply. | [`test_assistants.py`](tests/test_assistants.py) |
| Scores or order hint at hidden documents | Ranking counts only what the card may read | [`test_search.py`](tests/test_search.py) |
| A document tells an assistant to break the rules | Text can't change a permission, and assistants are told to treat it as reference material | [`test_assistants.py`](tests/test_assistants.py) |
| A card's token leaks from the app | 256 random bits, shown once, stored only as a SHA-256 fingerprint | [`test_library.py`](tests/test_library.py) |
| A file is hostile | Limits on size, pages, text and time. PDFs are read in a separate process, with a memory limit on Linux. | [`test_library.py`](tests/test_library.py) |
| An assistant fills the library with junk | Suggestions wait for a person, and each card can have 50 waiting | [`test_library.py`](tests/test_library.py) |
| Another website sends requests to the app | Host, Origin and Fetch Metadata checks before any other code runs | [`test_api.py`](tests/test_api.py) |
| Deleted text lingers | Every version, index entry, vector and mention of its name is removed, freed space is overwritten and the write log is cleared | [`test_library.py`](tests/test_library.py) |

## Checked on every change

- [Gitleaks](https://github.com/gitleaks/gitleaks) scans the full history for secrets.
- pip-audit and pnpm audit look for known vulnerabilities in dependencies.
- Bandit and CodeQL look for unsafe code.
- Build steps are pinned to exact versions, and jobs get the least access they need.
- Each release carries a signed record of how it was built.

## Not covered

- **Programs that can open your files.** The library is a normal, unencrypted file in your user folder. An assistant with permission to read files or run commands could open it directly, without a card. Don't give an assistant that access to the LibraryCard folder.
- **What an assistant does next.** Once it has read a passage, it can repeat it, and a cloud assistant sends it to its provider.
- **Whether an assistant obeys a trick.** A card limits what can be read. It can't stop an assistant from believing something false in a document it is allowed to read.
- **Questions stay in the record.** If an assistant quoted a document in a question, deleting the document doesn't change that question.
- **Tiny timing differences.** Searching a larger library takes a millisecond or two longer, even when the extra documents are hidden. That hints at size, not content.
- **Backups.** Copies made by backup software aren't removed when you delete a document.
- There is no sign-in, so keep the app on `127.0.0.1`. There has been no outside security audit.
