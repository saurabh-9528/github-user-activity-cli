# GitHub User Activity CLI — Test Plan

> **Document Status:** Final (Version `0.1.0` — Synchronized with Automated & Historical Live Verification)  
> **Execution Status:** **`84` automated `unittest` methods passing** (`test_validation.py`: `16`, `test_client.py`: `23`, `test_formatter.py`: `19`, `test_cli.py`: `26`). All **`51/51`** formal test cases are **`PASS`** (`50` offline automated + `1` historical live `T-016` smoke check `TC-048`).

---

## 1. Testing Strategy

Testing will use Python's standard library **`unittest`** and **`unittest.mock`** with **zero live network dependency** for automated runs.

| Testing Layer | Scope | Tooling |
|---------------|-------|---------|
| Unit Testing | `validation.py`, `client.py`, `formatter.py`, `errors.py` in isolation | `unittest`, `unittest.mock` |
| CLI Testing | `cli.main(argv)` argument parsing, `stdout`/`stderr` separation, exit codes `0`–`4` | `unittest`, `io.StringIO`, `contextlib.redirect_stdout`/`stderr` |
| API Mocking | Simulated `200`, `403`, `404`, `429`, `500`, `503`, timeouts, DNS errors, invalid JSON, headers | `unittest.mock.patch` on `urllib.request.urlopen` |
| Integration Testing (Offline) | End-to-end `cli.main()` → `validation` → mocked `client` → `formatter` → terminal output | `unittest` |
| Negative & Boundary Testing | Empty string, 1-char, 39-char, 40-char, hyphens, underscores, control chars, extra args | `unittest` |
| Security Validation | Terminal escape sequence injection (ANSI CSI/OSC), C0/C1 control chars, newline/null injection, URL encoding | `unittest` |
| Regression Testing | Re-run full offline suite before completing each milestone | `python -m unittest discover -s tests` |
| Performance Testing | Verify local formatting of 30 events < 100 ms and timeout argument equals 10 s | `unittest`, `time.perf_counter` |
| Manual Testing | Post-implementation smoke check against live GitHub API on Windows PowerShell/CMD | Manual run (rate-limit aware) |

---

## 2. Test Environment Requirements

- Python 3.11+ (current workspace has Python 3.14.10).
- Windows PowerShell/CMD (primary target); macOS/Linux optional cross-platform check.
- Zero third-party test packages (no `pytest`, no `responses`, no `coverage` required).

---

## 3. Detailed Test Cases (51 Cases)

All execution statuses reflect verified results (`50` offline automated + `TC-048` historical live `T-016` check on 25 December 2026 IST, Windows 11, Python 3.14.10).

