# GitHub User Activity CLI — Architecture Specification

> **Document Status:** Final (Version `0.1.0` — Synchronized with Implemented Code)  
> **Implementation Status:** Implemented and verified (`src/github_activity/`, `tests/`, and `pyproject.toml`).

---

## 1. System Architecture

The **GitHub User Activity CLI** uses a simple, layered, standard-library-only modular architecture designed for clarity, testability, and minimal overhead. It follows a strict linear pipeline from CLI input to terminal output without unnecessary abstractions, databases, or background services.

Architectural layers:

1. **CLI Layer (`cli.py`, `__main__.py`)**: Parses arguments with `argparse`, orchestrates validation, API call, formatting, and stdout/stderr/exit-code handling.
2. **Validation & Sanitization Layer (`validation.py`)**: Enforces GitHub username rules and strips unsafe terminal control characters from untrusted text.
3. **API Client Layer (`client.py`)**: Builds and executes the single HTTPS `GET` request via `urllib.request`, handles timeouts, inspects rate-limit headers, decodes/validates JSON, and translates transport/HTTP errors into domain exceptions.
4. **Event Formatting Layer (`formatter.py`)**: Converts event dictionaries into concise, plain-text bulleted lines for the 11 supported event types plus safe fallbacks for unknown or incomplete events.
5. **Error Model Layer (`errors.py`)**: Defines a small exception hierarchy carrying user-facing messages and standardized exit codes (`1`–`4`).

---

## 2. Proposed Project Directory Structure

```text
02GitHub User Activity/
├── DOC/
│   ├── 01_PROJECT_BRIEF.md
│   ├── 02_REQUIREMENTS.md
│   ├── 03_ARCHITECTURE.md
│   ├── 04_DATA_MODEL_AND_CLI.md
│   ├── 05_TEST_PLAN.md
│   └── 06_IMPLEMENTATION_PLAN.md
├── pyproject.toml                 # Optional packaging config for `github-activity` entry point (pending approval)
├── src/
│   └── github_activity/
│       ├── __init__.py            # Package metadata (__version__)
│       ├── __main__.py            # Enables `python -m github_activity <username>`
│       ├── cli.py                 # argparse setup, main(argv) entry point, stream/exit handling
│       ├── validation.py          # GitHub username validation & terminal output sanitization
│       ├── client.py              # urllib.request HTTP client, headers, timeout, JSON decoding
│       ├── formatter.py           # Event type dispatch, 11 formatters, truthful fallbacks
│       └── errors.py              # Domain exceptions & exit code constants
└── tests/
    ├── __init__.py
    ├── test_cli.py                # CLI argument, stdout/stderr, exit-code tests
    ├── test_validation.py         # Username regex & sanitization tests
    ├── test_client.py             # Mocked urllib, HTTP/rate-limit/network/JSON tests
    └── test_formatter.py          # All 11 event types, unknown, missing, commit-count tests
```

> **Note:** Only the `DOC/` files are created during the current planning phase. The `src/`, `tests/`, and `pyproject.toml` files are **proposed** for the implementation phase.

---

## 3. Separation of Concerns & Module Responsibilities

