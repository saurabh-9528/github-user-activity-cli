"""GitHub REST API client using only the Python standard library."""

from datetime import datetime, timezone
import email.utils
import http.client
import json
import socket
import ssl
import string
from typing import Any, Final
import urllib.error
import urllib.parse
import urllib.request

from .errors import APIError, NetworkError, ResponseFormatError
from .validation import validate_username

API_SCHEME: Final[str] = "https"
API_HOST: Final[str] = "api.github.com"
API_BASE_URL: Final[str] = f"{API_SCHEME}://{API_HOST}"
API_VERSION: Final[str] = "2026-03-10"
ACCEPT_HEADER: Final[str] = "application/vnd.github+json"
USER_AGENT: Final[str] = "github-activity-cli/1.0"
DEFAULT_PER_PAGE: Final[int] = 30
DEFAULT_PAGE: Final[int] = 1
DEFAULT_TIMEOUT_SECONDS: Final[float] = 10.0
MAX_RESPONSE_BYTES: Final[int] = 5 * 1024 * 1024
MAX_ERROR_BODY_BYTES: Final[int] = 64 * 1024

_MAX_RETRY_AFTER_SECONDS: Final[int] = 365 * 24 * 60 * 60
_MAX_RATE_LIMIT_INT_DIGITS: Final[int] = 20
_MAX_RATE_LIMIT_QUOTA: Final[int] = 10_000_000
_MAX_VALID_RESET_TIMESTAMP: Final[int] = 4_102_444_800  # 2100-01-01T00:00:00Z
_MAX_REDIRECTS: Final[int] = 5
_MAX_REDIRECT_REPEATS: Final[int] = 2

_SECONDARY_RATE_LIMIT_MARKERS: Final[tuple[str, ...]] = (
    "secondary rate limit",
    "abuse detection",
)

_HTTP_STATUS_MESSAGES: Final[dict[int, str]] = {
    400: "GitHub rejected the request as invalid (HTTP 400).",
    401: "GitHub authentication is required for this resource (HTTP 401).",
    404: "GitHub user not found. Check the username.",
    410: (
        "The requested GitHub API version or resource is no longer "
        "available (HTTP 410)."
    ),
    422: "GitHub could not process the request (HTTP 422).",
    500: (
        "GitHub encountered an internal server error. "
        "Please try again later."
    ),
    502: (
        "GitHub returned a bad gateway error (HTTP 502). "
        "Please try again later."
    ),
    503: "GitHub service is temporarily unavailable.",
    504: "GitHub gateway timed out (HTTP 504). Please try again later.",
}

_TRANSPORT_EXCEPTIONS: Final[tuple[type[BaseException], ...]] = (
    TimeoutError,
    socket.timeout,
    socket.gaierror,
    ssl.SSLError,
    http.client.HTTPException,
    ConnectionError,
    OSError,
)


def _close_quietly(resource: Any) -> None:
    """Close a response-like resource without masking active exceptions."""
    close = getattr(resource, "close", None)
    if callable(close):
        try:
            close()
        except OSError:
            pass


def _get_header(headers: Any, name: str) -> str | None:
    """Read an HTTP header value case-insensitively."""
    if headers is None:
        return None

    target = name.lower()
    items = getattr(headers, "items", None)
    if callable(items):
        try:
            for key, value in items():
                if isinstance(key, str) and key.lower() == target:
                    return value if isinstance(value, str) else None
        except (AttributeError, TypeError, ValueError):
            return None

    getter = getattr(headers, "get", None)
    if callable(getter):
        try:
            value = getter(name)
            return value if isinstance(value, str) else None
        except (AttributeError, TypeError, ValueError):
            return None

    return None


def _validate_redirect_url(newurl: str) -> None:
    """Validate that a redirect targets HTTPS on ``api.github.com``."""
    try:
        parsed = urllib.parse.urlsplit(newurl)
        port = parsed.port
        username = parsed.username
        password = parsed.password
    except ValueError as exc:
        raise NetworkError(
            "Unexpected redirect from GitHub API was rejected."
        ) from exc

    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme.lower() != API_SCHEME
        or host != API_HOST
        or port not in (None, 443)
        or username is not None
        or password is not None
    ):
        raise NetworkError(
            "Unexpected redirect from GitHub API was rejected."
        )


