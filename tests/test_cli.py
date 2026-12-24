"""Offline CLI integration and end-to-end tests for GitHub User Activity CLI."""

import ast
import contextlib
from datetime import datetime, timedelta, timezone
import email.message
import http.client
import importlib.metadata as md
import io
import json
import os
import pathlib
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock
import urllib.error

from github_activity import __main__ as main_mod
from github_activity import cli, client
from github_activity.errors import (
    EXIT_API_ERROR,
    EXIT_NETWORK_ERROR,
    EXIT_RESPONSE_ERROR,
    EXIT_SUCCESS,
    EXIT_USAGE_ERROR,
)

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
_SRC_PKG = _REPO_ROOT / "src" / "github_activity"
_FIXED_NOW = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)


def _block_network(*args: object, **kwargs: object) -> None:
    """Fail immediately if any test attempts real network access."""
    raise AssertionError("Real network access attempted during offline test.")


def _make_headers(pairs: list[tuple[str, str]] | None = None) -> email.message.Message:
    """Build standard library HTTP headers."""
    headers = email.message.Message()
    for key, value in pairs or []:
        headers.add_header(key, value)
    return headers


class _FakeResponse:
    """Trackable HTTP response double for offline end-to-end tests."""

    def __init__(
        self,
        body: bytes = b"[]",
        status: int = 200,
        headers: email.message.Message | None = None,
        read_exc: BaseException | None = None,
    ) -> None:
        self._stream = io.BytesIO(body)
        self.status = status
        self.headers = headers if headers is not None else _make_headers()
        self._read_exc = read_exc
        self.closed = False

    def read(self, size: int = -1) -> bytes:
        if self._read_exc is not None:
            raise self._read_exc
        return self._stream.read(size)

    def getcode(self) -> int:
        return self.status

    def close(self) -> None:
        self.closed = True


def _make_http_error(
    code: int,
    body: bytes = b"",
    headers: email.message.Message | None = None,
) -> tuple[urllib.error.HTTPError, _FakeResponse]:
    hdrs = headers if headers is not None else _make_headers()
    fp = _FakeResponse(body=body, status=code, headers=hdrs)
    err = urllib.error.HTTPError(
        "https://api.github.com/users/octocat/events?per_page=30&page=1",
        code,
        f"HTTP {code}",
        hdrs,
        fp,  # type: ignore[arg-type]
    )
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
    fake_dt = mock.MagicMock(wraps=datetime)
    fake_dt.now.return_value = now
    fake_dt.fromtimestamp.side_effect = datetime.fromtimestamp
    return mock.patch.object(client, "datetime", fake_dt)


def _run_e2e(
    argv: list[str],
    opener: mock.MagicMock,
    *,
    stdout_stream: io.TextIOBase | None = None,
) -> tuple[int, str, str]:
    """Run ``cli.main(argv)`` through real client/formatter with mocked HTTP."""
    out = stdout_stream if stdout_stream is not None else io.StringIO()
    err = io.StringIO()
    with (
        mock.patch.object(client, "_build_opener", return_value=opener),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
    ):
        rc = cli.main(argv)
    stdout_val = out.getvalue() if isinstance(out, io.StringIO) else ""
    return rc, stdout_val, err.getvalue()


class _OfflineCLITestCase(unittest.TestCase):
    """Base test case blocking accidental real socket connections."""

    def setUp(self) -> None:
        super().setUp()
        p1 = mock.patch.object(socket, "create_connection", _block_network)
        p2 = mock.patch.object(socket.socket, "connect", _block_network)
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)


