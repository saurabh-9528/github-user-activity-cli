# GitHub User Activity CLI — Requirements Specification

> **Document Status:** Final (Version `0.1.0` — Synchronized with Implemented Code)  
> **Implementation Status:** Implemented and verified (`84` automated test methods passing; `51/51` formal test cases `PASS`).

---

## 1. Functional Requirements

| ID | Category | Requirement | Priority |
|----|----------|-------------|----------|
| FR-001 | CLI Parsing | Accept exactly one required positional argument `<username>` via `argparse`, plus standard `-h`/`--help`. Reject missing username or unexpected extra arguments. | High |
| FR-002 | Validation | Validate `<username>` before making any network request using GitHub username rules: 1–39 ASCII characters, alphanumeric or single hyphens (`-`), cannot start or end with `-`, no consecutive hyphens (`--`), no underscores (`_`), spaces, or control characters. | High |
| FR-003 | API Request | Send an HTTPS `GET` request to `https://api.github.com/users/{username}/events?per_page=30&page=1` with the username safely URL-encoded via `urllib.parse.quote`. | High |
| FR-004 | HTTP Headers | Include `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2026-03-10` (recommended latest; see `04_DATA_MODEL_AND_CLI.md`), and a descriptive `User-Agent` header (e.g., `github-activity-cli/1.0`). | High |
| FR-005 | Timeout | Enforce a maximum blocking network operation timeout of 10 seconds on `urllib.request.urlopen`. | High |
| FR-006 | Response Parsing | Enforce a bounded response read (max 5 MiB), decode the HTTP body as UTF-8, and parse it with `json.loads`. Verify the top-level value is a JSON list (`list`) and skip non-dict elements safely. | High |
| FR-007 | Event Support | Process and format the 11 target event types: `PushEvent`, `IssuesEvent`, `WatchEvent`, `ForkEvent`, `CreateEvent`, `DeleteEvent`, `PullRequestEvent`, `IssueCommentEvent`, `PullRequestReviewEvent`, `ReleaseEvent`, and `PublicEvent`. | High |
| FR-008 | Data Integrity | Display commit counts only when strictly positive non-boolean `payload.size` is present. Never infer counts from `distinct_size` alone, `commits` array length, `push_id`, or SHAs; fall back to `- Pushed to {repo}` when absent. | High |
| FR-009 | Unknown Events | Handle undocumented or unrecognized event types gracefully without crashing, outputting a safe fallback line containing the sanitized event type (and repo name if available). | Medium |
| FR-010 | Output Formatting | Render each event as a single concise, plain-text bullet line prefixed with `- ` in the chronological order returned by the API (newest first). Do not emit ANSI color codes in V1. | High |
| FR-011 | Empty Activity | When the API returns an empty JSON array (`[]`), print `No recent public activity found for <username>.` to `stdout` and exit with code `0`. | Medium |
| FR-012 | HTTP & Rate Limits | Handle HTTP errors clearly (`404`, `403`, `429`, `500`, `503`, and other non-2xx codes). On `403`/`429`, inspect `x-ratelimit-remaining` and `x-ratelimit-reset` headers and report the reset time in human-readable UTC/local format when present. Do not auto-retry in V1. | High |
| FR-013 | Network Errors | Handle DNS failures, refused connections, TLS/SSL failures, and socket timeouts cleanly with actionable messages on `stderr`. | High |
| FR-014 | Exit Codes | Return standardized exit codes (`0` success/empty, `1` usage/validation error, `2` HTTP/API error, `3` network/timeout error, `4` malformed response) and strictly separate normal output (`stdout`) from error messages (`stderr`). | High |

**Total Functional Requirements:** 14 (`FR-001` through `FR-014`).

---

## 2. Non-Functional Requirements

