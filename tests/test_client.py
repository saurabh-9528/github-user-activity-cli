"""Offline unit tests for the GitHub REST API client."""

import contextlib
from datetime import datetime, timedelta, timezone
import email.message
import http.client
import io
import json
import socket
import ssl
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request

from github_activity import client
from github_activity.errors import (
    APIError,
    EXIT_API_ERROR,
    EXIT_NETWORK_ERROR,
    EXIT_RESPONSE_ERROR,
    EXIT_USAGE_ERROR,
    NetworkError,
    ResponseFormatError,
    UsageError,
)

_FIXED_NOW = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)


def _block_network(*args: object, **kwargs: object) -> None:
    """Fail immediately if any test attempts real network access."""
    raise AssertionError("Real network access attempted during offline test.")


def _make_headers(pairs: list[tuple[str, str]] | None = None) -> email.message.Message:
    """Build standard library HTTP headers from name/value pairs."""
    headers = email.message.Message()
    for key, value in pairs or []:
        headers.add_header(key, value)
    return headers


class _FakeResponse:
    """Minimal HTTP response double supporting bounded reads and close tracking."""

    def __init__(
        self,
        body: bytes = b"[]",
        status: int = 200,
        headers: email.message.Message | None = None,
        read_exc: BaseException | None = None,
        close_exc: BaseException | None = None,
    ) -> None:
        self._stream = io.BytesIO(body)
        self.status = status
        self.headers = headers if headers is not None else _make_headers()
        self._read_exc = read_exc
        self._close_exc = close_exc
        self.closed = False
        self.read_sizes: list[int] = []

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        if self._read_exc is not None:
            raise self._read_exc
        return self._stream.read(size)

    def getcode(self) -> int:
        return self.status

    def close(self) -> None:
        self.closed = True
        if self._close_exc is not None:
            raise self._close_exc


def _make_http_error(
    code: int,
    body: bytes = b"",
    headers: email.message.Message | None = None,
    url: str = "https://api.github.com/users/octocat/events?per_page=30&page=1",
    close_exc: BaseException | None = None,
) -> tuple[urllib.error.HTTPError, _FakeResponse]:
    """Create an ``HTTPError`` backed by a trackable ``_FakeResponse``."""
    hdrs = headers if headers is not None else _make_headers()
    fp = _FakeResponse(body=body, status=code, headers=hdrs, close_exc=close_exc)
    err = urllib.error.HTTPError(url, code, f"HTTP {code}", hdrs, fp)  # type: ignore[arg-type]
    return err, fp


def _opener_returning(response: _FakeResponse) -> mock.MagicMock:
    opener = mock.MagicMock()
    opener.open.return_value = response
    return opener


def _opener_raising(exc: BaseException) -> mock.MagicMock:
    opener = mock.MagicMock()
    opener.open.side_effect = exc
    return opener


def _patch_clock(
    now: datetime = _FIXED_NOW,
) -> contextlib.AbstractContextManager[object]:
    """Patch ``client.datetime`` so clock-dependent checks are deterministic."""
    fake_dt = mock.MagicMock(wraps=datetime)
    fake_dt.now.return_value = now
    fake_dt.fromtimestamp.side_effect = datetime.fromtimestamp
    return mock.patch.object(client, "datetime", fake_dt)


class _OfflineTestCase(unittest.TestCase):
    """Base test case that blocks real socket connections."""

    def setUp(self) -> None:
        super().setUp()
        p1 = mock.patch.object(socket, "create_connection", _block_network)
        p2 = mock.patch.object(socket.socket, "connect", _block_network)
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)


