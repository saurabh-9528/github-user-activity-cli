"""Centralized exception hierarchy and exit-code constants."""

EXIT_SUCCESS: int = 0
EXIT_USAGE_ERROR: int = 1
EXIT_API_ERROR: int = 2
EXIT_NETWORK_ERROR: int = 3
EXIT_RESPONSE_ERROR: int = 4


class CLIError(Exception):
    """Base exception for expected GitHub User Activity CLI failures.

    Subclasses override ``exit_code`` to map each failure category to a
    standardized process exit code. The base class defaults to
    ``EXIT_USAGE_ERROR`` if raised directly.
    """

    exit_code: int = EXIT_USAGE_ERROR


class UsageError(CLIError):
    """Raised for invalid CLI arguments, missing input, or bad usernames."""

    exit_code: int = EXIT_USAGE_ERROR


class APIError(CLIError):
    """Raised for GitHub HTTP errors, rate limits, or server failures."""

    exit_code: int = EXIT_API_ERROR


class NetworkError(CLIError):
    """Raised for connectivity, DNS, TLS, redirect, or timeout failures."""

    exit_code: int = EXIT_NETWORK_ERROR


class ResponseFormatError(CLIError):
    """Raised for invalid JSON, bad payloads, or oversized responses."""

    exit_code: int = EXIT_RESPONSE_ERROR
