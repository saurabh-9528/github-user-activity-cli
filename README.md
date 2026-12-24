# GitHub User Activity CLI

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Version 0.1.0](https://img.shields.io/badge/version-0.1.0-blue)
![Automated Tests 84 Passing](https://img.shields.io/badge/tests-84%20passing-brightgreen)
![Runtime Dependencies 0](https://img.shields.io/badge/runtime%20dependencies-0-success)
![GitHub REST API](https://img.shields.io/badge/API-GitHub%20REST%202026--03--10-181717?logo=github)

A lightweight Python command-line application that fetches and displays recent public GitHub user activity using the official GitHub REST API, built entirely with Python's standard library at runtime.

---

## Application Preview

![GitHub Activity CLI rendered terminal preview](assets/screenshots/01-activity-output.svg)

*Rendered SVG terminal preview generated from authentic live GitHub REST API output (`T-016`, 25 December 2026 IST, Windows 11, Python 3.14.10; 10 of 18 events shown). Not a native OS window screenshot.*

---

## Key Features

- Fetches recent public GitHub user activity (first page, up to 30 events).
- Integrates with the official GitHub REST API (`X-GitHub-Api-Version: 2026-03-10`).
- Formats 11 documented GitHub event types with truthful, human-readable output and safe fallback for unknown events.
- Never fabricates missing commit counts or unavailable payload fields.
- Validates GitHub usernames strictly before making any network request.
- Handles HTTP status errors, primary and secondary rate limits, timeouts, DNS/TLS errors, and malformed responses cleanly.
- Enforces a 10-second socket timeout, 5 MiB success response cap, 64 KiB diagnostic body cap, default TLS verification, and restricted same-host HTTPS redirects.
- Sanitizes untrusted API text against ANSI escape sequences and C0/C1 control characters.
- Falls back safely with `backslashreplace` on restricted legacy terminal encodings (`ascii` / `cp1252`) and handles closed downstream pipes (`BrokenPipeError`).
- Provides both an installable `github-activity` console script and `python -m github_activity`.
- Requires zero third-party runtime dependencies and lazy-imports the API client for faster non-network CLI startup.

---

## Technology Stack

| Layer | Technology | Role |
|-------|------------|------|
| Runtime | Python `>= 3.11` | Execution environment (verified on Python `3.14.10`, Windows 11) |
| CLI Parsing | `argparse`, `sys` (stdlib) | Argument parsing, help output, stream & exit-code handling |
| HTTP Client | `urllib.request`, `urllib.error`, `urllib.parse`, `http.client`, `ssl`, `socket`, `email.utils` (stdlib) | HTTPS requests, TLS verification, redirect restriction, rate-limit header parsing |
| Data Parsing | `json`, `datetime` (stdlib) | Response decoding and UTC reset timestamp formatting |
| Validation | `re` (stdlib) | GitHub username validation and terminal text sanitization |
| Testing & Profiling (Dev) | `unittest`, `unittest.mock`, `cProfile`, `pstats`, `tracemalloc` (stdlib) | Offline testing, mocking, performance, and memory profiling |
| Build Tooling | `setuptools>=61.0` | Build-time PEP 517 / PEP 621 packaging only (not a runtime dependency) |
| External API | GitHub REST API (`2026-03-10`) | Public unauthenticated user events endpoint |

*Zero third-party runtime dependencies does not mean zero build-time tooling: `setuptools` is used only when building/installing the package.*

---

## Prerequisites & Installation

Requires **Python 3.11+** and internet access for live GitHub lookups.

```text
git clone https://github.com/saurabh-9528/github-user-activity-cli.git
cd github-user-activity-cli
```

### Windows PowerShell
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install .          # Standard install (or: python -m pip install -e .)
github-activity --help
```

### Linux / macOS *(standard equivalent; live verification performed on Windows 11)*
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .          # Standard install (or: python -m pip install -e .)
github-activity --help
```

---

## Quick Start & CLI Command Reference

| Command | Description | Exit Code |
|---------|-------------|-----------|
| `github-activity <username>` | Fetch and display recent public activity for `<username>` | `0` (or `1`–`4` on error) |
| `python -m github_activity <username>` | Equivalent module invocation | `0` (or `1`–`4` on error) |
| `github-activity --help` / `-h` | Print plain-text usage help and exit | `0` |
| `github-activity -- <username>` | End-of-options separator before username | `0` (or `1`–`4` on error) |

*Authentic live examples captured in `T-016`:*
- **Empty activity (`exit 0`):** `github-activity kamranahmedse` → `No recent public activity found for kamranahmedse.`
- **User not found (`exit 2`):** `github-activity gh-activity-nonexistent-9f7e2a4b8c1d` → `Error: GitHub user not found. Check the username.`

---

## Terminal Previews

*All images below are standalone SVG terminal previews rendered from authentic CLI/test/metadata output (not native OS window screenshots).*

<details>
<summary><strong>Help Command (<code>github-activity --help</code>)</strong></summary>

![Help command rendered terminal preview](assets/screenshots/02-help-command.svg)

</details>

<details>
<summary><strong>Error Handling (<code>invalid_username</code> &amp; <code>--unknown</code>)</strong></summary>

![Error handling rendered terminal preview](assets/screenshots/03-error-handling.svg)

</details>

<details>
<summary><strong>Automated Test Suite (<code>84</code> methods passing)</strong></summary>

![Automated tests rendered terminal preview](assets/screenshots/04-automated-tests.svg)

</details>

<details>
<summary><strong>Installed Package Information (<code>importlib.metadata</code>)</strong></summary>

![Package information rendered terminal preview](assets/screenshots/05-package-information.svg)

</details>

---

## Supported GitHub Events

| Event Type | Description | Example Formatted Output |
|------------|-------------|--------------------------|
| `PushEvent` | Commits pushed to a repository | `- Pushed 5 commits to owner/repo` / `- Pushed 1 commit to owner/repo` / `- Pushed to owner/repo` |
| `IssuesEvent` | Issue opened, closed, or reopened | `- Opened issue #12 in owner/repo` |
| `WatchEvent` | Repository starred (`action: "started"`) | `- Starred owner/repo` |
| `ForkEvent` | Repository forked | `- Forked owner/repo` |
| `CreateEvent` | Repository, branch, or tag created | `- Created a branch in owner/repo` |
| `DeleteEvent` | Branch or tag deleted | `- Deleted a tag in owner/repo` |
| `PullRequestEvent` | PR opened, closed, reopened, or explicitly merged (`merged: true`) | `- Merged pull request #7 in owner/repo` |
| `IssueCommentEvent` | Comment created on an issue or PR (no body leaked) | `- Commented on issue #12 in owner/repo` |
| `PullRequestReviewEvent` | PR review created (trusted states only) | `- Reviewed pull request #7 in owner/repo (approved)` |
| `ReleaseEvent` | Release published (sanitized tag only, no body leaked) | `- Published release v1.0.0 in owner/repo` |
| `PublicEvent` | Repository made public | `- Made owner/repo public` |
| *Other / unknown* | Safe fallback preserving event type and repo | `- CustomEvent in owner/repo` |

**Commit Count Policy (`PushEvent`):** Displays a count only when a strictly positive non-boolean integer `payload.size` is present. Never infers counts from `distinct_size` alone, `commits` array length, `push_id`, or Git SHAs. Missing counts (observed in all 13 live `PushEvent` records in `T-016`) render truthfully as `- Pushed to owner/repo`.

---

## Project Structure

```text
02GitHub User Activity/
├── src/github_activity/
│   ├── __init__.py          # Package metadata
│   ├── __main__.py          # python -m github_activity entry point
│   ├── cli.py               # Argument parsing, lazy client import, safe I/O
│   ├── client.py            # GitHub REST API client, errors, rate limits, redirects
│   ├── errors.py            # CLIError hierarchy & exit-code constants (0–4)
│   ├── formatter.py         # 11 event formatters + safe fallback
│   └── validation.py        # GitHub username validation & ANSI/control sanitization
├── tests/
│   ├── __init__.py
│   ├── test_cli.py          # CLI orchestration, E2E, encoding fallback, lazy import, BrokenPipe
│   ├── test_client.py       # Request, HTTP, rate-limit, network, JSON, size, redirect tests
│   ├── test_formatter.py    # All 11 events, commit count policy, sanitization, properties
│   └── test_validation.py   # Username rules, boundaries, sanitization invariants
├── assets/screenshots/      # Standalone SVG terminal previews
├── DOC/                     # Authoritative technical docs (01–06)
├── pyproject.toml           # PEP 517 / PEP 621 packaging config
├── .gitignore
└── README.md
```

---

## Architecture

```mermaid
flowchart TD
    A["CLI Entry Point (cli.py / __main__.py)"] --> B["argparse Parsing"]
    B -->|"--help / -h"| H["stdout help + Exit 0"]
    B -->|"Missing / unsupported / extra args"| E1["stderr UsageError + Exit 1"]
    B -->|"username"| C["validate_username (validation.py)"]
    C -->|"Invalid"| E1
    C -->|"Valid"| D["Lazy Import: client.fetch_events"]
    D -->|"HTTPS GET /users/{user}/events?per_page=30&page=1"| G["GitHub REST API"]
    G -->|"HTTP / rate-limit error"| E2["APIError -> stderr + Exit 2"]
    G -->|"Timeout / DNS / TLS / redirect"| E3["NetworkError -> stderr + Exit 3"]
    G -->|"Invalid JSON / >5 MiB / non-list"| E4["ResponseFormatError -> stderr + Exit 4"]
    G -->|"200 OK JSON array"| E0{"Empty list?"}
    E0 -->|"Yes"| O0["stdout empty notice + Exit 0"]
    E0 -->|"No"| F["format_event (formatter.py) + sanitize_text"]
    F --> O1["stdout bullet lines + Exit 0"]
```

Help requests, missing arguments, unsupported options, and invalid usernames exit before `github_activity.client` is imported.

---

## GitHub API Integration & Exit Codes

- **Endpoint:** `GET https://api.github.com/users/{username}/events?per_page=30&page=1`
- **Headers:** `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2026-03-10`, `User-Agent: github-activity-cli/1.0`
- **Safeguards:** Public unauthenticated access (60 req/hr/IP), default verified TLS, 10 s timeout, 5 MiB max success body, 64 KiB max `403` diagnostic body, same-host HTTPS redirect restriction, no auto-retries.
- **Docs:** [Events API](https://docs.github.com/en/rest/activity/events) · [Event Types](https://docs.github.com/en/rest/using-the-rest-api/github-event-types) · [Rate Limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) · [API Versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions)

| Exit Code | Exception | Triggers | Stream |
|-----------|-----------|----------|--------|
| `0` | — | Activity printed, empty notice, `--help`, or closed pipe (`BrokenPipeError`) | `stdout` |
| `1` | `UsageError` | Missing username, unsupported option, extra args, invalid username | `stderr` |
| `2` | `APIError` | HTTP `400`/`401`/`403`/`404`/`410`/`422`/`429`/`5xx`, rate limits, unexpected status | `stderr` |
| `3` | `NetworkError` | Timeout, DNS/TLS error, refused/reset/interrupted connection, unsafe redirect | `stderr` |
| `4` | `ResponseFormatError` | Empty/non-UTF-8/malformed JSON, `NaN`/`Infinity`, non-list JSON, `> 5 MiB` body | `stderr` |

---

## Automated Testing & Performance

```text
python -B -m unittest discover -s tests -p "test_*.py" -v
```

| Test Module | Methods | Focus |
|-------------|---------|-------|
| `tests/test_validation.py` | `16` | Username rules, boundaries, sanitization, Unicode, error handling |
| `tests/test_client.py` | `23` | Request, HTTP, rate-limit, network, JSON, size, redirect, cleanup |
| `tests/test_formatter.py` | `19` | All 11 events, commit count policy, fallbacks, sanitization |
| `tests/test_cli.py` | `26` | Parsing, E2E, encoding fallback, lazy import, `BrokenPipeError`, stdlib check |
| **Total** | **`84`** | **All passing offline** |

- **Automated test methods:** `84` (all passing offline).
- **Formal acceptance test cases ([DOC/05_TEST_PLAN.md](DOC/05_TEST_PLAN.md)):** `51 / 51 PASS` (`50` offline automated + `1` historical live `T-016` check `TC-048`). *Distinct metrics — not summed.*

### Startup Optimization (`PERF-001`)
Moving `from .client import fetch_events` inside `main()` after username validation avoids importing networking modules on non-network paths.

*Windows 11, Python 3.14.10, 3 warm-up + 20 measured fresh subprocess runs (median wall-clock timings; network-dependent API calls are not claimed 40% faster).*

| Scenario | Before | After | Reduction |
|----------|--------|-------|-----------|
| `python -B -m github_activity --help` | `455.78 ms` | `287.38 ms` | `-36.9%` |
| `github-activity.exe --help` | `452.16 ms` | `290.44 ms` | `-35.8%` |
| `python -B -m github_activity` (missing arg) | `495.27 ms` | `301.94 ms` | `-39.0%` |
| `python -B -m github_activity invalid_user` | `499.53 ms` | `299.04 ms` | `-40.1%` |
| `github-activity.exe --unknown` | `440.13 ms` | `317.37 ms` | `-27.9%` |
| `github_activity.cli` cumulative import (`-X importtime`) | `298.3 ms` | `61.96 ms` | `-79.2%` |

In-memory processing: `format_event` (30 events) `0.115 ms`, JSON parse (30 events) `0.018 ms`, mocked 30-event CLI `0.902 ms`, `format_event` (10,000 stress events) `22.357 ms`.

---

## Technical Documentation

- [DOC/01_PROJECT_BRIEF.md](DOC/01_PROJECT_BRIEF.md) — Project overview, V1 scope, and confirmed decisions.
- [DOC/02_REQUIREMENTS.md](DOC/02_REQUIREMENTS.md) — Functional/non-functional requirements and traceability matrix.
- [DOC/03_ARCHITECTURE.md](DOC/03_ARCHITECTURE.md) — System architecture, Mermaid diagrams, and module responsibilities.
- [DOC/04_DATA_MODEL_AND_CLI.md](DOC/04_DATA_MODEL_AND_CLI.md) — CLI contract, API headers, event model, and exit codes.
- [DOC/05_TEST_PLAN.md](DOC/05_TEST_PLAN.md) — All 51 formal test cases and performance summary.
- [DOC/06_IMPLEMENTATION_PLAN.md](DOC/06_IMPLEMENTATION_PLAN.md) — Milestones `M1`–`M7`, tasks `T-001`–`T-016`, and post-implementation summary.

---

## Limitations & Future Improvements

- **Limitations:** Public activity only; unauthenticated 60 req/hr/IP limit; first page only (`per_page=30`); commit counts depend on payload; no persistent caching, retries, or filtering; fresh wheel rebuild after tightening `pyproject.toml` (`include = ["github_activity"]`, `namespaces = false`) remains pending.
- **Future ideas:** Event-type filtering (`--type`), `--limit` / `--json` output, `ETag` conditional caching, optional token auth, GitHub Actions CI.

---

## Project Inspiration & Author

Inspired by the [roadmap.sh GitHub User Activity](https://roadmap.sh/projects/github-user-activity) project brief and implemented independently with no official affiliation with GitHub or roadmap.sh.

**Saurabh Tiwari** · [GitHub](https://github.com/saurabh-9528) · [LinkedIn](https://www.linkedin.com/in/saurabh-bca/)