class TestRequestConstruction(_OfflineTestCase):
    """Request URL, method, headers, timeout, and validation integration."""

    def test_request_url_headers_and_default_timeout(self) -> None:
        """Covers TC-037: exact endpoint, headers, no auth, 10s timeout."""
        captured: dict[str, object] = {}
        resp = _FakeResponse(b"[]")
        opener = mock.MagicMock()

        def fake_open(req: urllib.request.Request, timeout: float | None = None) -> _FakeResponse:
            captured["request"] = req
            captured["timeout"] = timeout
            return resp

        opener.open.side_effect = fake_open
        with mock.patch.object(client, "_build_opener", return_value=opener):
            result = client.fetch_events("Saurabh-9528")

        self.assertEqual(result, [])
        self.assertEqual(opener.open.call_count, 1)
        req = captured["request"]
        assert isinstance(req, urllib.request.Request)

        parts = urllib.parse.urlsplit(req.full_url)
        query = urllib.parse.parse_qs(parts.query)
        self.assertEqual(parts.scheme, "https")
        self.assertEqual(parts.hostname, "api.github.com")
        self.assertEqual(parts.path, "/users/Saurabh-9528/events")
        self.assertEqual(query, {"per_page": ["30"], "page": ["1"]})
        self.assertEqual(req.get_method(), "GET")
        self.assertEqual(captured["timeout"], 10.0)

        headers_lower = {k.lower(): v for k, v in req.header_items()}
        self.assertEqual(headers_lower.get("accept"), "application/vnd.github+json")
        self.assertEqual(headers_lower.get("user-agent"), "github-activity-cli/1.0")
        self.assertEqual(headers_lower.get("x-github-api-version"), "2026-03-10")
        self.assertNotIn("authorization", headers_lower)

    def test_explicit_timeout_is_forwarded(self) -> None:
        """Explicit timeout argument is passed directly to opener.open()."""
        resp = _FakeResponse(b"[]")
        opener = _opener_returning(resp)
        with mock.patch.object(client, "_build_opener", return_value=opener):
            client.fetch_events("octocat", timeout=4.5)
        self.assertEqual(opener.open.call_args.kwargs.get("timeout"), 4.5)

    def test_invalid_usernames_rejected_before_network(self) -> None:
        """Invalid usernames raise UsageError without opening any request."""
        bad_users: tuple[object, ...] = (
            "",
            "user_name",
            "-abc",
            "abc-",
            "a--b",
            "a" * 40,
            "https://github.com/octocat",
            "octo/cat",
            "octocat\n",
            None,
            "user\x00\x1b[31m",
        )
        opener = mock.MagicMock()
        for bad in bad_users:
            with self.subTest(bad=ascii(bad)):
                with mock.patch.object(client, "_build_opener", return_value=opener):
                    with self.assertRaises(UsageError) as ctx:
                        client.fetch_events(bad)  # type: ignore[arg-type]
                self.assertEqual(ctx.exception.exit_code, EXIT_USAGE_ERROR)
                if isinstance(bad, str) and bad:
                    self.assertNotIn(bad, str(ctx.exception))
        self.assertEqual(opener.open.call_count, 0)


class TestSuccessfulResponses(_OfflineTestCase):
    """HTTP 200 payload handling, ordering, filtering, and cleanliness."""

    def test_empty_and_populated_responses(self) -> None:
        """Handles empty, single, 30-event, repeated, Unicode, and mixed lists."""
        thirty = [{"id": str(i), "type": "ForkEvent"} for i in range(30)]
        cases = (
            ("empty", [], []),
            ("single_push", [{"type": "PushEvent", "repo": {"name": "a/b"}}], [{"type": "PushEvent", "repo": {"name": "a/b"}}]),
            ("single_issue", [{"type": "IssuesEvent", "payload": {"action": "opened"}}], [{"type": "IssuesEvent", "payload": {"action": "opened"}}]),
            ("thirty_events", thirty, thirty),
            ("repeated", [{"id": "1"}, {"id": "1"}], [{"id": "1"}, {"id": "1"}]),
            ("unicode_unknown", [{"type": "FutureEvent", "repo": {"name": "u/हिंदी🚀"}}], [{"type": "FutureEvent", "repo": {"name": "u/हिंदी🚀"}}]),
            ("missing_payload_repo", [{"type": "PublicEvent"}], [{"type": "PublicEvent"}]),
            ("empty_payload", [{"type": "PublicEvent", "payload": {}}], [{"type": "PublicEvent", "payload": {}}]),
            ("non_dict_filtered", [{"id": "1"}, "bad", 42, None, ["x"], {"id": "2"}], [{"id": "1"}, {"id": "2"}]),
        )
        for label, payload, expected in cases:
            with self.subTest(case=label):
                resp = _FakeResponse(json.dumps(payload).encode("utf-8"))
                out = io.StringIO()
                err = io.StringIO()
                with (
                    mock.patch.object(client, "_build_opener", return_value=_opener_returning(resp)),
                    contextlib.redirect_stdout(out),
                    contextlib.redirect_stderr(err),
                ):
                    actual = client.fetch_events("octocat")
                self.assertIsInstance(actual, list)
                self.assertEqual(actual, expected)
                self.assertEqual(out.getvalue(), "")
                self.assertEqual(err.getvalue(), "")
                self.assertTrue(resp.closed)


