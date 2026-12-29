"""What every page and API call shares: the request guard, clear errors and the built interface."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from librarycard import __version__
from librarycard.config import Settings
from librarycard.database import Conflict, NotFound
from librarycard.security import LocalGuard

STATIC = Path(__file__).parent / "static"


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def build(settings: Settings, api: APIRouter, start: Callable[[], None], stop: Callable[[], None]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        start()
        yield
        stop()

    app = FastAPI(
        title="LibraryCard", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None,
        openapi_url="/api/openapi.json",
    )  # fmt: skip
    app.add_middleware(LocalGuard, extra_hosts=settings.allowed_hosts)

    @app.exception_handler(NotFound)
    async def not_found(_: Request, error: NotFound) -> JSONResponse:
        return _error(404, "not_found", str(error))

    @app.exception_handler(Conflict)
    async def conflict(_: Request, error: Conflict) -> JSONResponse:
        return _error(409, "conflict", str(error))

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"] if part not in {"body", "path", "query"})
        message = first["msg"].removeprefix("Value error, ")
        return _error(422, "invalid", f"{where}: {message}" if where else message)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> JSONResponse:
        return _error(error.status_code, "http_error", str(error.detail))

    @app.exception_handler(Exception)
    async def unexpected(_: Request, __: Exception) -> JSONResponse:
        return _error(500, "unexpected", "Something went wrong inside LibraryCard. Your terminal has the details.")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    app.include_router(api, prefix="/api")

    if (STATIC / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def interface(path: str) -> Response:
            if path.startswith("api/"):
                return _error(404, "not_found", "There is nothing at this address")
            if path == "icon.svg":
                return FileResponse(STATIC / "icon.svg")
            return FileResponse(STATIC / "index.html", headers={"cache-control": "no-cache"})

    return app
