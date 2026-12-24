# GitHub User Activity CLI — Project Brief

> **Document Status:** Final (Version `0.1.0` — Synchronized with Implemented Code)  
> **Implementation Status:** Complete (`T-001`–`T-016` implemented and verified; `84` automated test methods passing; `51/51` formal test cases `PASS`).

---

## 1. Project Introduction

**GitHub User Activity CLI** (`github-activity`) is a lightweight, zero-dependency Python command-line application that retrieves the recent public activity of a specified GitHub user from the official GitHub REST API and prints it in a clean, readable, plain-text terminal format.

Intended invocation:

```text
github-activity <username>
```

Example:

```text
github-activity saurabh-9528
```

Illustrative output (exact phrasing depends on available API payload data):

```text
- Pushed 3 commits to username/repository
- Opened an issue in username/repository
- Starred username/repository
- Created a branch in username/repository
- Forked username/repository
```

> **Note:** Commit counts are displayed **only** when reliable data is present in the API response. Missing information is never fabricated.

---

## 2. Problem Statement

Developers, reviewers, and learners frequently want to check a GitHub user's recent public activity directly from the terminal without:

- Opening a web browser and navigating GitHub profile pages.
- Installing heavy third-party CLI packages, frameworks, or HTTP clients.
- Creating or configuring authentication tokens for simple public lookups.

This project fills that gap with a minimal, standard-library-only Python CLI tool that handles real-world API limitations, missing payload fields, and network failures gracefully.

---

## 3. Project Objectives

1. Fetch recent public activity (up to 30 events per initial request) for a valid GitHub username using `GET https://api.github.com/users/{username}/events`.
2. Format supported GitHub event types into clear, consistent, plain-text bullet points for terminal output.
3. Never fabricate missing data (such as commit counts omitted by the GitHub Events API).
4. Enforce strict standard-library-only runtime dependencies on Python 3.11+.
5. Validate input usernames and sanitize untrusted API text against terminal control-character injection.
6. Handle empty activity, network failures, timeouts, rate limits, HTTP errors, and malformed responses gracefully with meaningful error messages and predictable exit codes.
7. Maintain a clean, modular, easily testable architecture with Windows compatibility as a baseline.

---

## 4. Target Users

| User Group | Primary Need |
|------------|--------------|
| Software Developers | Quickly inspect their own or a collaborator's recent public GitHub actions from the terminal. |
| Code Reviewers / Maintainers | Check recent public repository interactions of a contributor. |
| Students & Learners | Study a real-world, documentation-first CLI built purely with the Python standard library. |
| Automation / Script Users | Run a predictable, dependency-free CLI with well-defined exit codes and plain-text output. |

---

## 5. Use Cases

| Use Case ID | Scenario | Example Command | Expected Outcome |
|-------------|----------|-----------------|------------------|
| UC-01 | View recent public activity | `github-activity saurabh-9528` | Displays up to 30 formatted public events and exits `0`. |
| UC-02 | User exists with no recent public activity | `github-activity <quiet-user>` | Displays a friendly "no recent public activity" message and exits `0`. |
| UC-03 | Missing username argument | `github-activity` | Displays usage/error message on `stderr` and exits `1`. |
| UC-04 | Invalid username format | `github-activity bad_user!` | Rejects before making any network call; prints error on `stderr`; exits `1`. |
| UC-05 | Non-existent GitHub user | `github-activity <missing-user>` | Reports HTTP 404 user not found on `stderr` and exits `2`. |
| UC-06 | Rate limit exceeded | `github-activity <username>` | Reports HTTP 403/429 rate-limit error (with reset time if provided) on `stderr` and exits `2`. |
| UC-07 | Network failure or timeout | `github-activity <username>` | Reports network/timeout error on `stderr` and exits `3`. |
| UC-08 | Request CLI help | `github-activity --help` | Displays help text and exits `0`. |

---

## 6. Project Scope

### 6.1 In-Scope Features (Implemented V1 — `0.1.0`)