class TestHTTPErrorHandling(_OfflineTestCase):
    """HTTP error translation for HTTPError exceptions and response status codes."""

    def test_http_error_statuses_map_to_api_error(self) -> None:
        """Covers TC-005, TC-010, TC-011, TC-012, TC-013, and other statuses."""
        codes = (204, 400, 401, 403, 404, 410, 422, 429, 500, 502, 503, 504, 599)
        for code in codes:
            with self.subTest(via="HTTPError", code=code):
                err, fp = _make_http_error(code, body=b"<html>SECRET_RAW_ERROR</html>")
                opener = _opener_raising(err)
                with mock.patch.object(client, "_build_opener", return_value=opener):
                    with self.assertRaises(APIError) as ctx:
                        client.fetch_events("octocat")
                self.assertEqual(ctx.exception.exit_code, EXIT_API_ERROR)
                self.assertNotIsInstance(ctx.exception, NetworkError)
                self.assertNotIn("SECRET_RAW_ERROR", str(ctx.exception))
                self.assertNotIn("Traceback", str(ctx.exception))
                self.assertEqual(opener.open.call_count, 1)
                self.assertTrue(fp.closed)

            with self.subTest(via="ResponseStatus", code=code):
                resp = _FakeResponse(b"SHOULD_NOT_READ", status=code)
                opener = _opener_returning(resp)
                with mock.patch.object(client, "_build_opener", return_value=opener):
                    with self.assertRaises(APIError) as ctx:
                        client.fetch_events("octocat")
                self.assertEqual(ctx.exception.exit_code, EXIT_API_ERROR)
                self.assertEqual(resp.read_sizes, [])
                self.assertTrue(resp.closed)


