"""Settings, read once from the environment or a local .env file."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOPBACK = {"127.0.0.1", "localhost", "::1", "host.docker.internal"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LIBRARYCARD_", env_file=".env", extra="ignore")

    data_dir: Path = Path.home() / "librarycard"
    samples: bool = True
    lmstudio_url: str = "http://127.0.0.1:1234/v1"
    ollama_url: str = "http://127.0.0.1:11434/v1"
    request_timeout: Annotated[float, Field(gt=0, le=1800)] = 180
    allowed_hosts: list[str] = []

    @field_validator("data_dir", mode="before")
    @classmethod
    def _blank_means_default(cls, value: object) -> object:
        return value or Path.home() / "librarycard"

    @field_validator("lmstudio_url", "ollama_url")
    @classmethod
    def _local_only(cls, value: str) -> str:
        """Model servers must be on this machine, so nothing you type ever leaves it."""
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or parts.hostname not in LOOPBACK:
            raise ValueError("model servers must use a loopback address such as 127.0.0.1")
        return value.rstrip("/")