- CLI argument parsing with `argparse` (single required positional `<username>` argument, `-h`/`--help`).
- Pre-request GitHub username validation.
- Single unauthenticated HTTPS `GET` request to `https://api.github.com/users/{username}/events?per_page=30`.
- Explicit GitHub REST API headers (`Accept`, `X-GitHub-Api-Version`, `User-Agent`).
- 10-second socket timeout for network operations.
- Parsing and formatting of 11 documented GitHub event types (`PushEvent`, `IssuesEvent`, `WatchEvent`, `ForkEvent`, `CreateEvent`, `DeleteEvent`, `PullRequestEvent`, `IssueCommentEvent`, `PullRequestReviewEvent`, `ReleaseEvent`, `PublicEvent`).
- Safe fallback formatting for unknown event types, missing repositories, missing payloads, and absent commit counts.
- Terminal control-character sanitization on untrusted API strings before display.
- Plain-text bulleted output to `stdout` and error messages to `stderr`.
- Clear handling of empty activity, HTTP errors (`403`, `404`, `429`, `500`, `503`), rate limits, network/DNS/timeout errors, and malformed JSON.
- Unit and CLI test suite using `unittest` and `unittest.mock` (to be written in the implementation phase).

### 6.2 Out-of-Scope Features (V1)

- User authentication (PAT, OAuth, GitHub App tokens) and private activity access.
- Local database, persistent storage, or disk caching.
- Automatic background polling or daemon mode.
- Automatic retry loops on rate limit or transient server failures.
- Multi-page pagination beyond the initial 30 events.
- CLI flags for filtering by event type, date range, repository, or JSON output format.
- ANSI colorized terminal output or TUI widgets.
- Third-party runtime dependencies (`requests`, `httpx`, `click`, `rich`, etc.).

---

## 7. Technology Stack

| Layer | Choice | Purpose |
|-------|--------|---------|
| Runtime | Python 3.11+ (workspace currently has Python 3.14.10) | Core execution environment |
| CLI Parsing | `argparse` | Positional username parsing and `--help` |
| HTTP Client | `urllib.request`, `urllib.error`, `urllib.parse` | HTTPS API requests, URL encoding, error handling |
| Data Parsing | `json` | Decoding API JSON responses |
| Validation & Sanitization | `re` | Username validation and control-character stripping |
| Time Handling | `datetime` | Formatting rate-limit reset timestamps (`x-ratelimit-reset`) |
| Process I/O & Exit | `sys` | Writing to `stdout`/`stderr` and returning exit codes |
| Testing (Dev) | `unittest`, `unittest.mock` | Isolated unit, CLI, and mocked API testing |

External runtime libraries and frameworks are **prohibited**.

---

## 8. Technical Constraints

1. **Zero external runtime dependencies:** Only Python standard library modules may be imported by runtime code.
2. **Python version:** Must target Python 3.11 or higher.
3. **Unauthenticated rate limit:** GitHub enforces a primary rate limit of **60 requests per hour per IP address** for unauthenticated REST API requests.
4. **Events API window:** GitHub's user events endpoint returns up to **300 events** total and only events from the **past 30 days**. V1 requests up to **30 events** per invocation.
5. **Network timeout:** Maximum blocking socket timeout of **10 seconds**.
6. **Data integrity:** Never fabricate missing commit counts or unavailable fields.
7. **Platform support:** Windows compatibility is required; macOS and Linux compatibility is preferred.

---

## 9. Assumptions

- Users have internet access to reach `https://api.github.com`.
- GitHub REST API version `2026-03-10` (latest) or `2022-11-28` (baseline default, supported for at least 24 months after a newer release) remains supported during V1.
- The local Python environment supports UTF-8 or gracefully handles non-ASCII characters in Windows consoles.
- Installation/invocation baseline uses `src/github_activity/`, a minimal `pyproject.toml` (`include = ["github_activity"]`, `namespaces = false`), the `github-activity` console script, and `python -m github_activity <username>`.

---

## 10. Risks and Mitigation

