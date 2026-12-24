"""Unit tests for username validation and terminal text sanitization."""

import contextlib
import io
import unittest

from github_activity.errors import CLIError, EXIT_USAGE_ERROR, UsageError
from github_activity.validation import sanitize_text, validate_username

_PROHIBITED_LINE_CHARS: tuple[str, ...] = ("\n", "\r", "\t", "\u2028", "\u2029")
_PROHIBITED_CONTROL_CODES: tuple[int, ...] = (
    *range(0x00, 0x20),
    *range(0x7F, 0xA0),
)


class TestValidateUsername(unittest.TestCase):
    """Valid username equivalence classes and preservation behavior."""

    def test_valid_usernames_are_accepted_unchanged(self) -> None:
        """Covers TC-022 (unit validation scope) and common valid forms."""
        cases = (
            "saurabh-9528",
            "octocat",
            "kamranahmedse",
            "GitHub",
            "a",
            "Z",
            "1",
            "123456",
            "user123",
            "a-b",
            "a-b-c",
            "A1-B2-C3",
            "MiXeD-CaSe-42",
            "Saurabh-9528",
            "a" * 39,
            "a" + "-b" * 19,
        )
        for username in cases:
            with self.subTest(username=username):
                stdout_buf = io.StringIO()
                stderr_buf = io.StringIO()
                with (
                    contextlib.redirect_stdout(stdout_buf),
                    contextlib.redirect_stderr(stderr_buf),
                ):
                    result = validate_username(username)
                self.assertEqual(result, username)
                self.assertEqual(stdout_buf.getvalue(), "")
                self.assertEqual(stderr_buf.getvalue(), "")

    def test_mixed_case_preserved(self) -> None:
        """TC-022: Original casing is preserved without lowercasing."""
        self.assertEqual(validate_username("Saurabh-9528"), "Saurabh-9528")


class TestUsernameBoundaries(unittest.TestCase):
    """Programmatic length and hyphen-placement boundary tests."""

    def test_valid_boundary_lengths(self) -> None:
        """Covers TC-023 (39 chars) and TC-024 (1 char) at unit level."""
        cases = (
            (1, "a"),
            (2, "ab"),
            (38, "a" * 38),
            (39, "a" * 39),
            (39, "a" + "-b" * 19),
        )
        for expected_len, username in cases:
            with self.subTest(length=expected_len, username=username):
                self.assertEqual(len(username), expected_len)
                self.assertEqual(validate_username(username), username)

    def test_invalid_boundary_lengths(self) -> None:
        """Covers TC-026 (40 chars) and TC-034 (empty) at unit level."""
        cases = (
            (0, ""),
            (40, "a" * 40),
            (41, "a" * 41),
            (1_000, "a" * 1_000),
            (100_000, "a" * 100_000),
        )
        for expected_len, username in cases:
            with self.subTest(length=expected_len):
                self.assertEqual(len(username), expected_len)
                with self.assertRaises(UsageError) as ctx:
                    validate_username(username)
                self.assertEqual(ctx.exception.exit_code, EXIT_USAGE_ERROR)
                self.assertTrue(str(ctx.exception).strip())

    def test_hyphen_boundaries_at_max_length(self) -> None:
        """Hyphens at start or end of a 39-character string are rejected."""
        for username in ("-" + "a" * 38, "a" * 38 + "-", "a" * 19 + "--" + "a" * 18):
            with self.subTest(username=username):
                self.assertEqual(len(username), 39)
                with self.assertRaises(UsageError):
                    validate_username(username)


