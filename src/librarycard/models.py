"""The only code that talks to a model server. It can reach this computer and nothing else."""

from __future__ import annotations

from typing import Any, Literal

import httpx

from librarycard.config import Settings

Place = Literal["lmstudio", "ollama"]
NAMES: dict[Place, str] = {"lmstudio": "LM Studio", "ollama": "Ollama"}


class ModelError(Exception):
    """The model could not give a usable reply. The message is safe to show."""


class Models:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self._urls: dict[Place, str] = {"lmstudio": settings.lmstudio_url, "ollama": settings.ollama_url}
        self._timeout = settings.request_timeout
        # Redirects and proxies are off, so a request can only go to the address in your settings.
        self._client = httpx.Client(transport=transport, follow_redirects=False, trust_env=False)

    def close(self) -> None:
        self._client.close()

    def available(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for place, url in self._urls.items():
            row: dict[str, Any] = {"id": place, "name": NAMES[place], "ready": False, "chat": [], "embedding": []}
            try:
                response = self._client.get(f"{url}/models", timeout=2)
                response.raise_for_status()
                names = sorted(str(item["id"])[:200] for item in response.json()["data"])[:200]
                row["embedding"] = [name for name in names if "embed" in name.lower()]
                row["chat"] = [name for name in names if "embed" not in name.lower()]
                row["ready"] = True
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                pass
            found.append(row)
        return found

    def _post(self, place: Place, path: str, body: dict[str, Any]) -> dict[str, Any]:
        name = NAMES[place]
        try:
            response = self._client.post(f"{self._urls[place]}{path}", json=body, timeout=self._timeout)
        except httpx.TimeoutException:
            raise ModelError(f"{name} did not finish within {self._timeout:.0f} seconds") from None
        except httpx.HTTPError:
            raise ModelError(f"{name} is not running") from None
        if response.status_code != 200:
            raise ModelError(f"{name} answered with status {response.status_code}")
        try:
            data = response.json()
        except ValueError:
            raise ModelError(f"{name} sent a reply that could not be read") from None
        if not isinstance(data, dict):
            raise ModelError(f"{name} sent a reply that could not be read")
        return data

    def embed(self, place: Place, model: str, texts: list[str]) -> list[list[float]]:
        data = self._post(place, "/embeddings", {"model": model, "input": texts})
        try:
            rows = sorted(data["data"], key=lambda row: row["index"])
            vectors = [[float(value) for value in row["embedding"]] for row in rows]
        except (KeyError, TypeError, ValueError):
            raise ModelError(f"{NAMES[place]} sent a reply that could not be read") from None
        if len(vectors) != len(texts) or not all(0 < len(vector) <= 8192 for vector in vectors):
            raise ModelError(f"{NAMES[place]} sent a reply that could not be read")
        return vectors
