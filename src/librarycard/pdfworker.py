"""Reads one PDF in its own process, so a hostile file can't hang or exhaust the app."""

from __future__ import annotations

import io
import json
import logging
import sys

MAX_PAGES = 300
MAX_TEXT = 2_000_000
MEMORY = 768 * 1024 * 1024


def main() -> None:
    try:
        import resource  # not on Windows, where the time limit still applies

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))  # type: ignore[attr-defined,unused-ignore]
    except ImportError:
        pass
    from pypdf import PdfReader

    logging.disable(logging.CRITICAL)
    try:
        reader = PdfReader(io.BytesIO(sys.stdin.buffer.read()))
        if reader.is_encrypted:
            result: dict[str, object] = {"problem": "This PDF has a password. Save a copy without one."}
        elif len(reader.pages) > MAX_PAGES:
            result = {"problem": f"This PDF has more than {MAX_PAGES} pages."}
        else:
            pages, size = [], 0
            for page in reader.pages:
                pages.append(page.extract_text() or "")
                size += len(pages[-1])
                if size > MAX_TEXT:
                    break
            result = {"pages": pages} if size <= MAX_TEXT else {"problem": "This PDF holds too much text."}
    except (Exception, MemoryError):
        result = {"problem": "This PDF is damaged or uses a feature that isn't supported."}
    sys.stdout.buffer.write(json.dumps(result).encode())


if __name__ == "__main__":
    main()