class TestRateLimitHandling(_OfflineTestCase):
    """Primary, secondary, and malformed rate-limit header handling."""

    def test_ordinary_403_and_nonzero_remaining(self) -> None:
        """Covers TC-009: 403 without exhaustion reports access denied."""
        for pairs in ([], [("X-RateLimit-Remaining", "10")]):
            with self.subTest(headers=pairs):
                err, fp = _make_http_error(
                    403,
                    body=b'{"message":"Forbidden resource"}',
                    headers=_make_headers(pairs),
                )
                with mock.patch.object(client, "_build_opener", return_value=_opener_raising(err)):
                    with self.assertRaises(APIError) as ctx:
                        client.fetch_events("octocat")
                self.assertEqual(ctx.exception.exit_code, EXIT_API_ERROR)
                self.assertIn("denied access", str(ctx.exception).lower())
                self.assertNotIn("Forbidden resource", str(ctx.exception))
                self.assertTrue(fp.closed)

    def test_403_primary_rate_limit_with_valid_reset(self) -> None:
        """Covers TC-019: remaining=0 reports rate limit and UTC reset time."""
        future_ts = int((_FIXED_NOW + timedelta(hours=1)).timestamp())
        hdrs = _make_headers([
            ("x-ratelimit-remaining", "0"),
            ("X-RATELIMIT-RESET", str(future_ts)),
        ])
        err, fp = _make_http_error(403, headers=hdrs)
        opener = _opener_raising(err)
        with (
            _patch_clock(_FIXED_NOW),
            mock.patch.object(client, "_build_opener", return_value=opener),
        ):
            with self.assertRaises(APIError) as ctx:
                client.fetch_events("octocat")
        msg = str(ctx.exception)
        self.assertIn("rate limit", msg.lower())
        self.assertIn("2026-12-24 13:00:00 UTC", msg)
        self.assertEqual(opener.open.call_count, 1)
        self.assertTrue(fp.closed)

    def test_403_secondary_rate_limit_detection(self) -> None:
        """Detects secondary rate-limit JSON marker without leaking raw body."""
        hdrs = _make_headers([("X-RateLimit-Remaining", "25"), ("Retry-After", "60")])
        err, fp = _make_http_error(
            403,
            body=b'{"message":"You have exceeded a secondary rate limit. SECRET"}',
            headers=hdrs,
        )
        with mock.patch.object(client, "_build_opener", return_value=_opener_raising(err)):
            with self.assertRaises(APIError) as ctx:
                client.fetch_events("octocat")
        msg = str(ctx.exception)
        self.assertIn("secondary rate limit", msg.lower())
        self.assertIn("60 seconds", msg)
        self.assertNotIn("SECRET", msg)
        self.assertTrue(fp.closed)

    def test_429_and_malformed_or_expired_headers(self) -> None:
        """Covers TC-011 and rejects invalid, negative, expired, and huge headers."""
        past_ts = int((_FIXED_NOW - timedelta(hours=1)).timestamp())
        cases = (
            ("429_no_headers", []),
            ("expired_reset", [("X-RateLimit-Reset", str(past_ts))]),
            ("negative_reset", [("X-RateLimit-Reset", "-5")]),
            ("malformed_reset", [("X-RateLimit-Reset", "BAD_RESET_VAL")]),
            ("huge_reset", [("X-RateLimit-Reset", "9" * 40)]),
            ("negative_retry", [("Retry-After", "-10")]),
            ("invalid_retry", [("Retry-After", "BAD_RETRY_VAL")]),
            ("huge_retry", [("Retry-After", "9" * 40)]),
        )
        for label, pairs in cases:
            with self.subTest(case=label):
                err, fp = _make_http_error(429, headers=_make_headers(pairs))
                with (
                    _patch_clock(_FIXED_NOW),
                    mock.patch.object(client, "_build_opener", return_value=_opener_raising(err)),
                ):
                    with self.assertRaises(APIError) as ctx:
                        client.fetch_events("octocat")
                msg = str(ctx.exception)
                self.assertIn("rate limit", msg.lower())
                self.assertNotIn("BAD_RESET_VAL", msg)
                self.assertNotIn("BAD_RETRY_VAL", msg)
                self.assertNotIn("-10", msg)
                self.assertTrue(fp.closed)

    def test_403_invalid_and_oversized_diagnostic_body(self) -> None:
        """Malformed or oversized 403 error bodies preserve 403 classification."""
        oversized = b"{" + b"a" * (client.MAX_ERROR_BODY_BYTES + 10) + b"}"
        for label, body in (("invalid_json", b"{not-json"), ("oversized", oversized)):
            with self.subTest(case=label):
                err, fp = _make_http_error(403, body=body)
                with mock.patch.object(client, "_build_opener", return_value=_opener_raising(err)):
                    with self.assertRaises(APIError) as ctx:
                        client.fetch_events("octocat")
                self.assertIn("denied access", str(ctx.exception).lower())
                self.assertEqual(fp.read_sizes, [client.MAX_ERROR_BODY_BYTES + 1])
                self.assertTrue(fp.closed)


