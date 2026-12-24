"""Input validation and terminal text sanitization utilities."""

import re
from typing import Final

from .errors import UsageError

_MAX_USERNAME_LENGTH: Final[int] = 39

# GitHub username rules: 1-39 ASCII alphanumeric chars or single internal
# hyphens; no leading, trailing, or consecutive hyphens.
_USERNAME_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}",
    flags=re.ASCII,
)

# OSC sequences (7-bit ESC ] and 8-bit C1 0x9D), terminated by BEL, ST
# (ESC \ or 0x9C), or end of input/next escape introducer.
_OSC_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(?:\x1b\]|\x9d)[^\x07\x1b\x9c\x9d]*(?:\x07|\x1b\\|\x9c)?"
)

# CSI sequences (7-bit ESC [ and 8-bit C1 0x9B), including incomplete tails.
_CSI_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]?"
)

# Remaining simple two-character ESC sequences (e.g. ESC =, ESC M, ESC \).
_ESC_SEQ_PATTERN: Final[re.Pattern[str]] = re.compile(r"\x1b[@-Z\\-_]")

# Line/tab separators mapped to a single space to preserve single-line display.
_LINE_BREAK_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"[\t\n\r\u2028\u2029]"
)

# Remaining C0 controls, ASCII DEL, and C1 controls (including lone ESC).
_CONTROL_CHAR_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]"
)


def validate_username(username: str) -> str:
    """Validate a GitHub username without modifying its value.

    Args:
        username: Candidate GitHub username supplied by the caller.

    Returns:
        The original username string, unchanged, with original casing intact.

    Raises:
        UsageError: If ``username`` is not a string or violates GitHub
            username format rules.
    """
    if not isinstance(username, str):
        raise UsageError("Username must be a string.")

    if not username:
        raise UsageError("Username cannot be empty.")

    if len(username) > _MAX_USERNAME_LENGTH:
        raise UsageError("Username must be between 1 and 39 characters.")

    if _USERNAME_PATTERN.fullmatch(username) is None:
        raise UsageError(
            "Invalid GitHub username format. Use 1-39 ASCII letters, "
            "digits, or single internal hyphens."
        )

    return username


def sanitize_text(text: str) -> str:
    """Remove terminal control sequences and enforce single-line output.

    Strips ANSI OSC/CSI/ESC sequences (both 7-bit ESC-prefixed and 8-bit C1
    forms), removes C0/C1 control characters and DEL, and replaces tabs,
    carriage returns, newlines, and Unicode line/paragraph separators with
    spaces. Legitimate Unicode letters (e.g. Hindi), emojis, repository names,
    numbers, and punctuation are preserved.

    Args:
        text: Untrusted string (e.g. from the GitHub REST API).

    Returns:
        A single-line, terminal-safe string.

    Raises:
        TypeError: If ``text`` is not a string.
    """
    if not isinstance(text, str):
        raise TypeError("Text to sanitize must be a string.")

    cleaned = _OSC_PATTERN.sub("", text)
    cleaned = _CSI_PATTERN.sub("", cleaned)
    cleaned = _ESC_SEQ_PATTERN.sub("", cleaned)
    cleaned = _LINE_BREAK_PATTERN.sub(" ", cleaned)
    cleaned = _CONTROL_CHAR_PATTERN.sub("", cleaned)
    return cleaned
