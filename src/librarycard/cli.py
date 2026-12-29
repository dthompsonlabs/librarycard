"""Command line: start the app and open it in a browser."""

from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import webbrowser

import uvicorn
from pydantic import ValidationError

from librarycard import __version__
from librarycard.app import create_app
from librarycard.assistants import serve as serve_assistant
from librarycard.config import Settings
from librarycard.library import Library
from librarycard.measure import measure
from librarycard.server import STATIC


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="librarycard", description="Give each AI assistant a library card that says which documents it may read."
    )
    parser.add_argument("--version", action="version", version=f"LibraryCard {__version__}")
    parser.add_argument("--port", type=int, default=4401, help="port to use (default: 4401)")
    parser.add_argument(
        "--host", default="127.0.0.1", choices=["127.0.0.1", "0.0.0.0"],  # noqa: S104  # nosec B104
        help="0.0.0.0 is for containers only; the app has no sign-in",
    )  # fmt: skip
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    commands = parser.add_subparsers(dest="command", title="commands")
    commands.add_parser("mcp", help="serve one AI assistant, using the card in LIBRARYCARD_TOKEN")
    test = commands.add_parser("measure", help="measure search on the example questions")
    test.add_argument("--place", choices=["lmstudio", "ollama"], help="also test search by meaning")
    test.add_argument("--model", default="", help="the embedding model to use")
    return parser


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        for item in error.errors(include_input=False, include_url=False):
            print(f"Setting LIBRARYCARD_{str(item['loc'][0]).upper()}: {item['msg']}", file=sys.stderr)
        raise SystemExit(2) from None


def _port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def serve(args: argparse.Namespace, settings: Settings) -> None:
    url = f"http://127.0.0.1:{args.port}"
    if _port_in_use(args.port):
        print(f"Port {args.port} is in use. LibraryCard may already be open at {url}", file=sys.stderr)
        raise SystemExit(1)
    if not (STATIC / "index.html").is_file():
        print("The interface has not been built. Run: pnpm --dir web build", file=sys.stderr)
        raise SystemExit(1)
    print(f"LibraryCard {__version__} is running at {url}\nPress Ctrl+C to stop.")
    if not args.no_browser:
        timer = threading.Timer(1.2, webbrowser.open, [url])
        timer.daemon = True
        timer.start()
    uvicorn.run(create_app(settings), host=args.host, port=args.port, log_level="warning", server_header=False)


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    settings = load_settings()
    if args.command == "mcp":
        serve_assistant(Library(settings))
    elif args.command == "measure":
        print(json.dumps(measure(settings, args.place, args.model), indent=2))
    else:
        serve(args, settings)