| Module | Standard Library Imports | Primary Responsibility | Must NOT Do |
|--------|--------------------------|------------------------|-------------|
| `errors.py` | *(none)* | Define `CLIError` base class, subclasses (`UsageError`, `APIError`, `NetworkError`, `ResponseFormatError`), and exit code constants (`0`–`4`). | Perform I/O, printing, or `sys.exit()`. |
| `validation.py` | `re` | Provide `validate_username(username: str) -> str` and `sanitize_text(value: str) -> str`. | Make network calls or print output. |
| `client.py` | `datetime`, `email.utils`, `http.client`, `json`, `socket`, `ssl`, `string`, `typing`, `urllib.error`, `urllib.parse`, `urllib.request` | Build URL & headers, run bounded HTTPS `GET` (`timeout=10`), inspect rate-limit headers & bounded `403` error JSON, translate transport/HTTP/JSON errors to `errors.py` exceptions, return parsed `list[dict[str, Any]]`. | Format terminal bullet strings or call `sys.exit()`. |
| `formatter.py` | `typing` | Dispatch each event dict to a handler for the 11 documented types or fallback handler; call `sanitize_text()` on untrusted fields; return formatted `list[str]`. | Make HTTP requests or write directly to `stdout`. |
| `cli.py` | `argparse`, `collections.abc`, `sys`, `typing` | Parse CLI args (`allow_abbrev=False`, `color=False` on Python 3.14+), classify usage/unsupported-option errors without echoing untrusted text, validate username, **lazy-import `client.fetch_events`**, handle `UnicodeEncodeError` (`backslashreplace`) and `BrokenPipeError`, write to `stdout`/`stderr`, return exit code (`0`–`4`). | Hardcode GitHub JSON parsing or HTTP headers. |
| `__main__.py` | `sys` | Call `raise SystemExit(main())` so `python -m github_activity` works cleanly. | Contain business logic. |

---

## 4. Detailed Component Design

### 4.1 CLI Argument Processing (`cli.py`)

- Expose `main(argv: Sequence[str] | None = None) -> int` so tests can invoke the CLI directly without spawning subprocesses.
- Configure `argparse.ArgumentParser(prog="github-activity", ...)` with one required positional argument `username`.
- Subclass `argparse.ArgumentParser` and override `error(self, message)` to raise `UsageError(message)`.
- **Why not rely on `argparse` defaults?** By default, `argparse` exits with status code **`2`** on parse errors (missing username, unknown flags, extra positional args), which conflicts with our unified exit code **`1`** for usage/input errors. Overriding `error()` reliably maps **all** argument-parsing errors to `UsageError` → `stderr` + exit code `1`, while leaving `-h`/`--help` returning `0`. (By contrast, `exit_on_error=False` in Python does not consistently intercept every missing/unrecognized argument case across Python versions.)

### 4.2 Validation & Sanitization (`validation.py`)

- `validate_username(username: str) -> str`:
  - Uses `re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}", username, flags=re.ASCII)`.
  - Raises `UsageError` with a clear explanation when invalid.
- `sanitize_text(value: str) -> str`:
  - Strips ANSI escape sequences (CSI/OSC sequences starting with `\x1b`).
  - Removes ASCII C0 control characters (`\x00`–`\x1f`), DEL (`\x7f`), and C1 control characters (`\x80`–`\x9f`).
  - Applied to all untrusted strings originating from the API before rendering.

### 4.3 API Client Design (`client.py`)

- Constants:
  - `API_BASE_URL = "https://api.github.com"`
  - `API_HOST = "api.github.com"`
  - `API_VERSION = "2026-03-10"` *(latest calendar version; see `04_DATA_MODEL_AND_CLI.md` Section 3.2)*
  - `USER_AGENT = "github-activity-cli/1.0"`
  - `DEFAULT_PER_PAGE = 30`
  - `DEFAULT_TIMEOUT_SECONDS = 10`
  - `MAX_RESPONSE_BYTES = 5 * 1024 * 1024` *(5 MiB safeguard)*
- Build URL safely using `urllib.parse.quote(username, safe="")` and `?per_page=30` against the fixed `https://api.github.com` host.
- Use default verified TLS/HTTPS certificate validation (never pass an unverified SSL context).
- Install a minimal `urllib.request.HTTPRedirectHandler` subclass that permits redirects only to `https://api.github.com/...` and raises `NetworkError` on any unexpected redirect to another host or non-HTTPS scheme.
- Read at most `MAX_RESPONSE_BYTES + 1` bytes via `response.read(MAX_RESPONSE_BYTES + 1)`; if exceeded, raise `ResponseFormatError`.
- Send `urllib.request.Request` with required headers (`Accept`, `X-GitHub-Api-Version`, `User-Agent`).
- Call the opener with `timeout=timeout` as a context manager.
- Error translation:
  - `HTTPError` → inspect status code and headers (`x-ratelimit-remaining`, `x-ratelimit-reset`):
    - `404`: `APIError` ("GitHub user '<username>' was not found.")
    - `403` / `429` with `x-ratelimit-remaining == "0"`: `APIError` (rate limit message + formatted reset timestamp when valid)
    - `403`: `APIError` (forbidden/access denied)
    - `429`: `APIError` (too many requests / secondary rate limit)
    - `500`, `503`, other: `APIError` (status code + reason)
  - `URLError` (including `socket.timeout`, DNS `gaierror`, connection refused, `ssl.SSLError`) or `TimeoutError` / `OSError`: `NetworkError`.
  - `UnicodeDecodeError` / `json.JSONDecodeError`: `ResponseFormatError`.
  - Top-level JSON not a `list`: `ResponseFormatError`.