| Test Case ID | Related Req ID | Test Scenario | Preconditions | Input | Expected Result | Priority | Testing Type | Execution Status |
|--------------|----------------|---------------|---------------|-------|-----------------|----------|--------------|------------------|
| TC-001 | FR-001, FR-003, FR-010, NFR-006 | Valid username with public activity | Mock `urlopen` returns 200 OK with sample events | `github-activity saurabh-9528` | Formatted `- ...` bullet lines written to `stdout`; empty `stderr`; exit `0` | High | Integration | PASS |
| TC-002 | FR-002 | Invalid username containing `@` | None | `github-activity user@name` | Error on `stderr`; zero network calls; exit `1` | High | Unit | PASS |
| TC-003 | FR-001, FR-014 | Missing username argument | None | `github-activity` | Usage/error message on `stderr`; zero network calls; exit `1` | High | CLI | PASS |
| TC-004 | FR-001, FR-014 | Extra positional argument | None | `github-activity saurabh-9528 extra` | Argument error on `stderr`; zero network calls; exit `1` | Medium | CLI | PASS |
| TC-005 | FR-012, FR-014 | Non-existent user (404) | Mock `urlopen` raises `HTTPError(404)` | `github-activity nonexistent-user-123` | `"was not found"` error on `stderr`; exit `2` | High | Unit | PASS |
| TC-006 | FR-011, FR-014 | Empty activity array (`[]`) | Mock `urlopen` returns 200 OK with `[]` | `github-activity quiet-user` | `stdout` contains `No recent public activity found for quiet-user.`; exit `0` | High | Integration | PASS |
| TC-007 | FR-005, FR-013, FR-014, NFR-002 | Connection / socket timeout (10 s) | Mock `urlopen` raises `TimeoutError` or `URLError(socket.timeout())` | `github-activity saurabh-9528` | Timeout error message on `stderr`; exit `3` | High | Unit | PASS |
| TC-008 | FR-013, FR-014 | DNS resolution failure | Mock `urlopen` raises `URLError(socket.gaierror(...))` | `github-activity saurabh-9528` | Network/DNS error message on `stderr`; exit `3` | High | Unit | PASS |
| TC-009 | FR-012, FR-014 | HTTP 403 Forbidden (not rate limited) | Mock `urlopen` raises `HTTPError(403)` with `x-ratelimit-remaining: 10` | `github-activity saurabh-9528` | Forbidden HTTP 403 error message on `stderr`; exit `2` | High | Unit | PASS |
| TC-010 | FR-012, FR-014 | HTTP 404 Not Found with mock payload | Mock `urlopen` raises `HTTPError(404)` | `github-activity missing-user` | Clear user-not-found message on `stderr`; exit `2` | High | Unit | PASS |
| TC-011 | FR-012, FR-014 | HTTP 429 Too Many Requests | Mock `urlopen` raises `HTTPError(429)` with `x-ratelimit-remaining: 0`, `x-ratelimit-reset: 1800000000` | `github-activity saurabh-9528` | Rate-limit error with formatted reset time on `stderr`; exit `2` | High | Unit | PASS |
| TC-012 | FR-012, FR-014 | HTTP 500 Internal Server Error | Mock `urlopen` raises `HTTPError(500)` | `github-activity saurabh-9528` | Server error (500) message on `stderr`; exit `2` | Medium | Unit | PASS |
| TC-013 | FR-012, FR-014 | HTTP 503 Service Unavailable | Mock `urlopen` raises `HTTPError(503)` | `github-activity saurabh-9528` | Service unavailable (503) message on `stderr`; exit `2` | Medium | Unit | PASS |
| TC-014 | FR-006, FR-014, NFR-005 | Invalid JSON response body | Mock `urlopen` returns `"{not-json"` | `github-activity saurabh-9528` | Malformed JSON error on `stderr`; exit `4` | High | Unit | PASS |
| TC-015 | FR-008, NFR-005, NFR-010 | Event missing `payload` or `payload: null` | Mock event dict has no `payload` key or `None` | `[{"type": "IssuesEvent", "repo": {"name": "a/b"}}]` | Renders safe fallback without crashing; exit `0` | Medium | Unit | PASS |
| TC-016 | FR-009, NFR-010 | Unknown event type | Mock event `{"type": "FutureCustomEvent", "repo": {"name": "a/b"}}` | `github-activity saurabh-9528` | Renders `- FutureCustomEvent in a/b` without crashing; exit `0` | Medium | Unit | PASS |
| TC-017 | FR-008, NFR-005 | Missing repository information | Mock event has no `repo` key or `repo: null` | `[{"type": "WatchEvent", "payload": {"action": "started"}}]` | Renders `- Starred a repository` without crashing; exit `0` | Medium | Unit | PASS |
| TC-018 | FR-008 | `PushEvent` missing commit count (late-2025 API behavior) | Mock `PushEvent` has only `ref`, `head`, `before` (no `size`) | `github-activity saurabh-9528` | Renders `- Pushed to a/b` (does **NOT** fabricate a count); exit `0` | High | Unit | PASS |
| TC-019 | FR-012, FR-014 | API rate limit exhaustion via HTTP 403 | Mock `HTTPError(403)` with `x-ratelimit-remaining: 0`, `x-ratelimit-reset: 1800000000` | `github-activity saurabh-9528` | Reports rate limit exhausted (60 req/hr) and reset timestamp on `stderr`; exit `2`; no auto-retry | High | Integration | PASS |
| TC-020 | FR-002, NFR-003 | Unsafe control characters in username | None | `github-activity "user\x00\x1b[31m"` | Rejected before HTTP request; error on `stderr`; exit `1` | High | Security | PASS |
| TC-021 | FR-007, FR-010 | Single-event activity response | Mock returns 1 `ForkEvent` | `github-activity one-event-user` | Prints 1 bullet line `- Forked a/b`; exit `0` | Low | Integration | PASS |
| TC-022 | FR-002 | Mixed-case valid username | Mock returns 200 OK | `github-activity Saurabh-9528` | Accepted by validator; API request sent; exit `0` | Medium | Unit | PASS |
| TC-023 | FR-002 | Maximum username length (39 chars) | Mock returns 200 OK | `"a" * 39` (exact 39 chars) | Accepted by validator; exit `0` | Medium | Boundary | PASS |
| TC-024 | FR-002 | Minimum username length (1 char) | Mock returns 200 OK | `github-activity a` | Accepted by validator; exit `0` | Medium | Boundary | PASS |
| TC-025 | FR-002 | Username containing underscore (`_`) | None | `github-activity user_name_123` | Rejected per GitHub rules; error on `stderr`; exit `1` | High | Negative | PASS |
| TC-026 | FR-002 | Username exceeding max length (40 chars) | None | `"a" * 40` (exact 40 chars) | Rejected by validator; error on `stderr`; exit `1` | Medium | Boundary | PASS |
| TC-027 | FR-007 | `PushEvent` with reliable `size: 3` (revised policy) | Mock `PushEvent` has `size: 3` | `github-activity saurabh-9528` | Renders `- Pushed 3 commits to a/b` (`distinct_size` alone is ignored) | High | Unit | PASS |
| TC-028 | FR-007, FR-010 | Mixed event types batch | Mock returns `PushEvent`, `IssuesEvent`, `WatchEvent`, `ForkEvent`, `CreateEvent` | `github-activity saurabh-9528` | All 5 bullet lines rendered cleanly | High | Integration | PASS |
| TC-029 | FR-010 | Event ordering preserved | Mock returns 3 events ordered newest → oldest | `github-activity saurabh-9528` | Output lines preserve exact API order | Medium | Unit | PASS |
| TC-030 | FR-005, NFR-002 | Timeout parameter & local formatting performance | Mock returns 30 realistic events | `github-activity saurabh-9528` | `urlopen` called with `timeout=10`; local formatting completes in < 100 ms | Medium | Performance | PASS |
| TC-031 | NFR-005, NFR-006 | Error message clarity & no raw traceback | Simulate HTTP, network, and JSON errors | Various failing invocations | Human-readable `Error: ...` message on `stderr`; zero Python tracebacks | High | Usability | PASS |
| TC-032 | FR-014 | Exit code matrix check | Mock each failure class | Success, bad arg, 404, timeout, bad JSON | Exit codes are strictly `0`, `1`, `2`, `3`, `4` respectively | High | CLI | PASS |
| TC-033 | NFR-003 | ANSI escape injection in API `repo.name` | Mock returns `repo.name = "\x1b[31mevil\x1b[0m/repo"` | `github-activity saurabh-9528` | Escape sequence stripped; raw `\x1b` not emitted to `stdout` | High | Security | PASS |
| TC-034 | FR-002 | Empty string username | None | `github-activity ""` | Rejected by validator; error on `stderr`; exit `1` | Medium | Boundary | PASS |
| TC-035 | FR-002 | Hyphen boundary rules | None | `-abc`, `abc-`, `a--b` | All three rejected by validator; exit `1` | High | Boundary | PASS |
| TC-036 | FR-002 | Trailing newline in username | None | `"octocat\n"` | Rejected by `re.fullmatch`; error on `stderr`; exit `1` | High | Security | PASS |
| TC-037 | FR-003, FR-004, NFR-010 | Verify URL, `per_page=30`, and required headers | Mock captures `urllib.request.Request` | `github-activity saurabh-9528` | URL is `https://api.github.com/users/saurabh-9528/events?per_page=30`; headers include `Accept`, `X-GitHub-Api-Version: 2026-03-10`, `User-Agent` | High | Unit | PASS |
| TC-038 | FR-006, NFR-005 | Top-level JSON is an object (`{}`), not a list | Mock returns `{"message": "unexpected"}` with 200 OK | `github-activity saurabh-9528` | `ResponseFormatError` on `stderr`; exit `4` | High | Negative | PASS |
| TC-039 | FR-008 | `PushEvent` with `size: 1` (singular wording) vs `size: true` (bool) | Mock two `PushEvent` payloads | `size: 1` and `size: true` | `size: 1` → `1 commit` (singular); `size: true` ignored → fallback without fabricated count | Medium | Unit | PASS |
| TC-040 | FR-001 | `--help` flag behavior | None | `github-activity --help` | Prints usage text to `stdout`; zero HTTP requests; exit `0` | Medium | CLI | PASS |
| TC-041 | FR-007 | `WatchEvent` formatting | Mock `{"type": "WatchEvent", "repo": {"name": "a/b"}, "payload": {"action": "started"}}` | Format event | Renders `- Starred a/b` (not "watching") | High | Unit | PASS |
| TC-042 | FR-007 | `CreateEvent` & `DeleteEvent` formatting | Mock repo/branch/tag creation and branch/tag deletion | Format events | Matches documented templates for `repository`, `branch`, `tag` | Medium | Unit | PASS |
| TC-043 | FR-007 | `PullRequestEvent` opened vs closed+merged | Mock `opened`, `closed` (`merged: false`), `closed` (`merged: true`) | Format events | Renders `Opened`, `Closed`, and `Merged` respectively | Medium | Unit | PASS |
| TC-044 | FR-007 | `IssueCommentEvent` & `PullRequestReviewEvent` | Mock comment and review payloads with issue/PR numbers | Format events | Renders `- Commented on issue #N in a/b` and `- Reviewed pull request #N in a/b` | Medium | Unit | PASS |
| TC-045 | FR-007 | `ReleaseEvent` & `PublicEvent` | Mock release with `tag_name: "v1.0.0"` and `PublicEvent` with `{}` payload | Format events | Renders `- Published release v1.0.0 in a/b` and `- Made a/b public` | Medium | Unit | PASS |
| TC-046 | NFR-001 | Zero external runtime imports check | Inspect imports across `src/github_activity/` | Static AST/import check | All imported modules are in Python stdlib or local package | High | Static / Compliance | PASS |
| TC-047 | NFR-003 | Control character stripping in API payload fields | Mock `repo.name` with `\x00`, `\r`, `\n`, `\x7f` | `github-activity saurabh-9528` | Control chars removed before terminal output | High | Security | PASS |
| TC-048 | NFR-004 | Manual Windows PowerShell smoke test | Implementation complete, network available | `python -m github_activity saurabh-9528` | Clean readable output in Windows PowerShell with exit `0` | Medium | Manual | PASS |
| TC-049 | FR-006, NFR-003, NFR-005 | Oversized API response (> 5 MiB) | Mock response stream returns 5 MiB + 1 byte | `github-activity saurabh-9528` | Rejected cleanly with size-limit error on `stderr`; exit `4` | High | Security / Boundary | PASS |
| TC-050 | FR-013, NFR-003 | Unexpected redirect to off-host or non-HTTPS URL | Mock HTTP 302 redirect to `http://evil.example/events` | `github-activity saurabh-9528` | Redirect rejected by handler; error on `stderr`; exit `3` | High | Security | PASS |
| TC-051 | FR-001, NFR-004 | Editable install & `github-activity` console script | `pyproject.toml` implemented and installed | `github-activity --help` | Console script runs on Windows and prints usage with exit `0` | Medium | Manual / Packaging | PASS |