class TestCLIArgumentParsing(_OfflineCLITestCase):
    """Level 1 argument parsing tests (TC-003, TC-004)."""

    def test_missing_extra_and_unsupported_arguments(self) -> None:
        """Covers TC-003, TC-004, abbreviations, and unsupported options."""
        cases = (
            ("missing", []),
            ("extra", ["octocat", "extra"]),
            ("unsupported_only", ["--unknown"]),
            ("unsupported_with_user", ["octocat", "--unknown"]),
            ("abbreviated_option", ["--he"]),
            ("unsafe_option", ["--EVIL_RAW\x1b[31m"]),
        )
        for label, argv in cases:
            with self.subTest(case=label):
                opener = mock.MagicMock()
                rc, out, err = _run_e2e(argv, opener)
                self.assertEqual(rc, EXIT_USAGE_ERROR)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("Error: "))
                self.assertNotIn("EVIL_RAW", err)
                self.assertNotIn("\x1b", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(opener.open.call_count, 0)


class TestCLIHelp(_OfflineCLITestCase):
    """Level 1 help flag verification (TC-040)."""

    def test_help_flags_return_zero_plain_text(self) -> None:
        """Covers TC-040 for both --help and -h with zero HTTP requests."""
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                opener = mock.MagicMock()
                rc, out, err = _run_e2e([flag], opener)
                self.assertEqual(rc, EXIT_SUCCESS)
                self.assertEqual(err, "")
                self.assertIn("github-activity", out)
                self.assertIn("username", out)
                self.assertIn("Fetch and display recent public GitHub activity.", out)
                self.assertNotIn("\x1b", out)
                self.assertEqual(opener.open.call_count, 0)


class TestCLIUsernameValidation(_OfflineCLITestCase):
    """Level 2 CLI validation tests (TC-002, TC-020, TC-022–026, TC-034–036)."""

    def test_invalid_usernames_exit_1_without_network(self) -> None:
        """Covers TC-002, TC-020, TC-025, TC-026, TC-034, TC-035, TC-036."""
        bad_users = (
            "",
            "user@name",
            "user\x00\x1b[31m",
            "user_name_123",
            "a" * 40,
            "-abc",
            "abc-",
            "a--b",
            "octocat\n",
            "octo cat",
            "https://github.com/octocat",
            "उपयोगकर्ता",
        )
        for user in bad_users:
            with self.subTest(user=ascii(user)):
                opener = mock.MagicMock()
                rc, out, err = _run_e2e([user], opener)
                self.assertEqual(rc, EXIT_USAGE_ERROR)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("Error: "))
                if user:
                    self.assertNotIn(user, err)
                self.assertEqual(opener.open.call_count, 0)

    def test_valid_boundary_and_mixed_case_usernames_exit_0(self) -> None:
        """Covers TC-022, TC-023, TC-024, and numeric/hyphenated forms."""
        for user in ("Saurabh-9528", "a" * 39, "a", "12345"):
            with self.subTest(user=user):
                opener = _opener_returning(_FakeResponse(b"[]"))
                rc, out, err = _run_e2e([user], opener)
                self.assertEqual(rc, EXIT_SUCCESS)
                self.assertEqual(out, f"No recent public activity found for {user}.\n")
                self.assertEqual(err, "")
                self.assertEqual(opener.open.call_count, 1)


class TestCLISuccessfulActivity(_OfflineCLITestCase):
    """Level 2 successful output workflow (TC-001, TC-021)."""

    def test_single_event_output(self) -> None:
        """Covers TC-021: single ForkEvent renders one bullet line."""
        raw = json.dumps([{"type": "ForkEvent", "repo": {"name": "a/b"}}]).encode("utf-8")
        opener = _opener_returning(_FakeResponse(raw))
        rc, out, err = _run_e2e(["one-event-user"], opener)
        self.assertEqual(rc, EXIT_SUCCESS)
        self.assertEqual(out, "- Forked a/b\n")
        self.assertEqual(err, "")
        self.assertEqual(opener.open.call_count, 1)

    def test_thirty_events_and_duplicates_preserved(self) -> None:
        """30 events and repeated items preserve exact count, order, and format."""
        payload = [{"type": "ForkEvent", "repo": {"name": "org/repo"}} for _ in range(30)]
        opener = _opener_returning(_FakeResponse(json.dumps(payload).encode("utf-8")))
        rc, out, err = _run_e2e(["octocat"], opener)
        self.assertEqual(rc, EXIT_SUCCESS)
        self.assertEqual(err, "")
        self.assertEqual(out.splitlines(), ["- Forked org/repo"] * 30)
        self.assertTrue(out.endswith("\n") and not out.endswith("\n\n"))
        self.assertEqual(opener.open.call_count, 1)


