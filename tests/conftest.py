from __future__ import annotations

import base64
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from librarycard.app import create_app
from librarycard.config import Settings
from librarycard.library import Library
from librarycard.models import Models

WORDS = ["paid", "holiday", "blue", "secret"]


def model_server(request: httpx.Request) -> httpx.Response:
    """A stand-in embedding server. Each vector says which of four words the text holds."""
    import json

    if request.method == "GET":
        return httpx.Response(200, json={"data": [{"id": "embed-small"}, {"id": "chat"}]})
    texts = json.loads(request.content)["input"]
    rows = [
        {"index": i, "embedding": [0.01, *(float(word in text.lower()) for word in WORDS)]}
        for i, text in enumerate(texts)
    ]
    return httpx.Response(200, json={"data": rows})


@pytest.fixture
def make_library(tmp_path: Path) -> Iterator[Callable[..., Library]]:
    made: list[Library] = []

    def build(handler: Callable[[httpx.Request], httpx.Response] = model_server, samples: bool = False) -> Library:
        settings = Settings(_env_file=None, data_dir=tmp_path / f"data{len(made)}", samples=samples)
        library = Library(settings, Models(settings, httpx.MockTransport(handler)))
        made.append(library)
        return library

    yield build
    for library in made:
        library.close()


@pytest.fixture
def library(make_library: Callable[..., Library]) -> Library:
    return make_library()


@pytest.fixture
def examples(make_library: Callable[..., Library]) -> Library:
    library = make_library(samples=True)
    library.seed()
    return library


@pytest.fixture
def client(library: Library) -> Iterator[TestClient]:
    with TestClient(create_app(library.settings, library), base_url="http://127.0.0.1:4401") as value:
        yield value


def add(library: Library, collection: str, name: str, text: str | bytes) -> str:
    data = text if isinstance(text, bytes) else text.encode()
    return str(library.add_file(collection, name, base64.b64encode(data).decode())["id"])


def pdf(*pages: str) -> bytes:
    """The smallest honest PDF: one line of text for each page."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    kids = []
    for text in pages:
        stream = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        font = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objects)} 0 R "
            f"/Resources << /Font << /F1 {font} >> >> >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    body, offsets = "%PDF-1.4\n", []
    for number, text in enumerate(objects, 1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{text}\nendobj\n"
    table = "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    size = len(objects) + 1
    end = f"xref\n0 {size}\n0000000000 65535 f \n{table}trailer\n"
    end += f"<< /Size {size} /Root 1 0 R >>\nstartxref\n{len(body)}\n%%EOF"
    return (body + end).encode()