**Total Planned Test Cases:** 51 (all genuine coverage; exceeds minimum of 35).

---

## 4. Test Coverage Summary

- **Functional requirements covered:** `FR-001` through `FR-014` (14/14).
- **Non-functional requirements covered:** `NFR-001` through `NFR-006`, `NFR-010` via test cases; `NFR-007`, `NFR-008`, `NFR-009` verified via design/code review.
- **Event types covered:** All 11 target event types + unknown event types.
- **Execution status:** **`51 / 51 PASS`** (`50` offline automated + `1` historical live `T-016` smoke check `TC-048`).
- **Additional post-implementation regression coverage (`84` total automated methods):** `BUG-001` Unicode encoding fallback (`TestCLIOutputEncoding`), `BUG-002` unsupported-option diagnostics (`TestCLIOptionDiagnostics`), distinct redirect chain limit (`test_client.py`), `PERF-001` lazy client import (`TestCLILazyImport`), and `F-005` `BrokenPipeError` handling (`TestCLIBrokenPipe`).

### 4.1 Historical Startup Performance Summary (`PERF-001`)
*Windows 11, Python 3.14.10, 3 warm-up + 20 measured fresh subprocess runs (median wall-clock timings; network-dependent requests are not claimed faster):*
- `python -B -m github_activity --help`: `455.78 ms` → **`287.38 ms`** (`-36.9%`)
- `github-activity.exe --help`: `452.16 ms` → **`290.44 ms`** (`-35.8%`)
- `python -B -m github_activity` (missing): `495.27 ms` → **`301.94 ms`** (`-39.0%`)
- `python -B -m github_activity invalid_user`: `499.53 ms` → **`299.04 ms`** (`-40.1%`)
- `github-activity.exe --unknown`: `440.13 ms` → **`317.37 ms`** (`-27.9%`)
- `github_activity.cli` cumulative import time (`-X importtime`): `298.3 ms` → **`61.96 ms`** (`-79.2%`)
- In-memory processing: `format_event(n=30)` `0.115 ms`, `format_event(n=10,000)` `22.357 ms`, JSON parse (`30` events) `0.018 ms`, mocked `30`-event CLI `0.902 ms`.

---

## 5. Exit Criteria for Testing Phase

1. All 49 automated test cases (`TC-001`–`TC-047`, `TC-049`, `TC-050`) pass with `python -m unittest discover -s tests`.
2. Manual smoke/packaging tests (`TC-048`, `TC-051`) are executed and recorded (or explicitly noted if offline).
3. Zero unhandled tracebacks and zero third-party runtime imports verified.