| Risk ID | Risk | Likelihood | Impact | Mitigation |
|---------|------|------------|--------|------------|
| R-01 | GitHub Events API omits `PushEvent` commit counts/lists (confirmed in late-2025 API updates and live `T-016` check) | High | Medium | Never fabricate counts; use strictly positive non-boolean `payload.size` only and fall back to `- Pushed to {repo}` when absent. |
| R-02 | Unauthenticated IP rate limit exhaustion (60 req/hr) | Medium | Medium | Single request per run; inspect `x-ratelimit-remaining` and `x-ratelimit-reset`; fail cleanly with actionable guidance. |
| R-03 | Network timeouts, DNS failures, or proxy blocks | Medium | Medium | Enforce 10-second timeout; catch `URLError`/`TimeoutError`/`OSError`; return exit code `3`. |
| R-04 | Untrusted text in repo names/titles containing terminal escape sequences | Low | High | Strip/sanitize ANSI escape sequences and C0/C1 control characters before printing to terminal. |
| R-05 | Windows console encoding issues with Unicode characters in titles/messages | Medium | Low | Use plain ASCII punctuation in output templates and handle encoding safely without crashing. |
| R-06 | GitHub API schema evolution for specific event types | Medium | Medium | Pin `X-GitHub-Api-Version: 2026-03-10` and use defensive `.get()` field access with fallbacks. |

---

## 11. Confirmed Version 1 Decisions (`0.1.0`)

All decisions below are **implemented and verified**:

1. Public GitHub activity only (no authentication required).
2. No database, no persistent storage, and no caching in V1.
3. No automatic background polling and no automatic retry loop.
4. Maximum 30 recent events per single request (`per_page=30`).
5. 10-second blocking socket timeout via `urllib.request.urlopen(..., timeout=10)`.
6. Plain-text bulleted terminal output (no ANSI colors).
7. Standard library runtime dependencies only (Python 3.11+).
8. Windows compatibility required; cross-platform preferred.
9. Standardized exit codes: `0` success/empty, `1` input/usage error, `2` HTTP/API error, `3` network error, `4` malformed response.
10. `src/github_activity/` package layout with a minimal `pyproject.toml`, `github-activity` console script entry point, and `python -m github_activity` support.
11. Proportionate safeguards: fixed `api.github.com` hostname, default HTTPS certificate verification, redirect host/scheme validation, and 5 MiB max response size cap.

---

## 12. Success Criteria

- `github-activity <username>` fetches and prints readable activity for a valid public user with zero external runtime packages.
- All 11 target event types render accurately using verified payload fields, and missing commit counts are never fabricated.
- Unknown events and incomplete payloads never cause unhandled crashes.
- Empty activity, invalid input, rate limits, HTTP errors, network errors, and malformed JSON return documented messages and exit codes.
- All `51` planned formal test cases in `DOC/05_TEST_PLAN.md` pass (`50` offline automated + `1` historical live `T-016` smoke check `TC-048`), with `84` automated `unittest` methods passing.
- The tool runs cleanly on Windows with Python 3.11+.

---

## 13. Future Enhancements (Post-V1)

- Optional Personal Access Token support via environment variable for higher rate limits (5,000 req/hr).
- `ETag` / `If-None-Match` conditional requests and local short-lived caching.
- Pagination support (`--page`, `--limit`, or `Link` header traversal).
- Event-type filtering flags (e.g., `--type PushEvent`).
- Optional `--json` structured output mode for scripting.
- Optional ANSI color output with `--no-color` and `NO_COLOR` support.
- Optional secondary API lookup for `PushEvent` commit counts when explicitly requested.

---

## 14. Official References

- GitHub REST API — Activity Events: <https://docs.github.com/en/rest/activity/events>
- GitHub REST API — GitHub Event Types: <https://docs.github.com/en/rest/using-the-rest-api/github-event-types>
- GitHub REST API — Rate Limits: <https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api>
- Python Standard Library — `urllib.request`: <https://docs.python.org/3/library/urllib.request.html>
- Python Standard Library — `argparse`: <https://docs.python.org/3/library/argparse.html>