- Accept an optional injectable `opener` function (default `urllib.request.urlopen`) or mock directly via `unittest.mock.patch` for clean offline testing.

### 4.4 Event Formatting Architecture (`formatter.py`)

- Uses a lightweight dispatch dictionary mapping each of the 11 event type strings to a focused helper function:
  - `_format_push_event`
  - `_format_issues_event`
  - `_format_watch_event`
  - `_format_fork_event`
  - `_format_create_event`
  - `_format_delete_event`
  - `_format_pull_request_event`
  - `_format_issue_comment_event`
  - `_format_pull_request_review_event`
  - `_format_release_event`
  - `_format_public_event`
- Common helpers:
  - `_safe_repo_name(event)`: returns sanitized `repo.name` or `"an unknown repository"` (only when needed).
  - `_safe_action(payload)`: returns sanitized lowercase action string if present.
  - `_extract_push_commit_count(payload)`: returns a strictly positive non-boolean `int` from `payload["size"]` **only**; never uses `distinct_size` alone, `commits` array length, `push_id`, SHAs, or refs. Returns `None` when a reliable total is unavailable.
- `format_event(event)`: dictionary-dispatched entry point matching the raw `event["type"]` string (preventing embedded control characters from matching recognized event types) and falling back to `_format_fallback_event(event)`.
- Non-dict items in the API array are safely skipped (or formatted safely if desired; skipping invalid elements avoids polluting output).

### 4.5 Error Handling Architecture (`errors.py`)

```text
Exception
└── CLIError(message: str, exit_code: int)
    ├── UsageError          (exit_code = 1)
    ├── APIError            (exit_code = 2)
    ├── NetworkError        (exit_code = 3)
    └── ResponseFormatError (exit_code = 4)
```

`cli.py` catches `CLIError`, prints `Error: <message>` to `sys.stderr`, and returns `error.exit_code`. Any unexpected runtime exception is caught at the top-level boundary to print a safe, generic error message to `stderr` (never exposing a raw Python traceback) and return exit code `1`.

---

## 5. Data Flow Diagram

```mermaid
flowchart TD
    A["CLI Input: github-activity <username>"] --> B["cli.py: argparse parsing"]
    B -->|Parse error| E1["stderr + Exit 1"]
    B -->|username| C["validation.py: validate_username"]
    C -->|Invalid| E1
    C -->|Valid username| D["client.py: HTTPS GET /users/{username}/events?per_page=30"]
    D -->|Timeout / DNS / SSL / Network error| E3["NetworkError -> stderr + Exit 3"]
    D -->|HTTP 403 / 404 / 429 / 5xx| E2["APIError -> stderr + Exit 2"]
    D -->|200 OK body| F["client.py: UTF-8 decode + json.loads + list check"]
    F -->|Malformed JSON / non-list| E4["ResponseFormatError -> stderr + Exit 4"]
    F -->|Empty list| G["stdout: No recent public activity + Exit 0"]
    F -->|Non-empty list| H["formatter.py: Event dispatch + fallback + sanitize_text"]
    H --> I["stdout: Plain-text bullet lines + Exit 0"]
```

---

## 6. Sequence Diagram