| ID | Category | Requirement | Priority |
|----|----------|-------------|----------|
| NFR-001 | Dependencies | Runtime code must use only Python 3.11+ standard library modules. External runtime libraries (`requests`, `httpx`, `click`, `rich`, etc.) are prohibited. | High |
| NFR-002 | Performance | Network requests must time out at 10 seconds maximum. Local parsing, sanitization, and formatting of 30 events must complete in under 100 ms on typical hardware. | Medium |
| NFR-003 | Security | Use HTTPS only against fixed host `api.github.com` with default TLS certificate verification. Reject unexpected redirects to other hosts or non-HTTPS schemes. Reject control characters in CLI input. Sanitize untrusted API string fields (ANSI escapes and C0/C1 control chars) before printing. Cap response size at 5 MiB. Do not store or transmit credentials. | High |
| NFR-004 | Compatibility | Must run on Windows (primary target, PowerShell/CMD) and remain cross-platform compatible with macOS and Linux. | High |
| NFR-005 | Reliability | Never crash with an unhandled Python traceback for expected error conditions (bad input, HTTP failures, timeouts, invalid JSON, partial/null event payloads). | High |
| NFR-006 | Usability | Output and error messages must be concise, plain-English, and actionable (e.g., advising when rate limit resets or showing correct usage). | Medium |
| NFR-007 | Maintainability | Follow modular separation of concerns with small, single-responsibility modules, type annotations, and clear docstrings. | Medium |
| NFR-008 | Testability | Design I/O boundaries so unit and CLI tests can mock HTTP calls and inspect stdout/stderr/exit codes using `unittest` and `unittest.mock` without network access. | High |
| NFR-009 | Privacy / Statelessness | Fetch public activity only. Do not maintain a database, cache files, persistent state, or background polling tasks. | Medium |
| NFR-010 | API Resilience | Pin `X-GitHub-Api-Version` (`2026-03-10` recommended) and access nested JSON fields defensively so upstream schema changes degrade gracefully. | Medium |

**Total Non-Functional Requirements:** 10 (`NFR-001` through `NFR-010`).

---

## 3. User Stories

| Story ID | User Story | Related Requirements |
|----------|------------|----------------------|
| US-01 | As a developer, I want to run `github-activity <username>` to quickly read a user's recent public GitHub activity in my terminal without opening a browser. | FR-001, FR-003, FR-004, FR-006, FR-007, FR-010, NFR-006 |
| US-02 | As a developer, I want truthful event descriptions that never invent missing commit counts or crash on unfamiliar event types. | FR-007, FR-008, FR-009, NFR-005, NFR-010 |
| US-03 | As a user, I want clear feedback when a username has no recent public activity so I know the command succeeded. | FR-011, FR-014 |
| US-04 | As a user, I want immediate validation feedback for missing, extra, or invalid usernames without wasting an API request. | FR-001, FR-002, FR-014, NFR-003 |
| US-05 | As a user, I want readable error messages for nonexistent users, rate limits, server outages, and network timeouts so I know how to respond. | FR-005, FR-012, FR-013, FR-014, NFR-005 |
| US-06 | As a security-conscious user, I want untrusted API text sanitized so malicious repository names or titles cannot manipulate my terminal. | FR-002, NFR-003 |
| US-07 | As a Windows user, I want the CLI to work out of the box with standard Python 3.11+ and zero extra installs. | NFR-001, NFR-004, NFR-009 |
| US-08 | As a maintainer, I want a modular, mockable codebase tested via `unittest` so I can verify behavior offline. | NFR-007, NFR-008 |

---

## 4. Acceptance Criteria