class TestUsernameInvalidInputs(unittest.TestCase):
    """Negative tests for malformed strings and non-string values."""

    def test_invalid_string_usernames_raise_usage_error(self) -> None:
        """Covers TC-002, TC-020, TC-025, TC-034, TC-035, TC-036 (unit)."""
        invalid_cases = (
            "",
            "   ",
            " octocat",
            "octocat ",
            "octo cat",
            "-abc",
            "abc-",
            "a--b",
            "a---b",
            "user_name",
            "user.name",
            "user/name",
            "user\\name",
            "user@name",
            "user#name",
            "user?name",
            "user:name",
            "https://github.com/octocat",
            "octocat?tab=repositories",
            "octo\ncat",
            "octocat\n",
            "octocat\r",
            "octocat\t",
            "user\x00name",
            "user\x00\x1b[31m",
            "octo🚀cat",
            "उपयोगकर्ता",
            "café",
            "user١٢٣",
            "user１２３",
            "octo\u200bcat",
        )
        for bad_value in invalid_cases:
            with self.subTest(bad_value=ascii(bad_value)):
                with self.assertRaises(UsageError) as ctx:
                    validate_username(bad_value)
                msg = str(ctx.exception)
                self.assertEqual(ctx.exception.exit_code, EXIT_USAGE_ERROR)
                self.assertTrue(msg.strip())
                if bad_value:
                    self.assertNotIn(bad_value, msg)

    def test_non_string_usernames_raise_usage_error(self) -> None:
        """Non-string arguments are rejected cleanly with UsageError."""
        non_strings: tuple[object, ...] = (
            None,
            123,
            3.14,
            True,
            False,
            ["octocat"],
            {"username": "octocat"},
            ("octocat",),
            {"octocat"},
            b"octocat",
        )
        for bad_value in non_strings:
            with self.subTest(value_type=type(bad_value).__name__):
                with self.assertRaises(UsageError) as ctx:
                    validate_username(bad_value)  # type: ignore[arg-type]
                self.assertEqual(ctx.exception.exit_code, EXIT_USAGE_ERROR)
                self.assertTrue(str(ctx.exception).strip())


class TestSanitizeText(unittest.TestCase):
    """Normal text, Unicode preservation, line breaks, and type checks."""

    def test_normal_text_preserved(self) -> None:
        """Safe ASCII strings pass through unchanged."""
        cases = (
            "",
            "Plain English message",
            "saurabh-9528/Task-Tracker",
            "release-v1.2.3 (build #42)",
            "1234567890",
            "MiXeD CaSe With Spaces",
        )
        for value in cases:
            with self.subTest(value=value):
                self.assertEqual(sanitize_text(value), value)

    def test_unicode_content_preserved(self) -> None:
        """Legitimate Unicode letters, emoji, and punctuation are preserved."""
        cases = (
            "नमस्ते दुनिया",
            "user/🚀-project",
            "café-naïve-résumé",
            "GitHub पर हिंदी text",
            "Version — 2.0 • ‘beta’",
            "सौरभ/कार्य-सूची",
        )
        for value in cases:
            with self.subTest(value=ascii(value)):
                self.assertEqual(sanitize_text(value), value)

    def test_line_breaks_and_tabs_become_spaces(self) -> None:
        """Embedded line breaks, tabs, and Unicode separators become spaces."""
        cases = (
            ("a\nb", "a b"),
            ("a\rb", "a b"),
            ("a\r\nb", "a  b"),
            ("a\tb", "a b"),
            ("a\u2028b", "a b"),
            ("a\u2029b", "a b"),
            ("a\n\r\tb", "a   b"),
        )
        for raw, expected in cases:
            with self.subTest(raw=ascii(raw)):
                result = sanitize_text(raw)
                self.assertEqual(result, expected)
                for char in _PROHIBITED_LINE_CHARS:
                    self.assertNotIn(char, result)

    def test_large_input_handling(self) -> None:
        """Large safe and mixed strings are sanitized accurately."""
        safe = "owner/repo-" * 5_000
        self.assertEqual(sanitize_text(safe), safe)

        mixed = ("owner/repo\x1b[31m\n\x00" * 2_000)
        cleaned = sanitize_text(mixed)
        self.assertEqual(cleaned, "owner/repo " * 2_000)

    def test_non_string_raises_type_error(self) -> None:
        """Non-string values raise TypeError as documented."""
        for bad_value in (None, 42, 1.5, True, ["a"], {"a": 1}, b"abc"):
            with self.subTest(value_type=type(bad_value).__name__):
                with self.assertRaises(TypeError):
                    sanitize_text(bad_value)  # type: ignore[arg-type]


