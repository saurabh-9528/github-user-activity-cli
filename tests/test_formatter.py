"""Unit tests for the GitHub event formatting engine."""

import contextlib
import copy
import io
import unittest

from github_activity.formatter import format_event

_REPO = "owner/repository"
_PROHIBITED_CHARS = ("\n", "\r", "\t", "\x00", "\x1b", "\x7f", "\u2028", "\u2029")


def _make_event(
    event_type: object = "PushEvent",
    repo: object = _REPO,
    payload: object = None,
    *,
    include_payload: bool = True,
    include_repo: bool = True,
) -> dict[str, object]:
    """Construct a synthetic GitHub event dict for testing."""
    event: dict[str, object] = {"type": event_type}
    if include_repo:
        event["repo"] = {"name": repo} if isinstance(repo, str) else repo
    if include_payload:
        event["payload"] = payload
    return event


class TestPushEventFormatting(unittest.TestCase):
    """PushEvent commit count accuracy and grammar (TC-018, TC-027, TC-039)."""

    def test_reliable_positive_sizes(self) -> None:
        """Uses payload.size for singular, plural, and large counts."""
        cases = (
            (1, "- Pushed 1 commit to owner/repository"),
            (5, "- Pushed 5 commits to owner/repository"),
            (12_345, "- Pushed 12345 commits to owner/repository"),
        )
        for size, expected in cases:
            with self.subTest(size=size):
                ev = _make_event("PushEvent", payload={"size": size})
                self.assertEqual(format_event(ev), expected)

    def test_size_preferred_without_requiring_distinct_size_match(self) -> None:
        """Matching or differing distinct_size does not discard valid size."""
        cases = (
            ({"size": 5, "distinct_size": 3}, "- Pushed 5 commits to owner/repository"),
            ({"size": 4, "distinct_size": 4}, "- Pushed 4 commits to owner/repository"),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(format_event(_make_event("PushEvent", payload=payload)), expected)

    def test_unreliable_or_missing_counts_never_fabricate(self) -> None:
        """Covers TC-018 and revised TC-027/TC-039 commit count policy."""
        payloads: tuple[tuple[str, object, bool], ...] = (
            ("missing_size", {"ref": "refs/heads/main"}, True),
            ("zero_size", {"size": 0}, True),
            ("negative_size", {"size": -3}, True),
            ("bool_true", {"size": True}, True),
            ("bool_false", {"size": False}, True),
            ("float_size", {"size": 2.0}, True),
            ("numeric_str", {"size": "3"}, True),
            ("text_str", {"size": "many"}, True),
            ("null_size", {"size": None}, True),
            ("list_size", {"size": [1, 2]}, True),
            ("dict_size", {"size": {"count": 2}}, True),
            ("missing_payload", None, False),
            ("null_payload", None, True),
            ("empty_payload", {}, True),
            ("distinct_only", {"distinct_size": 3}, True),
            ("commits_only", {"commits": [{}, {}, {}]}, True),
            ("push_id_only", {"push_id": 999}, True),
            ("shas_only", {"head": "abc123", "before": "def456"}, True),
            ("modern_push", {"push_id": 1, "ref": "refs/heads/main", "head": "aaa", "before": "bbb"}, True),
        )
        for label, payload, include in payloads:
            with self.subTest(case=label):
                ev = _make_event("PushEvent", payload=payload, include_payload=include)
                self.assertEqual(format_event(ev), "- Pushed to owner/repository")


class TestIssueEventFormatting(unittest.TestCase):
    """IssuesEvent action handling, issue numbers, and fallbacks (TC-015)."""

    def test_supported_issue_actions(self) -> None:
        """Handles opened, closed, and reopened with optional issue number."""
        cases = (
            ({"action": "opened"}, "- Opened an issue in owner/repository"),
            ({"action": "closed"}, "- Closed an issue in owner/repository"),
            ({"action": "reopened", "issue": {"number": 42}}, "- Reopened issue #42 in owner/repository"),
            ({"action": "opened", "issue": {"number": "42"}}, "- Opened an issue in owner/repository"),
            ({"action": "opened", "issue": {"number": True}}, "- Opened an issue in owner/repository"),
            ({"action": "opened", "issue": None}, "- Opened an issue in owner/repository"),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(format_event(_make_event("IssuesEvent", payload=payload)), expected)

    def test_unsupported_or_missing_issue_actions_fallback(self) -> None:
        """Unsupported, null, malformed, or missing actions use safe fallback."""
        cases: tuple[tuple[str, object, bool], ...] = (
            ("unsupported", {"action": "labeled"}, True),
            ("null_action", {"action": None}, True),
            ("malformed_action", {"action": "op\x00ened"}, True),
            ("missing_payload", None, False),
            ("null_payload", None, True),
        )
        for label, payload, include in cases:
            with self.subTest(case=label):
                ev = _make_event("IssuesEvent", payload=payload, include_payload=include)
                self.assertEqual(format_event(ev), "- IssuesEvent in owner/repository")


class TestRepositoryEventFormatting(unittest.TestCase):
    """WatchEvent, ForkEvent, CreateEvent, and DeleteEvent (TC-017, TC-041, TC-042)."""

    def test_watch_event_reports_starring(self) -> None:
        """Covers TC-041: WatchEvent started -> Starred; others fallback."""
        self.assertEqual(
            format_event(_make_event("WatchEvent", payload={"action": "started"})),
            "- Starred owner/repository",
        )
        for payload in ({"action": "stopped"}, {}, None):
            with self.subTest(payload=payload):
                self.assertEqual(
                    format_event(_make_event("WatchEvent", payload=payload)),
                    "- WatchEvent in owner/repository",
                )

    def test_fork_event_does_not_invent_destination(self) -> None:
        """ForkEvent renders repo name or fallback without destination info."""
        cases = (
            (_make_event("ForkEvent", payload={"forkee": {"full_name": "other/fork"}}), "- Forked owner/repository"),
            (_make_event("ForkEvent", include_payload=False), "- Forked owner/repository"),
            (_make_event("ForkEvent", include_repo=False, payload={}), "- Forked an unknown repository"),
            (_make_event("ForkEvent", repo=["bad"], payload={}), "- Forked an unknown repository"),
        )
        for ev, expected in cases:
            with self.subTest(ev=ev):
                self.assertEqual(format_event(ev), expected)

    def test_create_event_ref_types(self) -> None:
        """Covers TC-042 for repository, branch, tag, and invalid ref_type."""
        cases = (
            ({"ref_type": "repository"}, "- Created repository owner/repository"),
            ({"ref_type": "branch", "ref": "main"}, "- Created a branch in owner/repository"),
            ({"ref_type": "tag", "ref": "v1.0.0"}, "- Created a tag in owner/repository"),
            ({}, "- CreateEvent in owner/repository"),
            ({"ref_type": 123}, "- CreateEvent in owner/repository"),
            ({"ref_type": "wiki"}, "- CreateEvent in owner/repository"),
            ({"ref_type": "br\x00anch"}, "- CreateEvent in owner/repository"),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(format_event(_make_event("CreateEvent", payload=payload)), expected)

    def test_delete_event_ref_types(self) -> None:
        """Covers TC-042: branch/tag deletion; unsupported ref_types fallback."""
        cases = (
            ({"ref_type": "branch"}, "- Deleted a branch in owner/repository"),
            ({"ref_type": "tag"}, "- Deleted a tag in owner/repository"),
            ({"ref_type": "repository"}, "- DeleteEvent in owner/repository"),
            ({}, "- DeleteEvent in owner/repository"),
            ({"ref_type": 99}, "- DeleteEvent in owner/repository"),
            (None, "- DeleteEvent in owner/repository"),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(format_event(_make_event("DeleteEvent", payload=payload)), expected)


class TestPullRequestFormatting(unittest.TestCase):
    """PullRequestEvent action and explicit merge handling (TC-043)."""

    def test_pull_request_actions_and_merge_semantics(self) -> None:
        """Only literal merged=True on closed action reports Merged."""
        cases = (
            ({"action": "opened"}, "- Opened a pull request in owner/repository"),
            ({"action": "closed"}, "- Closed a pull request in owner/repository"),
            ({"action": "reopened", "pull_request": {"number": 15}}, "- Reopened pull request #15 in owner/repository"),
            ({"action": "closed", "pull_request": {"merged": True, "number": 15}}, "- Merged pull request #15 in owner/repository"),
            ({"action": "closed", "pull_request": {"merged": False, "number": 15}}, "- Closed pull request #15 in owner/repository"),
            ({"action": "closed", "pull_request": {"merged": "true"}}, "- Closed a pull request in owner/repository"),
            ({"action": "closed", "pull_request": {"merged": 1}}, "- Closed a pull request in owner/repository"),
            ({"action": "closed", "pull_request": {"merged": None}}, "- Closed a pull request in owner/repository"),
            ({"action": "opened", "pull_request": {"number": "bad"}}, "- Opened a pull request in owner/repository"),
            ({"action": "opened", "pull_request": None}, "- Opened a pull request in owner/repository"),
            ({"action": "synchronize"}, "- PullRequestEvent in owner/repository"),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(format_event(_make_event("PullRequestEvent", payload=payload)), expected)


class TestCommentAndReviewFormatting(unittest.TestCase):
    """IssueCommentEvent and PullRequestReviewEvent formatting (TC-044)."""

    def test_issue_comment_event(self) -> None:
        """Distinguishes issue vs PR reliably and never leaks comment bodies."""
        cases = (
            ({"action": "created", "issue": {"number": 10}}, "- Commented on issue #10 in owner/repository"),
            ({"action": "created", "issue": {"number": 11, "pull_request": {}}}, "- Commented on pull request #11 in owner/repository"),
            ({"action": "created", "issue": {"pull_request": {}}}, "- Commented on a pull request in owner/repository"),
            ({"action": "created", "issue": {}}, "- Commented on an issue or pull request in owner/repository"),
            ({"action": "created"}, "- Commented on an issue or pull request in owner/repository"),
            ({"action": "created", "issue": "bad"}, "- Commented on an issue or pull request in owner/repository"),
            ({"action": "deleted"}, "- IssueCommentEvent in owner/repository"),
            ({}, "- IssueCommentEvent in owner/repository"),
            (
                {"action": "created", "comment": {"body": "SECRET_COMMENT\x1b[31m\n"}},
                "- Commented on an issue or pull request in owner/repository",
            ),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                result = format_event(_make_event("IssueCommentEvent", payload=payload))
                self.assertEqual(result, expected)
                self.assertNotIn("SECRET_COMMENT", result)

    def test_pull_request_review_event(self) -> None:
        """Includes review state label only for trusted explicit states."""
        cases = (
            ({"action": "created"}, "- Reviewed a pull request in owner/repository"),
            ({"action": "created", "review": {"state": "approved"}, "pull_request": {"number": 5}}, "- Reviewed pull request #5 in owner/repository (approved)"),
            ({"action": "created", "review": {"state": "changes_requested"}}, "- Reviewed a pull request in owner/repository (requested changes)"),
            ({"action": "created", "review": {"state": "commented"}}, "- Reviewed a pull request in owner/repository (commented)"),
            ({"action": "created", "review": {"state": "unknown"}}, "- Reviewed a pull request in owner/repository"),
            ({"action": "created", "review": {}}, "- Reviewed a pull request in owner/repository"),
            ({"action": "created", "review": "bad"}, "- Reviewed a pull request in owner/repository"),
            ({"action": "dismissed"}, "- PullRequestReviewEvent in owner/repository"),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(format_event(_make_event("PullRequestReviewEvent", payload=payload)), expected)


class TestReleaseAndPublicFormatting(unittest.TestCase):
    """ReleaseEvent and PublicEvent formatting (TC-045)."""

    def test_release_event(self) -> None:
        """Publishes sanitized tag_name when available and hides body text."""
        cases = (
            ({"action": "published"}, "- Published a release in owner/repository"),
            ({"action": "published", "release": {"tag_name": "v1.0.0", "body": "SECRET_BODY"}}, "- Published release v1.0.0 in owner/repository"),
            ({"action": "published", "release": {}}, "- Published a release in owner/repository"),
            ({"action": "published", "release": {"tag_name": ""}}, "- Published a release in owner/repository"),
            ({"action": "published", "release": {"tag_name": None}}, "- Published a release in owner/repository"),
            ({"action": "published", "release": {"tag_name": 123}}, "- Published a release in owner/repository"),
            ({"action": "published", "release": {"tag_name": "\x1b[31mv2.0\n\x00"}}, "- Published release v2.0 in owner/repository"),
            ({"action": "published", "release": None}, "- Published a release in owner/repository"),
            ({"action": "edited"}, "- ReleaseEvent in owner/repository"),
        )
        for payload, expected in cases:
            with self.subTest(payload=payload):
                result = format_event(_make_event("ReleaseEvent", payload=payload))
                self.assertEqual(result, expected)
                self.assertNotIn("SECRET_BODY", result)

    def test_public_event(self) -> None:
        """Handles empty/missing payload and missing repository cleanly."""
        cases = (
            (_make_event("PublicEvent", payload={}), "- Made owner/repository public"),
            (_make_event("PublicEvent", include_payload=False), "- Made owner/repository public"),
            (_make_event("PublicEvent", include_repo=False, payload={}), "- Made an unknown repository public"),
        )
        for ev, expected in cases:
            with self.subTest(ev=ev):
                self.assertEqual(format_event(ev), expected)


class TestUnknownEventFormatting(unittest.TestCase):
    """Fallback formatting for unknown and missing event types (TC-016)."""

    def test_unknown_and_invalid_event_types(self) -> None:
        """Unknown, missing, empty, null, and non-string types fall back safely."""
        cases = (
            (_make_event("FutureCustomEvent"), "- FutureCustomEvent in owner/repository"),
            ({"repo": {"name": _REPO}}, "- Unknown event in owner/repository"),
            (_make_event(""), "- Unknown event in owner/repository"),
            (_make_event(None), "- Unknown event in owner/repository"),
            (_make_event(123), "- Unknown event in owner/repository"),
            (_make_event(["x"]), "- Unknown event in owner/repository"),
            (_make_event({"k": "v"}), "- Unknown event in owner/repository"),
        )
        for ev, expected in cases:
            with self.subTest(ev=ev):
                self.assertEqual(format_event(ev), expected)


class TestMalformedEvents(unittest.TestCase):
    """Defensive handling of non-dict and incomplete event structures."""

    def test_non_dict_and_empty_events(self) -> None:
        """Non-dict inputs and empty dicts return '- Unknown event'."""
        for bad_event in ({}, None, [], (), 123, True, "PushEvent"):
            with self.subTest(bad_type=type(bad_event).__name__):
                self.assertEqual(format_event(bad_event), "- Unknown event")

    def test_missing_or_blank_repo_fields(self) -> None:
        """Missing, empty, or whitespace-only repo names use safe fallback."""
        cases = (
            (_make_event("ForkEvent", include_repo=False), "- Forked an unknown repository"),
            (_make_event("ForkEvent", repo={}), "- Forked an unknown repository"),
            (_make_event("ForkEvent", repo=""), "- Forked an unknown repository"),
            (_make_event("ForkEvent", repo="   \t\n "), "- Forked an unknown repository"),
            (_make_event("PushEvent", payload=["invalid"]), "- Pushed to owner/repository"),
        )
        for ev, expected in cases:
            with self.subTest(ev=ev):
                self.assertEqual(format_event(ev), expected)


class TestFormatterSanitization(unittest.TestCase):
    """Real sanitize_text() integration across untrusted fields (TC-033, TC-047)."""

    def test_control_sequences_stripped_and_unicode_preserved(self) -> None:
        """Strips ANSI/OSC/C0/C1/DEL/separators while keeping Hindi and emoji."""
        cases = (
            (_make_event("ForkEvent", repo="\x1b[31mevil\x1b[0m/repo"), "- Forked evil/repo"),
            (_make_event("ForkEvent", repo="\x1b]0;title\x07\x1b[2Jorg/repo"), "- Forked org/repo"),
            (_make_event("Custom\x1b[31m\nEvent", repo="a\r\t\x00\x7f\x9b31mb\u2028c\u2029d"), "- Custom Event in a  b c d"),
            (_make_event("ForkEvent", repo="user/हिंदी-🚀-app"), "- Forked user/हिंदी-🚀-app"),
            (_make_event("Push\x00Event", payload={"size": 2}), "- PushEvent in owner/repository"),
            (_make_event("IssuesEvent", payload={"action": "op\x00ened"}), "- IssuesEvent in owner/repository"),
            (_make_event("CreateEvent", payload={"ref_type": "ta\x00g"}), "- CreateEvent in owner/repository"),
            (_make_event("PullRequestReviewEvent", payload={"action": "created", "review": {"state": "appr\x00oved"}}), "- Reviewed a pull request in owner/repository"),
        )
        for ev, expected in cases:
            with self.subTest(ev=ascii(ev)):
                result = format_event(ev)
                self.assertEqual(result, expected)
                for char in _PROHIBITED_CHARS:
                    self.assertNotIn(char, result)


class TestFormatterProperties(unittest.TestCase):
    """Ordering, bullet formatting, determinism, immutability, and silence."""

    def test_all_eleven_events_order_and_output_quality(self) -> None:
        """Covers TC-028 and TC-029 across all 11 supported event types."""
        events = [
            _make_event("PushEvent", payload={"size": 2}),
            _make_event("IssuesEvent", payload={"action": "opened"}),
            _make_event("WatchEvent", payload={"action": "started"}),
            _make_event("ForkEvent"),
            _make_event("CreateEvent", payload={"ref_type": "branch"}),
            _make_event("DeleteEvent", payload={"ref_type": "tag"}),
            _make_event("PullRequestEvent", payload={"action": "closed", "pull_request": {"merged": True}}),
            _make_event("IssueCommentEvent", payload={"action": "created"}),
            _make_event("PullRequestReviewEvent", payload={"action": "created"}),
            _make_event("ReleaseEvent", payload={"action": "published", "release": {"tag_name": "v1.0.0"}}),
            _make_event("PublicEvent", payload={}),
        ]
        expected = [
            "- Pushed 2 commits to owner/repository",
            "- Opened an issue in owner/repository",
            "- Starred owner/repository",
            "- Forked owner/repository",
            "- Created a branch in owner/repository",
            "- Deleted a tag in owner/repository",
            "- Merged a pull request in owner/repository",
            "- Commented on an issue or pull request in owner/repository",
            "- Reviewed a pull request in owner/repository",
            "- Published release v1.0.0 in owner/repository",
            "- Made owner/repository public",
        ]
        snapshot = copy.deepcopy(events)
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            actual = [format_event(ev) for ev in events]
            repeated = [format_event(ev) for ev in events]

        self.assertEqual(actual, expected)
        self.assertEqual(repeated, expected)
        self.assertEqual(events, snapshot)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "")
        for line in actual:
            self.assertTrue(line.startswith("- "))
            self.assertFalse(line.startswith("- - "))
            self.assertEqual(line, line.strip())


if __name__ == "__main__":
    unittest.main()