| AC ID | Criterion |
|-------|-----------|
| AC-01 | Running `github-activity <valid-username>` (or `python -m github_activity <valid-username>`) sends one HTTPS `GET` request with the required headers and prints up to 30 formatted plain-text bullet lines to `stdout` with exit code `0`. |
| AC-02 | Running `github-activity` with no arguments, extra arguments, empty string, or an invalid username writes a clear message to `stderr`, performs zero HTTP requests, and exits with code `1`. |
| AC-03 | `PushEvent` displays a commit count only when a reliable non-negative integer count exists; otherwise it prints a truthful fallback without fabricating a number. |
| AC-04 | `WatchEvent` is reported as starring the repository (matching GitHub's official semantics). |
| AC-05 | All 11 documented event types and unknown event types render cleanly even when `payload`, `repo`, `actor`, or sub-fields are missing or `null`. |
| AC-06 | Empty API arrays (`[]`) print `No recent public activity found for <username>.` to `stdout` and exit `0`. |
| AC-07 | HTTP `403`/`429` with `x-ratelimit-remaining: 0` prints a rate-limit error message including reset timestamp (when available) to `stderr` and exits `2`. |
| AC-08 | HTTP `404`, `500`, `503` (and `410` unsupported API version) print specific error messages to `stderr` and exit `2`. |
| AC-09 | Network timeouts (>10 s), DNS failures, connection failures, and unexpected non-HTTPS/off-host redirects print clear messages to `stderr` and exit `3`. |
| AC-10 | Malformed JSON, non-list top-level JSON, or responses exceeding 5 MiB print a clear error message to `stderr` and exit `4`. |
| AC-11 | Control characters and ANSI escape sequences in untrusted strings never appear raw in terminal output. |
| AC-12 | No third-party runtime packages are imported anywhere in `src/github_activity/`, and raw Python tracebacks are not exposed on expected errors. |

---

## 5. Detailed Requirement Specifications

### 5.1 Username Validation (`FR-002`)

Per official GitHub username rules:
- Length: **1 to 39 characters**.
- Allowed characters: ASCII letters (`A-Z`, `a-z`), digits (`0-9`), and single hyphens (`-`).
- Cannot begin or end with a hyphen (`-`).
- Cannot contain consecutive hyphens (`--`).
- Disallowed: underscores (`_`), spaces, dots (`.`), `@`, `/`, `\`, query characters (`?`, `&`, `#`), non-ASCII characters, and ASCII control characters (`\x00`–`\x1f`, `\x7f`).
- Reference regex: `^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$` (with `re.ASCII` and `fullmatch` to prevent trailing-newline bypass).

### 5.2 API Communication (`FR-003`, `FR-004`, `FR-005`)

- Endpoint: `https://api.github.com/users/{username}/events?per_page=30&page=1`
- Method: `GET`
- Headers:
  - `Accept: application/vnd.github+json`
  - `X-GitHub-Api-Version: 2026-03-10` (latest supported version; see [04_DATA_MODEL_AND_CLI.md](04_DATA_MODEL_AND_CLI.md) Section 3.2 for comparison with `2022-11-28`)
  - `User-Agent: github-activity-cli/1.0`
- Timeout: `10` seconds passed to `urllib.request.urlopen(..., timeout=10)`.
- Note: Python's `urllib.request.urlopen` applies a single blocking socket timeout across connection/read operations; it does not expose separate DNS vs. TCP connect timeout knobs in the standard library.

### 5.3 Event Processing (`FR-007`, `FR-008`, `FR-009`)

Exact payload fields and fallback rules for all 11 event types are specified in [04_DATA_MODEL_AND_CLI.md](04_DATA_MODEL_AND_CLI.md). Key requirements:
- Use defensive `.get()` access and type checks (`isinstance(..., dict)`, `isinstance(..., str)`, `isinstance(..., int) and not isinstance(..., bool)`).
- Never crash on `None`, empty dicts, or unexpected types.
- Preserve API ordering (newest first).

### 5.4 Terminal Formatting (`FR-010`, `NFR-003`)

- One event per line, prefixed with `- `.
- Plain text only (no ANSI color or cursor codes).
- Strip/sanitize ANSI escape sequences (CSI/OSC) and C0/C1 control characters from any API-supplied text before rendering.
- Keep wording consistent and concise (e.g., `- Starred owner/repo`, `- Forked owner/repo`, `- Opened an issue in owner/repo`).

### 5.5 Error Handling & Exit Codes (`FR-012`, `FR-013`, `FR-014`)

| Exit Code | Error Class | Scenarios |
|-----------|-------------|-----------|
| `0` | None | Activity printed, empty activity message printed, or `--help` displayed |
| `1` | Usage / Validation | Missing username, extra args, invalid username format |
| `2` | API / HTTP | HTTP 404 (user not found), HTTP 403/429 (rate limit or forbidden), HTTP 500, HTTP 503, other HTTP errors |
| `3` | Network | Socket timeout (>10 s), DNS resolution failure, connection refused/reset, TLS/SSL error |
| `4` | Response Format | Invalid UTF-8/JSON body or unexpected non-list top-level JSON structure |

---

## 6. Requirements Traceability Matrix (Bidirectional)

| Req ID | AC ID(s) | User Story | Planned Module(s) | Implementation Task(s) | Test Case ID(s) / Verification |
|--------|----------|------------|-------------------|------------------------|--------------------------------|
| FR-001 | AC-01, AC-02 | US-01, US-04 | `cli.py`, `__main__.py`, `pyproject.toml` | T-009, T-010, T-014 | TC-001, TC-003, TC-004, TC-040, TC-051 (`TestCLIArgumentParsing`, `TestCLIHelp`, `TestCLIOptionDiagnostics`) |
| FR-002 | AC-02 | US-04, US-06 | `validation.py`, `cli.py` | T-004, T-011 | TC-002, TC-020, TC-022–TC-026, TC-034–TC-036 (`TestValidateUsername`, `TestUsernameBoundaries`, `TestUsernameInvalidInputs`, `TestCLIUsernameValidation`) |
| FR-003 | AC-01 | US-01 | `client.py` | T-005, T-012 | TC-001, TC-037 (`TestRequestConstruction.test_request_url_headers_and_default_timeout`) |
| FR-004 | AC-01 | US-01 | `client.py` | T-005, T-012 | TC-037 (`TestRequestConstruction.test_request_url_headers_and_default_timeout`) |
| FR-005 | AC-09 | US-05 | `client.py` | T-005, T-012 | TC-007, TC-030 (`TestRequestConstruction.test_explicit_timeout_is_forwarded`, `TestNetworkErrors`) |
| FR-006 | AC-10 | US-01 | `client.py` | T-005, T-012 | TC-014, TC-038, TC-049 (`TestResponseValidation`, `TestResponseSizeLimits`) |
| FR-007 | AC-04, AC-05 | US-01, US-02 | `formatter.py` | T-008, T-013 | TC-021, TC-027, TC-028, TC-041–TC-045 (`tests/test_formatter.py`) |
| FR-008 | AC-03, AC-05 | US-02 | `formatter.py` | T-007, T-013 | TC-015, TC-017, TC-018, TC-039 (`TestPushEventFormatting`) |
| FR-009 | AC-05 | US-02 | `formatter.py` | T-008, T-013 | TC-016 (`TestUnknownEventFormatting`) |
| FR-010 | AC-01 | US-01 | `formatter.py`, `cli.py` | T-007, T-009, T-013, T-014 | TC-001, TC-028, TC-029 (`TestFormatterProperties`, `TestCLIIntegration`) |
| FR-011 | AC-06 | US-03 | `cli.py` | T-009, T-014 | TC-006 (`TestCLIEmptyActivity`) |
| FR-012 | AC-07, AC-08 | US-05 | `client.py`, `errors.py` | T-003, T-006, T-012 | TC-005, TC-009–TC-013, TC-019 (`TestHTTPErrorHandling`, `TestRateLimitHandling`) |
| FR-013 | AC-09 | US-05 | `client.py`, `errors.py` | T-003, T-006, T-012 | TC-007, TC-008, TC-050 (`TestNetworkErrors`, `TestRedirectHandling`) |
| FR-014 | AC-02, AC-06–10 | US-03, US-04, US-05 | `cli.py`, `errors.py` | T-003, T-009, T-014 | TC-003, TC-004, TC-006, TC-007, TC-010, TC-012, TC-014, TC-032 (`TestCLIErrorHandling.test_exit_code_matrix`) |
| NFR-001 | AC-12 | US-07 | All `src/` modules | T-002–T-009, T-014 | TC-046 (`TestStandardLibraryCompliance`) |
| NFR-002 | AC-09 | US-01, US-05 | `client.py`, `formatter.py`, `cli.py` | T-005, T-007, T-013, `PERF-001` | TC-007, TC-030 + startup benchmarks (`TestCLILazyImport`) |
| NFR-003 | AC-09–11 | US-04, US-06 | `validation.py`, `client.py`, `formatter.py`, `cli.py` | T-004, T-005, T-011–T-013, `BUG-001` | TC-020, TC-033, TC-047, TC-049, TC-050 (`TestCLIOutputEncoding`) |
| NFR-004 | AC-01 | US-07 | `cli.py`, `formatter.py`, `pyproject.toml` | T-009, T-010, T-016 | TC-048 (historical `T-016`), TC-051 (`TestCLIEntryPoint`) |
| NFR-005 | AC-05, AC-12 | US-02, US-05 | All `src/` modules | T-003–T-009, `F-005` | TC-014, TC-015, TC-017, TC-031, TC-038, TC-049 (`TestCLIBrokenPipe`) |
| NFR-006 | AC-01 | US-01 | `formatter.py`, `errors.py` | T-003, T-008 | TC-001, TC-031 |
| NFR-007 | — | US-08 | Architecture | T-002–T-009 | Design & code review |
| NFR-008 | — | US-08 | All `src/` & `tests/` | T-011–T-015 | Full offline `unittest` suite |
| NFR-009 | — | US-07 | Architecture | T-005, T-009 | Code review (no DB/cache/polling) |
| NFR-010 | AC-05 | US-02 | `client.py`, `formatter.py` | T-005, T-008, T-012 | TC-015, TC-016, TC-037 |

---

## 7. Official References

- GitHub Username Rules: <https://docs.github.com/en/enterprise-cloud@latest/admin/managing-iam/iam-configuration-reference/username-considerations-for-external-authentication>
- GitHub REST API — Activity Events: <https://docs.github.com/en/rest/activity/events>
- GitHub REST API — Event Types: <https://docs.github.com/en/rest/using-the-rest-api/github-event-types>
- GitHub REST API — Rate Limits: <https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api>
- Python `argparse`: <https://docs.python.org/3/library/argparse.html>
- Python `urllib.request`: <https://docs.python.org/3/library/urllib.request.html>