class TestCLIEmptyActivity(_OfflineCLITestCase):
    """Level 2 empty activity handling (TC-006)."""

    def test_empty_array_prints_friendly_message(self) -> None:
        """Covers TC-006: empty JSON array exits 0 with documented message."""
        opener = _opener_returning(_FakeResponse(b"[]"))
        rc, out, err = _run_e2e(["quiet-user"], opener)
        self.assertEqual(rc, EXIT_SUCCESS)
        self.assertEqual(out, "No recent public activity found for quiet-user.\n")
        self.assertEqual(err, "")
        self.assertNotIn("Error:", out)
        self.assertEqual(opener.open.call_count, 1)


class TestCLIErrorHandling(_OfflineCLITestCase):
    """Level 2 error translation and exit-code matrix (TC-005, TC-007–014, TC-019, TC-031, TC-032)."""

    def test_http_errors_exit_2_without_leakage(self) -> None:
        """Covers TC-005, TC-009, TC-010, TC-011, TC-012, TC-013, and other 4xx/5xx."""
        for code in (400, 401, 403, 404, 410, 422, 429, 500, 502, 503, 504):
            with self.subTest(code=code):
                err_obj, fp = _make_http_error(code, body=b"<html>SECRET_HTML</html>")
                opener = _opener_raising(err_obj)
                rc, out, err = _run_e2e(["octocat"], opener)
                self.assertEqual(rc, EXIT_API_ERROR)
                self.assertEqual(out, "")
                self.assertEqual(err.count("Error:"), 1)
                self.assertNotIn("SECRET_HTML", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(opener.open.call_count, 1)
                self.assertTrue(fp.closed)

    def test_rate_limit_integration(self) -> None:
        """Covers TC-019 and TC-011 with deterministic clock and Retry-After."""
        future_ts = int((_FIXED_NOW + timedelta(hours=1)).timestamp())
        cases = (
            (403, [("X-RateLimit-Remaining", "0"), ("X-RateLimit-Reset", str(future_ts))], b"", "2026-12-24 13:00:00 UTC"),
            (403, [("X-RateLimit-Remaining", "5")], b'{"message":"secondary rate limit SECRET"}', "secondary rate limit"),
            (429, [("Retry-After", "45")], b"", "45 seconds"),
            (429, [("Retry-After", "BAD_HDR")], b"", "rate limit"),
        )
        for code, hdr_pairs, body, expected_fragment in cases:
            with self.subTest(code=code, headers=hdr_pairs):
                err_obj, fp = _make_http_error(code, body=body, headers=_make_headers(hdr_pairs))
                opener = _opener_raising(err_obj)
                with _patch_clock(_FIXED_NOW):
                    rc, out, err = _run_e2e(["octocat"], opener)
                self.assertEqual(rc, EXIT_API_ERROR)
                self.assertEqual(out, "")
                self.assertIn(expected_fragment, err)
                self.assertNotIn("SECRET", err)
                self.assertNotIn("BAD_HDR", err)
                self.assertEqual(opener.open.call_count, 1)
                self.assertTrue(fp.closed)

    def test_network_errors_exit_3(self) -> None:
        """Covers TC-007, TC-008, SSL, connection, read-timeout, and URLError."""
        errors: tuple[BaseException, ...] = (
            TimeoutError("timeout"),
            urllib.error.URLError(socket.gaierror(11001, "dns")),
            ssl.SSLCertVerificationError("bad cert"),
            ConnectionRefusedError("refused"),
            ConnectionResetError("reset"),
            http.client.IncompleteRead(b"partial"),
            urllib.error.URLError("opaque"),
        )
        for exc in errors:
            with self.subTest(exc=type(exc).__name__):
                opener = _opener_raising(exc)
                rc, out, err = _run_e2e(["octocat"], opener)
                self.assertEqual(rc, EXIT_NETWORK_ERROR)
                self.assertEqual(out, "")
                self.assertEqual(err.count("Error:"), 1)
                self.assertNotIn("Traceback", err)
                self.assertEqual(opener.open.call_count, 1)

        read_resp = _FakeResponse(read_exc=TimeoutError("read timeout"))
        rc, out, err = _run_e2e(["octocat"], _opener_returning(read_resp))
        self.assertEqual(rc, EXIT_NETWORK_ERROR)
        self.assertEqual(out, "")
        self.assertTrue(read_resp.closed)

    def test_malformed_and_oversized_responses_exit_4(self) -> None:
        """Covers TC-014, TC-038, and TC-049 through full CLI workflow."""
        oversized = b"[" + b" " * (client.MAX_RESPONSE_BYTES - 1) + b"]"
        payloads = (
            b"{not-json",
            b"\xff\xfe",
            b"",
            b"   ",
            b'{"message":"not a list"}',
            b"null",
            b'"str"',
            b"123",
            b"true",
            b"[NaN]",
            oversized,
        )
        for raw in payloads:
            with self.subTest(length=len(raw)):
                resp = _FakeResponse(raw)
                rc, out, err = _run_e2e(["octocat"], _opener_returning(resp))
                self.assertEqual(rc, EXIT_RESPONSE_ERROR)
                self.assertEqual(out, "")
                self.assertEqual(err.count("Error:"), 1)
                self.assertNotIn("Traceback", err)
                self.assertTrue(resp.closed)

    def test_exit_code_matrix(self) -> None:
        """Covers TC-031 and TC-032 across all standardized exit codes 0-4."""
        ok_rc, _, _ = _run_e2e(["octocat"], _opener_returning(_FakeResponse(b"[]")))
        bad_rc, _, _ = _run_e2e([], mock.MagicMock())
        e404, _ = _make_http_error(404)
        api_rc, _, _ = _run_e2e(["octocat"], _opener_raising(e404))
        net_rc, _, _ = _run_e2e(["octocat"], _opener_raising(TimeoutError("t")))
        fmt_rc, _, _ = _run_e2e(["octocat"], _opener_returning(_FakeResponse(b"{bad")))
        self.assertEqual((ok_rc, bad_rc, api_rc, net_rc, fmt_rc), (0, 1, 2, 3, 4))


class TestCLIOutputQuality(_OfflineCLITestCase):
    """Sanitization, Unicode, independence, and stream encoding checks."""

    def test_terminal_sanitization_and_unicode_output(self) -> None:
        """Covers TC-033 and TC-047 end-to-end through CLI stdout."""
        events = [
            {"type": "ForkEvent", "repo": {"name": "\x1b[31mevil\x1b[0m/repo"}},
            {"type": "ForkEvent", "repo": {"name": "a\x00\r\n\x7fb"}},
            {"type": "ForkEvent", "repo": {"name": "user/हिंदी-🚀"}},
            {"type": "IssueCommentEvent", "payload": {"action": "created", "comment": {"body": "SECRET_C"}}, "repo": {"name": "o/r"}},
            {"type": "ReleaseEvent", "payload": {"action": "published", "release": {"tag_name": "v1", "body": "SECRET_R"}}, "repo": {"name": "o/r"}},
        ]
        opener = _opener_returning(_FakeResponse(json.dumps(events).encode("utf-8")))
        rc, out, err = _run_e2e(["octocat"], opener)
        self.assertEqual(rc, EXIT_SUCCESS)
        self.assertEqual(err, "")
        self.assertEqual(
            out.splitlines(),
            [
                "- Forked evil/repo",
                "- Forked a  b",
                "- Forked user/हिंदी-🚀",
                "- Commented on an issue or pull request in o/r",
                "- Published release v1 in o/r",
            ],
        )
        self.assertNotIn("\x1b", out)
        self.assertNotIn("SECRET_C", out)
        self.assertNotIn("SECRET_R", out)

    def test_repeated_main_calls_are_independent(self) -> None:
        """Repeated calls do not leak arguments or output state."""
        rc1, o1, e1 = _run_e2e(["octocat"], _opener_returning(_FakeResponse(b"[]")))
        err404, _ = _make_http_error(404)
        rc2, o2, e2 = _run_e2e(["missing"], _opener_raising(err404))
        self.assertEqual((rc1, rc2), (0, 2))
        self.assertEqual(o1, "No recent public activity found for octocat.\n")
        self.assertEqual(e1, "")
        self.assertEqual(o2, "")
        self.assertIn("not found", e2.lower())

    def test_utf8_stream_succeeds_with_unicode_activity(self) -> None:
        """UTF-8 TextIOWrapper outputs Hindi and emoji cleanly."""
        buf = io.BytesIO()
        stream = io.TextIOWrapper(buf, encoding="utf-8", newline="\n")
        raw = json.dumps([{"type": "ForkEvent", "repo": {"name": "u/हिंदी-🚀"}}]).encode("utf-8")
        rc, _, err = _run_e2e(["octocat"], _opener_returning(_FakeResponse(raw)), stdout_stream=stream)
        stream.flush()
        self.assertEqual(rc, EXIT_SUCCESS)
        self.assertEqual(err, "")
        self.assertEqual(buf.getvalue().decode("utf-8"), "- Forked u/हिंदी-🚀\n")


class TestCLIIntegration(_OfflineCLITestCase):
    """Level 2 full offline end-to-end test across all 11 event types."""

    def test_all_eleven_event_types_end_to_end(self) -> None:
        """Covers TC-001 through real parser, validator, client, JSON, and formatter."""
        events = [
            {"type": "PushEvent", "repo": {"name": "o/r"}, "payload": {"size": 1}},
            {"type": "PushEvent", "repo": {"name": "o/r"}, "payload": {"size": 3}},
            {"type": "PushEvent", "repo": {"name": "o/r"}, "payload": {}},
            {"type": "IssuesEvent", "repo": {"name": "o/r"}, "payload": {"action": "opened", "issue": {"number": 12}}},
            {"type": "WatchEvent", "repo": {"name": "o/r"}, "payload": {"action": "started"}},
            {"type": "ForkEvent", "repo": {"name": "o/r"}},
            {"type": "CreateEvent", "repo": {"name": "o/r"}, "payload": {"ref_type": "branch"}},
            {"type": "DeleteEvent", "repo": {"name": "o/r"}, "payload": {"ref_type": "tag"}},
            {"type": "PullRequestEvent", "repo": {"name": "o/r"}, "payload": {"action": "closed", "pull_request": {"merged": True, "number": 7}}},
            {"type": "IssueCommentEvent", "repo": {"name": "o/r"}, "payload": {"action": "created", "issue": {"number": 12}}},
            {"type": "PullRequestReviewEvent", "repo": {"name": "o/r"}, "payload": {"action": "created", "review": {"state": "approved"}, "pull_request": {"number": 7}}},
            {"type": "ReleaseEvent", "repo": {"name": "o/r"}, "payload": {"action": "published", "release": {"tag_name": "v1.0.0"}}},
            {"type": "PublicEvent", "repo": {"name": "o/r"}, "payload": {}},
            {"type": "FutureEvent", "repo": {"name": "o/r"}},
        ]
        expected = (
            "- Pushed 1 commit to o/r\n"
            "- Pushed 3 commits to o/r\n"
            "- Pushed to o/r\n"
            "- Opened issue #12 in o/r\n"
            "- Starred o/r\n"
            "- Forked o/r\n"
            "- Created a branch in o/r\n"
            "- Deleted a tag in o/r\n"
            "- Merged pull request #7 in o/r\n"
            "- Commented on issue #12 in o/r\n"
            "- Reviewed pull request #7 in o/r (approved)\n"
            "- Published release v1.0.0 in o/r\n"
            "- Made o/r public\n"
            "- FutureEvent in o/r\n"
        )
        opener = _opener_returning(_FakeResponse(json.dumps(events).encode("utf-8")))
        rc, out, err = _run_e2e(["saurabh-9528"], opener)
        self.assertEqual(rc, EXIT_SUCCESS)
        self.assertEqual(out, expected)
        self.assertEqual(err, "")
        self.assertEqual(opener.open.call_count, 1)


class TestCLIEntryPoint(_OfflineCLITestCase):
    """Module entry point and installed console script subprocess checks."""

    def test_main_module_delegates_without_import_side_effects(self) -> None:
        """__main__.py re-exports cli.main without executing it on import."""
        self.assertIs(main_mod.main, cli.main)

    def test_subprocess_module_and_console_from_temp_dir(self) -> None:
        """Verifies python -m github_activity and installed script outside repo."""
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        scripts_dir = pathlib.Path(sys.executable).parent
        console_exe = shutil.which("github-activity", path=str(scripts_dir))
        with tempfile.TemporaryDirectory() as tmpdir:
            for cmd, expected_rc in (
                ([sys.executable, "-m", "github_activity", "--help"], 0),
                ([sys.executable, "-m", "github_activity", "-h"], 0),
                ([sys.executable, "-m", "github_activity"], 1),
                ([sys.executable, "-m", "github_activity", "invalid_username"], 1),
            ):
                with self.subTest(cmd=cmd[1:]):
                    res = subprocess.run(cmd, capture_output=True, text=True, cwd=tmpdir, env=env, timeout=10)
                    self.assertEqual(res.returncode, expected_rc)
            if console_exe is not None:
                res = subprocess.run([console_exe, "--help"], capture_output=True, text=True, cwd=tmpdir, env=env, timeout=10)
                self.assertEqual(res.returncode, 0)
                self.assertIn("github-activity", res.stdout)


class TestStandardLibraryCompliance(unittest.TestCase):
    """Static AST and packaging metadata dependency check (TC-046)."""

    def test_zero_third_party_runtime_dependencies(self) -> None:
        """Covers TC-046: AST imports, pyproject.toml, and dist metadata."""
        py_files = sorted(_SRC_PKG.glob("*.py"))
        self.assertTrue(py_files)
        for path in py_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, sys.stdlib_module_names, f"{path.name}: {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    top = node.module.split(".")[0]
                    self.assertIn(top, sys.stdlib_module_names, f"{path.name}: {node.module}")

        pyproject = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproject["project"]["dependencies"], [])
        self.assertEqual(md.requires("github-activity-cli") or [], [])