class TestTerminalControlCharacters(unittest.TestCase):
    """Control-character removal and sanitization invariants (TC-047 unit)."""

    def test_control_and_escape_sequences_removed(self) -> None:
        """Covers TC-047 at unit level for C0/C1, DEL, CSI, OSC, and ESC."""
        cases = (
            ("a\x00b", "ab"),
            ("a\x08b", "ab"),
            ("a\x7fb", "ab"),
            ("a" + "".join(chr(c) for c in range(0x00, 0x09)) + "b", "ab"),
            ("a\x0b\x0c" + "".join(chr(c) for c in range(0x0E, 0x20)) + "b", "ab"),
            ("a" + "".join(chr(c) for c in range(0x80, 0x9B)) + "\x9c\x9e\x9fb", "ab"),
            ("a\x9d0;unterminated", "a"),
            ("a\x1bb", "ab"),
            ("\x1b[31mred\x1b[0m", "red"),
            ("\x1b[42mgreen\x1b[0m", "green"),
            ("\x1b[2Aup\x1b[2Jclear", "upclear"),
            ("\x1b[1;31;44mcombo\x1b[0m", "combo"),
            ("\x1b]0;window title\x07safe", "safe"),
            ("\x1b]0;window title\x1b\\safe", "safe"),
            ("\x9b31mred\x9b0m", "red"),
            ("\x9d0;title\x9csafe", "safe"),
            ("prefix\x1b[31", "prefix"),
            ("prefix\x1b]0;unterminated", "prefix"),
            ("\x1b\x1b\x1btext", "text"),
        )
        for raw, expected in cases:
            with self.subTest(raw=ascii(raw)):
                result = sanitize_text(raw)
                self.assertEqual(result, expected)
                for code in _PROHIBITED_CONTROL_CODES:
                    self.assertNotIn(chr(code), result)

    def test_sanitization_properties(self) -> None:
        """Idempotence, determinism, single-line, and input immutability."""
        samples = (
            "",
            "owner/repo",
            "\x1b[31mहिंदी\x1b[0m\n\x00🚀\u2028café",
            "\x9d0;title\x9c\x9b32mvalue\x7f\r\t",
            "incomplete\x1b[38;5;",
        )
        for sample in samples:
            with self.subTest(sample=ascii(sample)):
                original = str(sample)
                once = sanitize_text(sample)
                twice = sanitize_text(once)
                self.assertEqual(sample, original)
                self.assertEqual(once, twice)
                self.assertEqual(once, sanitize_text(sample))
                for char in _PROHIBITED_LINE_CHARS:
                    self.assertNotIn(char, once)
                for code in _PROHIBITED_CONTROL_CODES:
                    self.assertNotIn(chr(code), once)


class TestValidationErrorHandling(unittest.TestCase):
    """Exception hierarchy and contract checks for validation failures."""

    def test_usage_error_inherits_cli_error_and_exit_code(self) -> None:
        """UsageError subclasses CLIError and uses EXIT_USAGE_ERROR (1)."""
        self.assertTrue(issubclass(UsageError, CLIError))
        self.assertEqual(UsageError.exit_code, EXIT_USAGE_ERROR)

    def test_validation_failure_does_not_exit_interpreter(self) -> None:
        """Invalid username raises UsageError instead of SystemExit."""
        with self.assertRaises(UsageError) as ctx:
            validate_username("bad\x1b[31m_user\n")
        message = str(ctx.exception)
        self.assertTrue(message.strip())
        self.assertNotIn("\x1b", message)
        self.assertNotIn("bad", message)


if __name__ == "__main__":
    unittest.main()
