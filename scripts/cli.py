#!/usr/bin/env python3
"""Small helpers for machine-readable command line tools.

All workflow tools emit JSON by default. Human-readable text is available with
``--format text``. Successful commands emit::

    {"ok": true, "tool": "...", "data": {...}}

Failures emit::

    {"ok": false, "tool": "...", "error": {"type": "...", "message": "..."}}
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any


def print_json(payload: dict[str, Any], pretty: bool = False) -> None:
    if pretty:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            json.dumps(
                payload,
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )


def success(tool: str, data: Any, warnings: list[str] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": True, "tool": tool, "data": data}
    if warnings:
        payload["warnings"] = warnings
    return payload


def failure(
    tool: str,
    error_type: str,
    message: str,
    details: Any = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {"type": error_type, "message": message}
    if details is not None:
        error["details"] = details
    return {"ok": False, "tool": tool, "error": error}


class JsonArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that reports usage errors as JSON."""

    def __init__(self, *args: Any, tool: str = "unknown", **kwargs: Any) -> None:
        self.tool = tool
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:  # type: ignore[override]
        print_json(failure(self.tool, "usage_error", message))
        raise SystemExit(2)


def add_output_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        choices=("json", "text"),
        default="json",
        help="output format (default: json)",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="indent JSON output",
    )


def add_common_output_options(parser: argparse.ArgumentParser) -> None:
    """Add --format/--pretty to a parser and all of its subparsers."""
    add_output_options(parser)
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for subparser in action.choices.values():
                add_output_options(subparser)


def emit_failure(
    tool: str,
    error_type: str,
    message: str,
    details: Any = None,
    exit_code: int = 1,
) -> int:
    print_json(failure(tool, error_type, message, details))
    return exit_code


def read_json_input(path: str) -> Any:
    if path == "-":
        return json.load(sys.stdin)
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