class TestCLIOutputEncoding(_OfflineCLITestCase):
    """BUG-001 regression tests for UTF-8, ASCII, cp1252, and StringIO."""

    def _run_with_encoded_stdout(
        self,
        events: list[dict[str, object]],
        encoding: str,
    ) -> tuple[int, str, str]:
        out_buf = io.BytesIO()
        err_buf = io.BytesIO()
        out_stream = io.TextIOWrapper(out_buf, encoding=encoding, newline="\n")
        err_stream = io.TextIOWrapper(err_buf, encoding=encoding, newline="\n")
        raw = json.dumps(events).encode("utf-8")
        opener = _opener_returning(_FakeResponse(raw))
        orig_out_enc = getattr(sys.stdout, "encoding", None)
        orig_err_enc = getattr(sys.stderr, "encoding", None)
        with (
            mock.patch.object(client, "_build_opener", return_value=opener),
            contextlib.redirect_stdout(out_stream),
            contextlib.redirect_stderr(err_stream),
        ):
            rc = cli.main(["octocat"])
        out_stream.flush()
        err_stream.flush()
        self.assertEqual(getattr(sys.stdout, "encoding", None), orig_out_enc)
        self.assertEqual(getattr(sys.stderr, "encoding", None), orig_err_enc)
        return rc, out_buf.getvalue().decode(encoding), err_buf.getvalue().decode(encoding)

    def test_utf8_streams_preserve_all_unicode(self) -> None:
        """UTF-8 preserves English, Hindi, emoji, and mixed-language text."""
        cases = (
            ("english", [{"type": "ForkEvent", "repo": {"name": "o/repo"}}], "- Forked o/repo\n"),
            ("hindi", [{"type": "ForkEvent", "repo": {"name": "o/हिंदी"}}], "- Forked o/हिंदी\n"),
            ("emoji", [{"type": "ForkEvent", "repo": {"name": "o/🚀"}}], "- Forked o/🚀\n"),
            ("mixed", [{"type": "ForkEvent", "repo": {"name": "o/café-हिंदी-🚀"}}], "- Forked o/café-हिंदी-🚀\n"),
        )
        for label, events, expected in cases:
            with self.subTest(case=label):
                rc, out, err = self._run_with_encoded_stdout(events, "utf-8")
                self.assertEqual(rc, EXIT_SUCCESS)
                self.assertEqual(out, expected)
                self.assertEqual(err, "")

    def test_ascii_and_cp1252_streams_use_backslashreplace_without_crash(self) -> None:
        """Restricted streams encode unsupported chars deterministically."""
        cases = (
            ("ascii_english", "ascii", [{"type": "ForkEvent", "repo": {"name": "o/repo"}}], "- Forked o/repo\n"),
            ("ascii_hindi", "ascii", [{"type": "ForkEvent", "repo": {"name": "o/हिंदी"}}], "- Forked o/\\u0939\\u093f\\u0902\\u0926\\u0940\n"),
            ("ascii_emoji", "ascii", [{"type": "ForkEvent", "repo": {"name": "o/🚀"}}], "- Forked o/\\U0001f680\n"),
            ("cp1252_supported", "cp1252", [{"type": "ForkEvent", "repo": {"name": "o/café"}}], "- Forked o/café\n"),
            ("cp1252_unsupported", "cp1252", [{"type": "ForkEvent", "repo": {"name": "o/café-हिंदी-🚀"}}], "- Forked o/café-\\u0939\\u093f\\u0902\\u0926\\u0940-\\U0001f680\n"),
            (
                "cp1252_multi_event",
                "cp1252",
                [
                    {"type": "ForkEvent", "repo": {"name": "o/repo"}},
                    {"type": "ForkEvent", "repo": {"name": "o/🚀"}},
                ],
                "- Forked o/repo\n- Forked o/\\U0001f680\n",
            ),
        )
        for label, encoding, events, expected in cases:
            with self.subTest(case=label):
                rc, out, err = self._run_with_encoded_stdout(events, encoding)
                self.assertEqual(rc, EXIT_SUCCESS)
                self.assertEqual(out, expected)
                self.assertEqual(err, "")
                self.assertEqual(out.count("- Forked "), len(events))