def _resolve_redirect_url(base_url: str, location: str) -> str:
    """Resolve and validate a redirect target URL without escaping errors."""
    try:
        parts = urllib.parse.urlsplit(location)
    except ValueError as exc:
        raise NetworkError(
            "Unexpected redirect from GitHub API was rejected."
        ) from exc

    if parts.scheme.lower() not in (API_SCHEME, ""):
        raise NetworkError(
            "Unexpected redirect from GitHub API was rejected."
        )

    path = parts.path if parts.path or not parts.netloc else "/"
    normalized = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, path, parts.query, parts.fragment)
    )
    quoted = urllib.parse.quote(
        normalized,
        encoding="iso-8859-1",
        safe=string.punctuation,
    )
    try:
        resolved = urllib.parse.urljoin(base_url, quoted)
    except ValueError as exc:
        raise NetworkError(
            "Unexpected redirect from GitHub API was rejected."
        ) from exc

    _validate_redirect_url(resolved)
    return resolved


class _SafeGitHubRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Allow bounded redirects only to HTTPS URLs on ``api.github.com``."""

    max_redirections = _MAX_REDIRECTS
    max_repeats = _MAX_REDIRECT_REPEATS

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        try:
            _validate_redirect_url(newurl)
        except NetworkError:
            _close_quietly(fp)
            raise
        return super().redirect_request(req, fp, code, msg, headers, newurl)

    def http_error_302(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
    ) -> Any:
        try:
            location = _get_header(headers, "Location")
            if location is None:
                location = _get_header(headers, "URI")
            if not location:
                raise NetworkError(
                    "Unexpected redirect from GitHub API was rejected."
                )

            newurl = _resolve_redirect_url(req.full_url, location)
            new_request = self.redirect_request(
                req, fp, code, msg, headers, newurl
            )
            if new_request is None:
                raise NetworkError(
                    "Unexpected redirect from GitHub API was rejected."
                )

            if hasattr(req, "redirect_dict"):
                visited = req.redirect_dict
                new_request.redirect_dict = visited
                if (
                    visited.get(newurl, 0) >= self.max_repeats
                    or len(visited) >= self.max_redirections
                ):
                    raise NetworkError("Too many redirects from GitHub API.")
            else:
                visited: dict[str, int] = {}
                req.redirect_dict = visited
                new_request.redirect_dict = visited

            visited[newurl] = visited.get(newurl, 0) + 1
        except NetworkError:
            _close_quietly(fp)
            raise

        # Close the redirect response without performing an unbounded read.
        _close_quietly(fp)
        timeout = getattr(req, "timeout", DEFAULT_TIMEOUT_SECONDS)
        return self.parent.open(new_request, timeout=timeout)

    http_error_301 = http_error_302
    http_error_303 = http_error_302
    http_error_307 = http_error_302
    http_error_308 = http_error_302


def _build_events_url(username: str) -> str:
    """Build the first-page public user events URL for a validated username."""
    quoted_user = urllib.parse.quote(username, safe="")
    query = urllib.parse.urlencode(
        {"per_page": DEFAULT_PER_PAGE, "page": DEFAULT_PAGE}
    )
    return f"{API_BASE_URL}/users/{quoted_user}/events?{query}"


def _build_request(url: str) -> urllib.request.Request:
    """Create an unauthenticated GET request with required API headers."""
    headers = {
        "Accept": ACCEPT_HEADER,
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": API_VERSION,
    }
    return urllib.request.Request(url, headers=headers, method="GET")


def _build_opener() -> urllib.request.OpenerDirector:
    """Create a local opener with verified TLS and restricted redirects."""
    ssl_context = ssl.create_default_context()
    https_handler = urllib.request.HTTPSHandler(context=ssl_context)
    return urllib.request.build_opener(
        https_handler,
        _SafeGitHubRedirectHandler(),
    )


def _reject_json_constant(value: str) -> Any:
    """Reject non-standard JSON constants such as NaN and Infinity."""
    raise ResponseFormatError("GitHub API returned malformed JSON.")


def _parse_non_negative_int(raw: str | None, max_value: int) -> int | None:
    """Parse a bounded non-negative ASCII integer header value safely."""
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped or len(stripped) > _MAX_RATE_LIMIT_INT_DIGITS:
        return None
    if not stripped.isascii() or not stripped.isdigit():
        return None
    value = int(stripped)
    if value > max_value:
        return None
    return value


def _format_utc(dt: datetime) -> str:
    """Format a timezone-aware datetime as a concise UTC timestamp string."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _format_reset_timestamp(raw: str | None) -> str | None:
    """Format a valid, future ``X-RateLimit-Reset`` Unix timestamp in UTC."""
    timestamp = _parse_non_negative_int(raw, _MAX_VALID_RESET_TIMESTAMP)
    if timestamp is None:
        return None
    try:
        reset_dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    if reset_dt <= datetime.now(tz=timezone.utc):
        return None
    return _format_utc(reset_dt)