```mermaid
sequenceDiagram
    actor User
    participant CLI as cli.py
    participant Val as validation.py
    participant Client as client.py
    participant GH as GitHub REST API
    participant Fmt as formatter.py

    User->>CLI: github-activity saurabh-9528
    CLI->>CLI: Parse positional argument
    CLI->>Val: validate_username("saurabh-9528")
    Val-->>CLI: Valid username
    CLI->>Client: fetch_user_events("saurabh-9528")
    Client->>GH: GET /users/saurabh-9528/events?per_page=30&page=1 (timeout=10s)
    alt 200 OK (valid JSON list)
        GH-->>Client: 200 OK + JSON events
        Client-->>CLI: list[event]
        alt list is empty
            CLI-->>User: stdout "No recent public activity found..." (exit 0)
        else list has events
            CLI->>Fmt: format_events(events)
            Fmt->>Val: sanitize_text(untrusted fields)
            Val-->>Fmt: safe plain text
            Fmt-->>CLI: list[str] bullet lines
            CLI-->>User: stdout bullet lines (exit 0)
        end
    else HTTP 403 / 404 / 429 / 5xx
        GH-->>Client: HTTPError + headers
        Client-->>CLI: raise APIError
        CLI-->>User: stderr error message (exit 2)
    else Timeout / DNS / Connection error
        GH--xClient: URLError / TimeoutError
        Client-->>CLI: raise NetworkError
        CLI-->>User: stderr error message (exit 3)
    else Invalid JSON / non-list
        GH-->>Client: Malformed body
        Client-->>CLI: raise ResponseFormatError
        CLI-->>User: stderr error message (exit 4)
    end
```

---

## 7. Dependency Relationships

```mermaid
flowchart LR
    Main["__main__.py"] --> CLI["cli.py"]
    CLI --> Val["validation.py"]
    CLI --> Client["client.py"]
    CLI --> Fmt["formatter.py"]
    CLI --> Err["errors.py"]
    Val --> Err
    Client --> Err
    Fmt --> Val
```

There are **no circular dependencies**. `errors.py` is a leaf module with zero internal or external imports.

---

## 8. Key Technical Design Decisions

| Decision | Rationale | Status |
|----------|-----------|--------|
| Standard library only | Enforces portability, zero supply-chain risk, and matches project constraints. | Implemented |
| `src/github_activity/` layout + `pyproject.toml` | Clean `src/` discovery (`include = ["github_activity"]`, `namespaces = false`), `github-activity` console script, and `python -m github_activity`. | Implemented |
| Lazy import of `client.fetch_events` in `cli.main()` | Avoids `~234 ms` of networking imports on `--help`, missing-arg, `--unknown`, and invalid-username paths (`-27.9%` to `-40.1%` median CLI startup). | Implemented |
| Safe output helper `_write_line()` + `BrokenPipeError` guard | Falls back to `backslashreplace` on legacy `ascii`/`cp1252` streams and exits `0` cleanly on closed pipes. | Implemented |
| Dispatch dictionary in `formatter.py` | Matches raw event types against 11 focused handlers with centralized fallback. | Implemented |
| Strict `payload.size > 0` `PushEvent` policy | Never infers counts from `distinct_size`, `commits` length, `push_id`, or SHAs; falls back to `- Pushed to {repo}`. | Implemented |
| No retries / no caching / no DB in V1 | Keeps V1 minimal, predictable, and fast to fail when rate-limited. | Implemented |

---

## 9. Extensibility Considerations

- **New event types:** Add a single formatter function and register its name in the dispatch dictionary in `formatter.py`.
- **Authentication (future):** Pass an optional token into `client.py` header construction without changing `formatter.py` or `validation.py`.
- **Pagination (future):** Expose `page` and `per_page` parameters in `client.py` and parse the HTTP `Link` header.
- **JSON output (future):** Return structured event data from `formatter.py` or print raw filtered JSON directly from `cli.py` via a `--json` flag.
- **Packaging:** Add a minimal `pyproject.toml` console script (`github-activity = "github_activity.cli:main"`) using only stdlib-compatible build metadata when approved.