class TestNetworkErrors(_OfflineTestCase):
    """Transport, DNS, TLS, timeout, and interrupted-read error translation."""

    def test_open_time_network_exceptions_translate_to_network_error(self) -> None:
        """Covers TC-007, TC-008, SSL, connection, and URLError variants."""
        cases: tuple[tuple[str, BaseException, str], ...] = (
            ("timeout_error", TimeoutError("timed out"), "timed out"),
            ("socket_timeout", socket.timeout("timed out"), "timed out"),
            ("url_timeout", urllib.error.URLError(TimeoutError()), "timed out"),
            ("gaierror", socket.gaierror(11001, "dns"), "resolve"),
            ("url_dns", urllib.error.URLError(socket.gaierror(11001, "dns")), "resolve"),
            ("refused", ConnectionRefusedError("refused"), "refused"),
            ("reset", ConnectionResetError("reset"), "reset"),
            ("ssl_error", ssl.SSLError("ssl"), "tls"),
            ("ssl_cert", ssl.SSLCertVerificationError("bad cert"), "certificate"),
            ("incomplete", http.client.IncompleteRead(b"part"), "interrupted"),
            ("disconnected", http.client.RemoteDisconnected("closed"), "closed"),
            ("os_error", OSError("unreachable"), "network error"),
            ("url_str", urllib.error.URLError("opaque reason"), "network error"),
        )
        for label, exc, keyword in cases:
            with self.subTest(case=label):
                opener = _opener_raising(exc)
                with mock.patch.object(client, "_build_opener", return_value=opener):
                    with self.assertRaises(NetworkError) as ctx:
                        client.fetch_events("octocat")
                self.assertEqual(ctx.exception.exit_code, EXIT_NETWORK_ERROR)
                self.assertIn(keyword, str(ctx.exception).lower())
                self.assertIs(ctx.exception.__cause__, exc)
                self.assertEqual(opener.open.call_count, 1)

    def test_read_time_network_errors_close_response(self) -> None:
        """Read-phase timeout, reset, and incomplete reads raise NetworkError."""
        for exc in (
            TimeoutError("read timeout"),
            ConnectionResetError("reset during read"),
            http.client.IncompleteRead(b"partial"),
        ):
            with self.subTest(exc=type(exc).__name__):
                resp = _FakeResponse(read_exc=exc)
                with mock.patch.object(client, "_build_opener", return_value=_opener_returning(resp)):
                    with self.assertRaises(NetworkError) as ctx:
                        client.fetch_events("octocat")
                self.assertEqual(ctx.exception.exit_code, EXIT_NETWORK_ERROR)
                self.assertIs(ctx.exception.__cause__, exc)
                self.assertTrue(resp.closed)


class TestResponseValidation(_OfflineTestCase):
    """UTF-8 decoding, JSON syntax, top-level type, and constant checks."""

    def test_malformed_and_non_list_payloads_raise_response_format_error(self) -> None:
        """Covers TC-014, TC-038, non-standard JSON constants, and huge ints."""
        cases = (
            ("invalid_json", b"{not-json"),
            ("empty_body", b""),
            ("whitespace_only", b"   \n\t "),
            ("invalid_utf8", b"\xff\xfe"),
            ("object", b'{"message":"unexpected"}'),
            ("null", b"null"),
            ("bool", b"true"),
            ("number", b"123"),
            ("string", b'"hello"'),
            ("nan", b"[NaN]"),
            ("infinity", b"[Infinity]"),
            ("neg_infinity", b"[-Infinity]"),
            ("huge_int", b"[" + b"9" * 5000 + b"]"),
        )
        for label, raw in cases:
            with self.subTest(case=label):
                resp = _FakeResponse(raw)
                with mock.patch.object(client, "_build_opener", return_value=_opener_returning(resp)):
                    with self.assertRaises(ResponseFormatError) as ctx:
                        client.fetch_events("octocat")
                self.assertEqual(ctx.exception.exit_code, EXIT_RESPONSE_ERROR)
                self.assertTrue(resp.closed)

    def test_recursion_error_in_json_loads_translates(self) -> None:
        """RecursionError from json.loads translates to ResponseFormatError."""
        resp = _FakeResponse(b"[]")
        with (
            mock.patch.object(client, "_build_opener", return_value=_opener_returning(resp)),
            mock.patch.object(json, "loads", side_effect=RecursionError("too deep")),
        ):
            with self.assertRaises(ResponseFormatError) as ctx:
                client.fetch_events("octocat")
        self.assertEqual(ctx.exception.exit_code, EXIT_RESPONSE_ERROR)
        self.assertTrue(resp.closed)


