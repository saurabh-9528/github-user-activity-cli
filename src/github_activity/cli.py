"""Command-line interface for the GitHub User Activity CLI."""

import argparse
from collections.abc import Sequence
import sys
from typing import NoReturn, TextIO

from .errors import CLIError, EXIT_SUCCESS, UsageError
from .formatter import format_event
from .validation import validate_username

_PROGRAM_NAME = "github-activity"
_DESCRIPTION = "Fetch and display recent public GitHub activity."


def _write_line(text: str, stream: TextIO) -> None:
    """Write a single line safely without failing on limited encodings."""
    line = f"{text}\n"
    try:
        stream.write(line)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "ascii"
        safe_line = line.encode(encoding, errors="backslashreplace").decode(
            encoding
        )
        stream.write(safe_line)


def _has_unsupported_option(args: Sequence[str]) -> bool:
    """Return True if ``args`` has an option other than ``-h``/``--help``."""
    for arg in args:
        if arg == "--":
            break
        if arg in ("-h", "--help"):
            continue
        if arg.startswith("-") and arg != "-":
            return True
    return False


def _classify_parse_error(args: Sequence[str]) -> UsageError:
    """Return a clear, safe ``UsageError`` without echoing untrusted input."""
    if not args:
        return UsageError(
            "Missing required username argument. Use --help for usage."
        )
    if _has_unsupported_option(args):
        return UsageError("Unsupported option. Use --help for usage.")
    return UsageError(
        "Invalid or unexpected arguments. "
        "Provide a single username or use --help."
    )


class _CLIArgumentParser(argparse.ArgumentParser):
    """Argument parser that raises safe ``UsageError`` on parse failures."""

    def error(self, message: str) -> NoReturn:
        raise UsageError("Invalid command-line arguments. Use --help for usage.")


def _build_parser() -> _CLIArgumentParser:
    """Build the CLI argument parser with consistent plain-text behavior."""
    parser_kwargs: dict[str, object] = {
        "prog": _PROGRAM_NAME,
        "description": _DESCRIPTION,
        "allow_abbrev": False,
    }
    if sys.version_info >= (3, 14):
        parser_kwargs["color"] = False

    parser = _CLIArgumentParser(**parser_kwargs)  # type: ignore[arg-type]
    parser.add_argument("username", help="GitHub username")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the GitHub User Activity CLI and return a standardized exit code.

    Args:
        argv: Optional list of command-line arguments excluding the program
            name. When ``None``, ``argparse`` reads from ``sys.argv[1:]``.

    Returns:
        Standardized integer exit code (0 success/empty, 1 usage/validation,
        2 API/HTTP error, 3 network error, 4 response format error).
    """
    raw_args = sys.argv[1:] if argv is None else argv
    parser = _build_parser()
    try:
        try:
            args = parser.parse_args(argv)
        except SystemExit as exc:
            if exc.code == EXIT_SUCCESS:
                return EXIT_SUCCESS
            raise
        except UsageError as exc:
            raise _classify_parse_error(raw_args) from exc

        username = validate_username(args.username)
        # Lazy import avoids ~230 ms of networking imports on help/usage paths.
        from .client import fetch_events

        events = fetch_events(username)
        if not events:
            try:
                _write_line(
                    f"No recent public activity found for {username}.",
                    sys.stdout,
                )
            except BrokenPipeError:
                return EXIT_SUCCESS
            return EXIT_SUCCESS

        lines = [format_event(event) for event in events]
    except CLIError as exc:
        _write_line(f"Error: {exc}", sys.stderr)
        return exc.exit_code

    try:
        for line in lines:
            _write_line(line, sys.stdout)
        flush = getattr(sys.stdout, "flush", None)
        if callable(flush):
            flush()
    except BrokenPipeError:
        return EXIT_SUCCESS
    return EXIT_SUCCESS
