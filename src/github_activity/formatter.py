"""Event formatting helpers and dispatch engine for GitHub events."""

from collections.abc import Callable
from typing import Any, Final

from .validation import sanitize_text

_UNKNOWN_REPO: Final[str] = "an unknown repository"
_UNKNOWN_EVENT_TYPE: Final[str] = "Unknown event"

_ISSUE_ACTION_VERBS: Final[dict[str, str]] = {
    "opened": "Opened",
    "closed": "Closed",
    "reopened": "Reopened",
}

_PR_ACTION_VERBS: Final[dict[str, str]] = {
    "opened": "Opened",
    "closed": "Closed",
    "reopened": "Reopened",
}

_CREATE_REF_TYPES: Final[frozenset[str]] = frozenset({"branch", "tag"})
_DELETE_REF_TYPES: Final[frozenset[str]] = frozenset({"branch", "tag"})

_REVIEW_STATE_LABELS: Final[dict[str, str]] = {
    "approved": "approved",
    "changes_requested": "requested changes",
    "commented": "commented",
}


def _is_positive_int(value: object) -> bool:
    """Return True if ``value`` is a positive integer and not a boolean."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _get_payload(event: dict[str, Any]) -> dict[str, Any]:
    """Return ``event['payload']`` when it is a dictionary, else ``{}``."""
    payload = event.get("payload")
    return payload if isinstance(payload, dict) else {}


def _raw_action(payload: dict[str, Any]) -> str | None:
    """Return ``payload['action']`` untouched if it is a string."""
    action = payload.get("action")
    return action if isinstance(action, str) else None


def _safe_field_text(value: object) -> str | None:
    """Sanitize and strip an optional string field, or return ``None``."""
    if not isinstance(value, str):
        return None
    cleaned = sanitize_text(value).strip()
    return cleaned if cleaned else None


def _safe_number(obj: object) -> int | None:
    """Extract a positive non-boolean ``number`` field from a dict."""
    if not isinstance(obj, dict):
        return None
    number = obj.get("number")
    return number if _is_positive_int(number) else None


def _extract_repo_name(event: object) -> str | None:
    """Extract and sanitize ``event['repo']['name']``, or return ``None``."""
    if not isinstance(event, dict):
        return None
    repo = event.get("repo")
    if not isinstance(repo, dict):
        return None
    return _safe_field_text(repo.get("name"))


def _safe_repo_name(event: object) -> str:
    """Return a sanitized repository name or the documented fallback text.

    Args:
        event: Candidate GitHub event dictionary.

    Returns:
        The sanitized ``repo.name`` string preserving original casing and
        valid punctuation, or ``"an unknown repository"`` when unavailable.
    """
    return _extract_repo_name(event) or _UNKNOWN_REPO


def _safe_action(payload: object) -> str | None:
    """Return a sanitized lowercase event action string, or ``None``.

    Args:
        payload: Candidate event payload dictionary.

    Returns:
        Sanitized lowercase ``payload["action"]`` when present and non-empty
        after sanitization; otherwise ``None``.
    """
    if not isinstance(payload, dict):
        return None
    cleaned = _safe_field_text(payload.get("action"))
    return cleaned.lower() if cleaned is not None else None


def _safe_event_type(event: object) -> str:
    """Extract and sanitize ``event['type']`` or return ``"Unknown event"``."""
    if not isinstance(event, dict):
        return _UNKNOWN_EVENT_TYPE
    return _safe_field_text(event.get("type")) or _UNKNOWN_EVENT_TYPE


def _extract_push_commit_count(payload: object) -> int | None:
    """Extract a reliable positive total commit count from ``payload.size``.

    Accepts only ``payload["size"]`` when it is a strictly positive
    non-boolean integer. Does not use ``distinct_size``, ``commits`` array
    length, ``push_id``, SHAs, or refs to infer total commits.

    Args:
        payload: Candidate ``PushEvent`` payload dictionary.

    Returns:
        Positive total commit count when reliably present, else ``None``.
    """
    if not isinstance(payload, dict):
        return None
    raw_size = payload.get("size")
    return raw_size if _is_positive_int(raw_size) else None


def _format_fallback_event(event: object) -> str:
    """Format an unknown or incomplete event as a safe single-line bullet.

    Args:
        event: Candidate GitHub event dictionary.

    Returns:
        A single-line bullet containing the sanitized event type (and
        sanitized repository name when available), without fabricating actions.
    """
    event_type = _safe_event_type(event)
    repo_name = _extract_repo_name(event)
    if repo_name is not None:
        return f"- {event_type} in {repo_name}"
    return f"- {event_type}"


def _format_push_event(event: dict[str, Any]) -> str:
    """Format a ``PushEvent`` using reliable commit counts when available."""
    repo = _safe_repo_name(event)
    count = _extract_push_commit_count(_get_payload(event))
    if count == 1:
        return f"- Pushed 1 commit to {repo}"
    if count is not None:
        return f"- Pushed {count} commits to {repo}"
    return f"- Pushed to {repo}"


def _format_issues_event(event: dict[str, Any]) -> str:
    """Format an ``IssuesEvent`` for supported actions."""
    payload = _get_payload(event)
    verb = _ISSUE_ACTION_VERBS.get(_raw_action(payload) or "")
    if verb is None:
        return _format_fallback_event(event)
    repo = _safe_repo_name(event)
    issue_num = _safe_number(payload.get("issue"))
    if issue_num is not None:
        return f"- {verb} issue #{issue_num} in {repo}"
    return f"- {verb} an issue in {repo}"


def _format_watch_event(event: dict[str, Any]) -> str:
    """Format a ``WatchEvent`` (starring a repository)."""
    payload = _get_payload(event)
    if _raw_action(payload) != "started":
        return _format_fallback_event(event)
    return f"- Starred {_safe_repo_name(event)}"


def _format_fork_event(event: dict[str, Any]) -> str:
    """Format a ``ForkEvent`` without inventing destination metadata."""
    return f"- Forked {_safe_repo_name(event)}"


def _format_create_event(event: dict[str, Any]) -> str:
    """Format a ``CreateEvent`` for repository, branch, or tag creation."""
    payload = _get_payload(event)
    ref_type = payload.get("ref_type")
    repo = _safe_repo_name(event)
    if ref_type == "repository":
        return f"- Created repository {repo}"
    if isinstance(ref_type, str) and ref_type in _CREATE_REF_TYPES:
        return f"- Created a {ref_type} in {repo}"
    return _format_fallback_event(event)


def _format_delete_event(event: dict[str, Any]) -> str:
    """Format a ``DeleteEvent`` for branch or tag deletion."""
    payload = _get_payload(event)
    ref_type = payload.get("ref_type")
    if isinstance(ref_type, str) and ref_type in _DELETE_REF_TYPES:
        return f"- Deleted a {ref_type} in {_safe_repo_name(event)}"
    return _format_fallback_event(event)


def _format_pull_request_event(event: dict[str, Any]) -> str:
    """Format a ``PullRequestEvent``, reporting merges only when explicit."""
    payload = _get_payload(event)
    action = _raw_action(payload)
    verb = _PR_ACTION_VERBS.get(action or "")
    if verb is None:
        return _format_fallback_event(event)
    pr = payload.get("pull_request")
    if action == "closed" and isinstance(pr, dict) and pr.get("merged") is True:
        verb = "Merged"
    repo = _safe_repo_name(event)
    pr_num = _safe_number(pr)
    if pr_num is not None:
        return f"- {verb} pull request #{pr_num} in {repo}"
    return f"- {verb} a pull request in {repo}"


def _format_issue_comment_event(event: dict[str, Any]) -> str:
    """Format an ``IssueCommentEvent`` without exposing raw comment bodies."""
    payload = _get_payload(event)
    if _raw_action(payload) != "created":
        return _format_fallback_event(event)
    repo = _safe_repo_name(event)
    issue = payload.get("issue")
    if isinstance(issue, dict):
        number = _safe_number(issue)
        if isinstance(issue.get("pull_request"), dict):
            target = (
                f"pull request #{number}"
                if number is not None
                else "a pull request"
            )
            return f"- Commented on {target} in {repo}"
        if "pull_request" not in issue and number is not None:
            return f"- Commented on issue #{number} in {repo}"
    return f"- Commented on an issue or pull request in {repo}"


def _format_pull_request_review_event(event: dict[str, Any]) -> str:
    """Format a ``PullRequestReviewEvent`` with trusted review states."""
    payload = _get_payload(event)
    if _raw_action(payload) != "created":
        return _format_fallback_event(event)
    repo = _safe_repo_name(event)
    pr_num = _safe_number(payload.get("pull_request"))
    target = (
        f"pull request #{pr_num}"
        if pr_num is not None
        else "a pull request"
    )
    review = payload.get("review")
    raw_state = review.get("state") if isinstance(review, dict) else None
    label = (
        _REVIEW_STATE_LABELS.get(raw_state)
        if isinstance(raw_state, str)
        else None
    )
    if label is not None:
        return f"- Reviewed {target} in {repo} ({label})"
    return f"- Reviewed {target} in {repo}"


def _format_release_event(event: dict[str, Any]) -> str:
    """Format a ``ReleaseEvent`` without exposing raw release bodies."""
    payload = _get_payload(event)
    if _raw_action(payload) != "published":
        return _format_fallback_event(event)
    repo = _safe_repo_name(event)
    release = payload.get("release")
    tag = _safe_field_text(release.get("tag_name")) if isinstance(release, dict) else None
    if tag is not None:
        return f"- Published release {tag} in {repo}"
    return f"- Published a release in {repo}"


def _format_public_event(event: dict[str, Any]) -> str:
    """Format a ``PublicEvent`` (repository made public)."""
    return f"- Made {_safe_repo_name(event)} public"


_EVENT_FORMATTERS: Final[dict[str, Callable[[dict[str, Any]], str]]] = {
    "PushEvent": _format_push_event,
    "IssuesEvent": _format_issues_event,
    "WatchEvent": _format_watch_event,
    "ForkEvent": _format_fork_event,
    "CreateEvent": _format_create_event,
    "DeleteEvent": _format_delete_event,
    "PullRequestEvent": _format_pull_request_event,
    "IssueCommentEvent": _format_issue_comment_event,
    "PullRequestReviewEvent": _format_pull_request_review_event,
    "ReleaseEvent": _format_release_event,
    "PublicEvent": _format_public_event,
}


def format_event(event: object) -> str:
    """Format a single GitHub event as a safe, single-line bullet string.

    Uses dictionary dispatch on the exact raw event type name so embedded
    control characters cannot accidentally match a recognized event type.

    Args:
        event: Candidate GitHub event dictionary.

    Returns:
        A single-line bullet string prefixed with ``"- "``.
    """
    if not isinstance(event, dict):
        return _format_fallback_event(event)
    raw_type = event.get("type")
    if isinstance(raw_type, str):
        handler = _EVENT_FORMATTERS.get(raw_type)
        if handler is not None:
            return handler(event)
    return _format_fallback_event(event)