class TestCLIOptionDiagnostics(_OfflineCLITestCase):
    """BUG-002 regression tests for clear option vs missing-username diagnostics."""

    def test_unsupported_option_messages_are_clear(self) -> None:
        """Unsupported options report unsupported-option error, not missing username."""
        cases = (
            (["--unknown"], "Error: Unsupported option. Use --help for usage.\n"),
            (["-x"], "Error: Unsupported option. Use --help for usage.\n"),
            (["--unsupported-option"], "Error: Unsupported option. Use --help for usage.\n"),
            (["--unknown", "octocat"], "Error: Unsupported option. Use --help for usage.\n"),
            (["octocat", "--unknown"], "Error: Unsupported option. Use --help for usage.\n"),
            (["--he"], "Error: Unsupported option. Use --help for usage.\n"),
            (["--EVIL_RAW\x1b[31m"], "Error: Unsupported option. Use --help for usage.\n"),
            ([], "Error: Missing required username argument. Use --help for usage.\n"),
            (["octocat", "extra"], "Error: Invalid or unexpected arguments. Provide a single username or use --help.\n"),
        )
        for argv, expected_err in cases:
            with self.subTest(argv=argv):
                opener = mock.MagicMock()
                rc, out, err = _run_e2e(argv, opener)
                self.assertEqual(rc, EXIT_USAGE_ERROR)
                self.assertEqual(out, "")
                self.assertEqual(err, expected_err)
                self.assertEqual(opener.open.call_count, 0)

    def test_end_of_options_separator_handled(self) -> None:
        """Literal '--' passes following value as positional username."""
        opener = _opener_returning(_FakeResponse(b"[]"))
        rc, out, err = _run_e2e(["--", "octocat"], opener)
        self.assertEqual(rc, EXIT_SUCCESS)
        self.assertEqual(out, "No recent public activity found for octocat.\n")
        self.assertEqual(err, "")
        self.assertEqual(opener.open.call_count, 1)

        opener2 = mock.MagicMock()
        rc2, out2, err2 = _run_e2e(["--", "-abc"], opener2)
        self.assertEqual(rc2, EXIT_USAGE_ERROR)
        self.assertEqual(out2, "")
        self.assertIn("Invalid GitHub username format", err2)
        self.assertEqual(opener2.open.call_count, 0)