class TestResponseSizeLimits(_OfflineTestCase):
    """5 MiB response size boundary and bounded read verification (TC-049)."""

    def test_exact_boundary_sizes_accepted(self) -> None:
        """Responses of size MAX_RESPONSE_BYTES - 1 and MAX_RESPONSE_BYTES pass."""
        for size in (client.MAX_RESPONSE_BYTES - 1, client.MAX_RESPONSE_BYTES):
            with self.subTest(size=size):
                raw = b"[" + b" " * (size - 2) + b"]"
                self.assertEqual(len(raw), size)
                resp = _FakeResponse(raw)
                with mock.patch.object(client, "_build_opener", return_value=_opener_returning(resp)):
                    self.assertEqual(client.fetch_events("octocat"), [])
                self.assertEqual(resp.read_sizes, [client.MAX_RESPONSE_BYTES + 1])
                self.assertTrue(resp.closed)

    def test_oversized_response_rejected_before_json_parse(self) -> None:
        """Covers TC-049: >5 MiB rejected regardless of Content-Length header."""
        for headers in (_make_headers(), _make_headers([("Content-Length", "2")])):
            with self.subTest(has_content_length=headers.get("Content-Length") is not None):
                raw = b"[" + b" " * (client.MAX_RESPONSE_BYTES - 1) + b"]"
                self.assertEqual(len(raw), client.MAX_RESPONSE_BYTES + 1)
                resp = _FakeResponse(raw, headers=headers)
                with (
                    mock.patch.object(client, "_build_opener", return_value=_opener_returning(resp)),
                    mock.patch.object(json, "loads") as mock_loads,
                ):
                    with self.assertRaises(ResponseFormatError) as ctx:
                        client.fetch_events("octocat")
                self.assertEqual(ctx.exception.exit_code, EXIT_RESPONSE_ERROR)
                self.assertEqual(resp.read_sizes, [client.MAX_RESPONSE_BYTES + 1])
                self.assertEqual(mock_loads.call_count, 0)
                self.assertTrue(resp.closed)