def _format_retry_after(raw: str | None) -> str | None:
    """Format a valid ``Retry-After`` delay-seconds or HTTP-date header."""
    if raw is None:
        return None
    seconds = _parse_non_negative_int(raw, _MAX_RETRY_AFTER_SECONDS)
    if seconds is not None:
        if seconds == 0:
            return "Please try again shortly."
        unit = "second" if seconds == 1 else "seconds"
        return f"Try again in {seconds} {unit}."

    try:
        retry_dt = email.utils.parsedate_to_datetime(raw.strip())
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if retry_dt.tzinfo is None:
        return None
    now = datetime.now(tz=timezone.utc)
    retry_utc = retry_dt.astimezone(timezone.utc)
    if retry_utc <= now:
        return None
    if (retry_utc - now).total_seconds() > _MAX_RETRY_AFTER_SECONDS:
        return None
    return f"Try again after {_format_utc(retry_utc)}."


def _format_rate_limit_message(
    headers: Any,
    *,
    secondary: bool = False,
) -> str:
    """Build a safe, actionable rate-limit message from validated headers."""
    base = (
        "GitHub secondary rate limit exceeded."
        if secondary
        else "GitHub API rate limit exceeded."
    )
    parts = [base]

    retry_hint = _format_retry_after(_get_header(headers, "Retry-After"))
    if retry_hint is not None:
        parts.append(retry_hint)

    reset_time = _format_reset_timestamp(
        _get_header(headers, "X-RateLimit-Reset")
    )
    if reset_time is not None:
        parts.append(f"Quota resets at {reset_time}.")

    if retry_hint is None and reset_time is None:
        parts.append("Please try again later.")

    return " ".join(parts)


def _read_bounded_error_body(response: Any) -> bytes | None:
    """Read a bounded error body; return ``None`` if unavailable/oversized."""
    reader = getattr(response, "read", None)
    if not callable(reader):
        return None
    try:
        data = reader(MAX_ERROR_BODY_BYTES + 1)
    except (
        OSError,
        http.client.HTTPException,
        ValueError,
    ):
        return None
    if not isinstance(data, (bytes, bytearray)):
        return None
    if len(data) > MAX_ERROR_BODY_BYTES:
        return None
    return bytes(data)


def _is_secondary_rate_limit_body(raw_body: bytes | None) -> bool:
    """Inspect bounded GitHub error JSON for secondary rate-limit markers."""
    if not raw_body:
        return False
    try:
        decoded = raw_body.decode("utf-8")
        payload = json.loads(decoded, parse_constant=_reject_json_constant)
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        RecursionError,
        ResponseFormatError,
        ValueError,
    ):
        return False
    if not isinstance(payload, dict):
        return False
    message = payload.get("message")
    if not isinstance(message, str):
        return False
    lowered = message.lower()
    return any(marker in lowered for marker in _SECONDARY_RATE_LIMIT_MARKERS)


def _build_api_error_for_status(
    status: int,
    headers: Any,
    error_body: bytes | None = None,
) -> APIError:
    """Translate an HTTP status code and headers into an ``APIError``."""
    if status == 429:
        return APIError(_format_rate_limit_message(headers))

    if status == 403:
        remaining = _parse_non_negative_int(
            _get_header(headers, "X-RateLimit-Remaining"),
            _MAX_RATE_LIMIT_QUOTA,
        )
        if remaining == 0:
            return APIError(_format_rate_limit_message(headers))
        if _is_secondary_rate_limit_body(error_body):
            return APIError(
                _format_rate_limit_message(headers, secondary=True)
            )
        return APIError("GitHub denied access to this resource.")

    message = _HTTP_STATUS_MESSAGES.get(status)
    if message is not None:
        return APIError(message)

    return APIError(
        f"GitHub API returned an unexpected HTTP status ({status})."
    )


def _handle_http_error(exc: urllib.error.HTTPError) -> APIError:
    """Classify an ``HTTPError`` and ensure its response handle is closed."""
    error_body: bytes | None = None
    try:
        status = exc.code
        headers = exc.headers
        if status == 403:
            remaining = _parse_non_negative_int(
                _get_header(headers, "X-RateLimit-Remaining"),
                _MAX_RATE_LIMIT_QUOTA,
            )
            if remaining != 0:
                error_body = _read_bounded_error_body(exc)
        return _build_api_error_for_status(status, headers, error_body)
    finally:
        _close_quietly(exc)


