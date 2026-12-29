from __future__ import annotations

import base64
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from librarycard import cli
from librarycard.config import Settings


def test_a_card_from_start_to_finish(client: TestClient) -> None:
    shelf = client.post("/api/collections", json={"name": "Shared"}).json()["id"]
    file = {"name": "a.md", "content": base64.b64encode(b"The blue lamp is in the hall.").decode()}
    document = client.post(f"/api/collections/{shelf}/files", json=file).json()["id"]
    card = client.post("/api/cards", json={"name": "Reader", "collections": []}).json()
    assert card["token"].startswith("lc_")
    owner, reader = client.post("/api/search", json={"query": "blue lamp", "as_cards": [None, card["id"]]}).json()
    assert owner["hits"][0]["matched"] == ["blue", "lamp"]
    assert reader["hits"] == []
    assert client.put(f"/api/cards/{card['id']}", json={"collections": [shelf]}).status_code == 204
    assert client.post("/api/search", json={"query": "blue lamp", "as_cards": [card["id"]]}).json()[0]["hits"]
    assert client.get(f"/api/documents/{document}").json()["text"].startswith("The blue")
    assert client.delete(f"/api/collections/{shelf}").status_code == 409
    assert client.delete(f"/api/documents/{document}").status_code == 204
    assert client.delete(f"/api/collections/{shelf}").status_code == 204
    assert client.delete(f"/api/cards/{card['id']}").status_code == 204
    assert client.put(f"/api/cards/{card['id']}", json={"collections": []}).status_code == 409
    assert card["token"] not in client.get("/api/cards").text
    for path in ("/api/suggestions", "/api/activity", "/api/meaning", "/api/export.jsonl", "/api/library"):
        assert client.get(path).status_code == 200


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"host": "evil.example"}, 403),
        ({"origin": "https://evil.example"}, 403),
        ({"origin": "null"}, 403),
        ({"sec-fetch-site": "cross-site"}, 403),
        ({"content-type": "text/plain"}, 415),
        ({"content-length": "99999999"}, 413),
    ],
)
def test_other_sites_cannot_use_the_app(client: TestClient, headers: dict[str, str], status: int) -> None:
    reply = client.post(
        "/api/collections", content='{"name": "x"}', headers={"content-type": "application/json"} | headers
    )
    assert reply.status_code == status
    assert client.get("/api/library").json()["collections"] == []


def test_replies_carry_a_strict_content_policy(client: TestClient) -> None:
    policy = client.get("/api/health").headers["content-security-policy"]
    assert "default-src 'none'" in policy
    assert "unsafe" not in policy


@pytest.mark.parametrize("name", ["../a.md", "a\\b.md", "C:a.md", "", "a\nb.md"])
def test_file_names_cannot_be_paths(client: TestClient, name: str) -> None:
    shelf = client.post("/api/collections", json={"name": "Shared"}).json()["id"]
    assert client.post(f"/api/collections/{shelf}/files", json={"name": name, "content": "eA=="}).status_code == 422
    damaged = client.post(f"/api/collections/{shelf}/files", json={"name": "a.md", "content": "%%%"})
    assert damaged.status_code == 409


def test_an_unexpected_problem_hides_its_details(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    quiet = TestClient(client.app, base_url="http://127.0.0.1:4401", raise_server_exceptions=False)
    monkeypatch.setattr("librarycard.store.Store.cards", lambda _: 1 / 0)
    reply = quiet.get("/api/cards")
    assert reply.status_code == 500
    assert "ZeroDivision" not in reply.text


@pytest.mark.parametrize("address", ["https://models.example/v1", "http://10.0.0.5:1234", "file:///etc"])
def test_model_servers_must_be_on_this_computer(address: str) -> None:
    with pytest.raises(ValueError, match="loopback"):
        Settings(_env_file=None, lmstudio_url=address)


def test_the_command_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: object
) -> None:
    monkeypatch.setenv("LIBRARYCARD_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("LIBRARYCARD_TOKEN", raising=False)
    with pytest.raises(SystemExit) as stop:
        cli.main(["mcp"])
    assert stop.value.code == 2
    assert "LIBRARYCARD_TOKEN" in capsys.readouterr().err
    cli.main(["measure"])
    assert '"leaks": 0' in capsys.readouterr().out
    monkeypatch.setenv("LIBRARYCARD_LMSTUDIO_URL", "http://example.com")
    with pytest.raises(SystemExit):
        cli.main(["--no-browser"])
    assert "example.com" not in capsys.readouterr().err


def test_the_server_starts_when_the_port_is_free(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    started: list[int] = []
    monkeypatch.setenv("LIBRARYCARD_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cli.uvicorn, "run", lambda *_, port, **__: started.append(port))
    monkeypatch.setattr(cli, "create_app", lambda _: None)
    monkeypatch.setattr(cli, "STATIC", tmp_path)
    (tmp_path / "index.html").touch()
    monkeypatch.setattr(cli, "_port_in_use", lambda _: False)
    cli.main(["--no-browser", "--port", "4999"])
    assert started == [4999]
    monkeypatch.setattr(cli, "_port_in_use", lambda _: True)
    with pytest.raises(SystemExit):
        cli.main(["--no-browser"])


def test_redirects_are_not_followed(library: object) -> None:
    from librarycard.models import Models

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        return httpx.Response(302, headers={"location": "http://evil.example/"})

    models = Models(Settings(_env_file=None), httpx.MockTransport(handler))
    assert not any(row["ready"] for row in models.available())
    assert set(seen) == {"127.0.0.1"}