class TestRedirectHandling(_OfflineTestCase):
    """Custom redirect handler security, bounds, and resource cleanup (TC-050)."""

    def _make_handler(self) -> tuple[client._SafeGitHubRedirectHandler, urllib.request.Request]:
        handler = client._SafeGitHubRedirectHandler()
        handler.parent = mock.MagicMock()
        req = urllib.request.Request(
            "https://api.github.com/users/octocat/events?per_page=30&page=1",
            method="GET",
        )
        req.timeout = 10.0  # type: ignore[attr-defined]
        return handler, req

    def test_unsafe_redirects_rejected_and_closed(self) -> None:
        """Covers TC-050: downgrade, off-host, port, malformed, creds, missing."""
        bad_locations: tuple[str | None, ...] = (
            "http://api.github.com/users/octocat/events",
            "https://evil.example/events",
            "https://api.github.com:8443/users/octocat/events",
            "https://api.github.com:notaport/events",
            "https://api.github.com:99999/events",
            "https://user:pass@api.github.com/users/octocat/events",
            None,
            "",
        )
        for loc in bad_locations:
            with self.subTest(location=loc):
                handler, req = self._make_handler()
                fp = _FakeResponse(b"redirect body")
                hdrs = _make_headers([("Location", loc)] if loc is not None else [])
                with self.assertRaises(NetworkError) as ctx:
                    handler.http_error_302(req, fp, 302, "Found", hdrs)
                self.assertEqual(ctx.exception.exit_code, EXIT_NETWORK_ERROR)
                self.assertTrue(fp.closed)
                self.assertEqual(fp.read_sizes, [])
                self.assertEqual(handler.parent.open.call_count, 0)

    def test_valid_same_host_and_relative_redirects_allowed_bounded(self) -> None:
        """Same-host HTTPS and relative redirects close fp without reading."""
        for loc in (
            "https://api.github.com/users/octocat/events?per_page=30&page=1",
            "/users/octocat/events?per_page=30&page=1",
        ):
            with self.subTest(location=loc):
                handler, req = self._make_handler()
                fp = _FakeResponse(b"intermediate body")
                final_resp = _FakeResponse(b"[]")
                handler.parent.open.return_value = final_resp
                hdrs = _make_headers([("Location", loc)])
                result = handler.http_error_302(req, fp, 302, "Found", hdrs)
                self.assertIs(result, final_resp)
                self.assertTrue(fp.closed)
                self.assertEqual(fp.read_sizes, [])
                self.assertEqual(handler.parent.open.call_args.kwargs.get("timeout"), 10.0)

    def test_redirect_loop_and_max_limit_enforced(self) -> None:
        """Redirect loops and chains exceeding max_redirections raise NetworkError."""
        handler, req = self._make_handler()
        hdrs = _make_headers([("Location", "https://api.github.com/users/octocat/events")])
        intermediate: list[_FakeResponse] = []

        def loop_open(new_req: urllib.request.Request, timeout: float | None = None) -> object:
            fp = _FakeResponse(b"loop")
            intermediate.append(fp)
            return handler.http_error_302(new_req, fp, 302, "Found", hdrs)

        handler.parent.open.side_effect = loop_open
        fp0 = _FakeResponse(b"loop0")
        with self.assertRaises(NetworkError):
            handler.http_error_302(req, fp0, 302, "Found", hdrs)
        self.assertTrue(fp0.closed)
        self.assertTrue(all(r.closed for r in intermediate))

    def test_distinct_redirect_chain_within_and_at_max_limit(self) -> None:
        """Distinct URL chain succeeds up to max_redirections and preserves timeout."""
        for hops in (client._MAX_REDIRECTS - 1, client._MAX_REDIRECTS):
            with self.subTest(hops=hops):
                handler, req = self._make_handler()
                intermediates: list[_FakeResponse] = []
                timeouts: list[float | None] = []
                final_resp = _FakeResponse(b"[]")
                step = 0

                def chain_open(new_req: urllib.request.Request, timeout: float | None = None) -> object:
                    nonlocal step
                    timeouts.append(timeout)
                    step += 1
                    if step < hops:
                        fp = _FakeResponse(b"hop")
                        intermediates.append(fp)
                        hdrs = _make_headers([("Location", f"https://api.github.com/users/octocat/events?page={step + 1}")])
                        return handler.http_error_302(new_req, fp, 302, "Found", hdrs)
                    return final_resp

                handler.parent.open.side_effect = chain_open
                fp0 = _FakeResponse(b"hop0")
                hdrs0 = _make_headers([("Location", "https://api.github.com/users/octocat/events?page=2")])
                result = handler.http_error_302(req, fp0, 302, "Found", hdrs0)
                self.assertIs(result, final_resp)
                self.assertTrue(fp0.closed)
                self.assertEqual(fp0.read_sizes, [])
                self.assertTrue(all(r.closed and r.read_sizes == [] for r in intermediates))
                self.assertTrue(all(t == 10.0 for t in timeouts))

    def test_distinct_redirect_chain_exceeding_max_limit_fails(self) -> None:
        """Distinct URL chain longer than max_redirections raises NetworkError."""
        handler, req = self._make_handler()
        intermediates: list[_FakeResponse] = []
        step = 0

        def chain_open(new_req: urllib.request.Request, timeout: float | None = None) -> object:
            nonlocal step
            step += 1
            fp = _FakeResponse(b"hop")
            intermediates.append(fp)
            hdrs = _make_headers([("Location", f"https://api.github.com/users/octocat/events?page={step + 1}")])
            return handler.http_error_302(new_req, fp, 302, "Found", hdrs)

        handler.parent.open.side_effect = chain_open
        fp0 = _FakeResponse(b"hop0")
        hdrs0 = _make_headers([("Location", "https://api.github.com/users/octocat/events?page=2")])
        with self.assertRaises(NetworkError) as ctx:
            handler.http_error_302(req, fp0, 302, "Found", hdrs0)
        self.assertEqual(ctx.exception.exit_code, EXIT_NETWORK_ERROR)
        self.assertTrue(fp0.closed)
        self.assertEqual(fp0.read_sizes, [])
        self.assertTrue(all(r.closed and r.read_sizes == [] for r in intermediates))


class TestResourceCleanup(_OfflineTestCase):
    """Ensure close failures never mask the original API or network error."""

    def test_close_error_does_not_mask_api_error(self) -> None:
        """OSError during HTTPError.close() does not replace APIError."""
        err, fp = _make_http_error(404, close_exc=OSError("close failed"))
        with mock.patch.object(client, "_build_opener", return_value=_opener_raising(err)):
            with self.assertRaises(APIError) as ctx:
                client.fetch_events("octocat")
        self.assertEqual(ctx.exception.exit_code, EXIT_API_ERROR)
        self.assertTrue(fp.closed)

    def test_close_error_does_not_mask_network_error(self) -> None:
        """OSError during response.close() does not replace NetworkError."""
        resp = _FakeResponse(
            read_exc=ConnectionResetError("reset"),
            close_exc=OSError("close failed"),
        )
        with mock.patch.object(client, "_build_opener", return_value=_opener_returning(resp)):
            with self.assertRaises(NetworkError) as ctx:
                client.fetch_events("octocat")
        self.assertEqual(ctx.exception.exit_code, EXIT_NETWORK_ERROR)
        self.assertTrue(resp.closed)


if __name__ == "__main__":
    unittest.main()