def _translate_transport_error(exc: Any) -> NetworkError:
    """Translate a transport/socket/SSL exception or reason to NetworkError."""
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return NetworkError(
            "Request to GitHub API timed out. Please try again later."
        )
    if isinstance(exc, socket.gaierror):
        return NetworkError(
            "Could not resolve api.github.com. "
            "Check your DNS or internet connection."
        )
    if isinstance(exc, ssl.SSLCertVerificationError):
        return NetworkError(
            "TLS certificate verification failed when connecting to GitHub."
        )
    if isinstance(exc, ssl.SSLError):
        return NetworkError("Secure TLS connection to GitHub failed.")
    if isinstance(exc, http.client.RemoteDisconnected):
        return NetworkError("GitHub API closed the connection unexpectedly.")
    if isinstance(exc, http.client.IncompleteRead):
        return NetworkError(
            "Response from GitHub API was interrupted before completion."
        )
    if isinstance(exc, ConnectionRefusedError):
        return NetworkError("Connection to GitHub API was refused.")
    if isinstance(exc, ConnectionResetError):
        return NetworkError("Connection to GitHub API was reset.")
    if isinstance(exc, ConnectionError):
        return NetworkError("Connection to GitHub API failed.")
    if isinstance(exc, http.client.HTTPException):
        return NetworkError(
            "Unexpected HTTP communication error with GitHub API."
        )
    if isinstance(exc, OSError):
        return NetworkError("Network error while connecting to GitHub API.")
    return NetworkError("Network error while connecting to GitHub API.")


def _get_response_status(response: Any) -> int:
    """Extract and validate an integer HTTP status code from a response."""
    status = getattr(response, "status", None)
    if isinstance(status, int) and not isinstance(status, bool):
        return status
    getcode = getattr(response, "getcode", None)
    if callable(getcode):
        code = getcode()
        if isinstance(code, int) and not isinstance(code, bool):
            return code
    raise ResponseFormatError(
        "GitHub API returned an unexpected response format."
    )


def _read_bounded_body(response: Any) -> bytes:
    """Read at most ``MAX_RESPONSE_BYTES + 1`` bytes from an HTTP response."""
    body: bytes = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ResponseFormatError(
            "GitHub API response exceeded the maximum allowed size."
        )
    return body


def _parse_events_payload(raw_body: bytes) -> list[dict[str, Any]]:
    """Decode UTF-8 JSON and validate that it is a list of event dicts."""
    if not raw_body:
        raise ResponseFormatError("GitHub API returned an empty response.")

    try:
        decoded = raw_body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ResponseFormatError(
            "GitHub API response was not valid UTF-8."
        ) from exc

    try:
        payload = json.loads(decoded, parse_constant=_reject_json_constant)
    except ResponseFormatError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise ResponseFormatError(
            "GitHub API returned malformed JSON."
        ) from exc

    if not isinstance(payload, list):
        raise ResponseFormatError(
            "GitHub API returned an unexpected response format."
        )

    return [item for item in payload if isinstance(item, dict)]


def fetch_events(
    username: str,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Fetch up to 30 recent public events for a GitHub user.

    Args:
        username: GitHub login to query.
        timeout: Blocking socket timeout in seconds (default 10.0).

    Returns:
        List of event dictionaries in the order returned by the GitHub API.
        Non-dictionary array elements are skipped safely.

    Raises:
        UsageError: If ``username`` fails GitHub username validation.
        APIError: If GitHub returns a non-200 HTTP status or rate limit.
        NetworkError: If a redirect, DNS, TLS, timeout, or connection error
            occurs.
        ResponseFormatError: If the body is oversized, empty, invalid UTF-8,
            invalid JSON, or not a top-level JSON array.
    """
    validated_username = validate_username(username)
    url = _build_events_url(validated_username)
    request = _build_request(url)
    opener = _build_opener()

    try:
        response = opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        raise _handle_http_error(exc) from exc
    except urllib.error.URLError as exc:
        raise _translate_transport_error(exc.reason) from exc
    except _TRANSPORT_EXCEPTIONS as exc:
        raise _translate_transport_error(exc) from exc

    try:
        status = _get_response_status(response)
        if status != 200:
            raise _build_api_error_for_status(status, response.headers)
        raw_body = _read_bounded_body(response)
    except urllib.error.HTTPError as exc:
        raise _handle_http_error(exc) from exc
    except urllib.error.URLError as exc:
        raise _translate_transport_error(exc.reason) from exc
    except _TRANSPORT_EXCEPTIONS as exc:
        raise _translate_transport_error(exc) from exc
    finally:
        _close_quietly(response)

    return _parse_events_payload(raw_body)