class TestCLILazyImport(unittest.TestCase):
    """PERF-001 regression tests ensuring client is imported lazily."""

    def test_client_not_imported_on_cli_import_or_non_network_paths(self) -> None:
        """Isolated subprocesses verify client stays out of sys.modules."""
        cases = (
            ("import_only", "import github_activity.cli"),
            ("help_long", "import contextlib, io, github_activity.cli as c; "
                          "contextlib.redirect_stdout(io.StringIO()).__enter__(); "
                          "assert c.main(['--help']) == 0"),
            ("help_short", "import contextlib, io, github_activity.cli as c; "
                           "contextlib.redirect_stdout(io.StringIO()).__enter__(); "
                           "assert c.main(['-h']) == 0"),
            ("missing_arg", "import contextlib, io, github_activity.cli as c; "
                            "contextlib.redirect_stderr(io.StringIO()).__enter__(); "
                            "assert c.main([]) == 1"),
            ("invalid_user", "import contextlib, io, github_activity.cli as c; "
                             "contextlib.redirect_stderr(io.StringIO()).__enter__(); "
                             "assert c.main(['invalid_username']) == 1"),
            ("unknown_option", "import contextlib, io, github_activity.cli as c; "
                               "contextlib.redirect_stderr(io.StringIO()).__enter__(); "
                               "assert c.main(['--unknown']) == 1"),
        )
        for label, snippet in cases:
            with self.subTest(case=label):
                code = f"{snippet}; import sys; assert 'github_activity.client' not in sys.modules"
                res = subprocess.run(
                    [sys.executable, "-B", "-c", code],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(res.returncode, 0, f"{label}: {res.stderr}")


class TestCLIBrokenPipe(_OfflineCLITestCase):
    """F-005 regression tests for BrokenPipeError handling on stdout."""

    def test_broken_pipe_on_stdout_write_and_flush_returns_zero(self) -> None:
        """Closed downstream pipe exits 0 cleanly without stderr traceback."""

        class _BrokenWriteStream:
            encoding = "utf-8"

            def write(self, text: str) -> int:
                raise BrokenPipeError("pipe closed")

            def flush(self) -> None:
                pass

        class _BrokenFlushStream:
            encoding = "utf-8"

            def write(self, text: str) -> int:
                return len(text)

            def flush(self) -> None:
                raise BrokenPipeError("pipe closed on flush")

        raw = json.dumps([{"type": "ForkEvent", "repo": {"name": "a/b"}}]).encode("utf-8")
        for label, stream in (("write", _BrokenWriteStream()), ("flush", _BrokenFlushStream())):
            with self.subTest(phase=label):
                err = io.StringIO()
                opener = _opener_returning(_FakeResponse(raw))
                with (
                    mock.patch.object(client, "_build_opener", return_value=opener),
                    contextlib.redirect_stdout(stream),  # type: ignore[arg-type]
                    contextlib.redirect_stderr(err),
                ):
                    rc = cli.main(["octocat"])
                self.assertEqual(rc, EXIT_SUCCESS)
                self.assertEqual(err.getvalue(), "")

    def test_unrelated_oserror_is_not_suppressed(self) -> None:
        """Non-BrokenPipe OSError on stdout continues to propagate."""

        class _FailingStream:
            encoding = "utf-8"

            def write(self, text: str) -> int:
                raise OSError("disk full")

        raw = json.dumps([{"type": "ForkEvent", "repo": {"name": "a/b"}}]).encode("utf-8")
        opener = _opener_returning(_FakeResponse(raw))
        with (
            mock.patch.object(client, "_build_opener", return_value=opener),
            contextlib.redirect_stdout(_FailingStream()),  # type: ignore[arg-type]
        ):
            with self.assertRaises(OSError):
                cli.main(["octocat"])


if __name__ == "__main__":
    unittest.main()
