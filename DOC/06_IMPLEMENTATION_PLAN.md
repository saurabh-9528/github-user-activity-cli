# GitHub User Activity CLI — Implementation Plan

> **Document Status:** Final (Version `0.1.0` — All Milestones Complete)  
> **Implementation Status:** All `16/16` original tasks (`T-001`–`T-016`) completed and verified. Ready for publication prep (`README.md`, optional `LICENSE`, Git initialization).

---

## 1. Development Milestones

| Milestone | Description | Gate / Deliverable | Status |
|-----------|-------------|--------------------|--------|
| M1 | Planning & Documentation Finalization | Approved `DOC/01`–`06` files | Complete |
| M2 | Project Skeleton & Core Error/Validation Modules | `src/github_activity/` skeleton, `errors.py`, `validation.py` | Complete |
| M3 | GitHub API Client | `client.py` with headers, 10 s timeout, rate-limit inspection, JSON check | Complete |
| M4 | Event Formatter | `formatter.py` with 11 event handlers, truthful fallbacks, sanitization | Complete |
| M5 | CLI Entry Point & Module Runner | `cli.py`, `__main__.py`, `pyproject.toml` | Complete |
| M6 | Automated Test Suite (Offline) | `tests/` covering `TC-001`–`TC-047`, `TC-049`, `TC-050` (`84` methods) | Complete |
| M7 | Verification, Manual Smoke Test & Sign-off | All `84` automated tests passing + historical live `T-016` check (`TC-048`) | Complete |

---

## 2. Detailed Task Breakdown

| Task ID | Milestone | Task Description | Dependencies | Deliverable | Verification Checkpoint |
|---------|-----------|------------------|--------------|-------------|-------------------------|
| T-001 | M1 | Finalize and review all six planning documents in `DOC/` | None | `DOC/01`–`06` updated and consistent | Owner signs off on planning docs |
| T-002 | M2 | Create package layout (`src/github_activity/__init__.py`, `tests/__init__.py`) | T-001 | Empty package structure | Directory matches `03_ARCHITECTURE.md` |
| T-003 | M2 | Implement `errors.py` with `CLIError` hierarchy and exit code constants `0`–`4` | T-002 | `src/github_activity/errors.py` | Exit codes match `02` & `04` specs |
| T-004 | M2 | Implement `validation.py` (`validate_username`, `sanitize_text`) | T-003 | `src/github_activity/validation.py` | Passes unit checks for GitHub username rules & ANSI stripping |
| T-005 | M3 | Implement `client.py` (URL builder, required headers, 10 s timeout, JSON parse & list check) | T-003 | `src/github_activity/client.py` | Captures exact URL, headers, and `timeout=10` in mocks |
| T-006 | M3 | Add HTTP status & rate-limit header handling (`403`, `404`, `429`, `500`, `503`) and network error translation | T-005 | Updated `client.py` | Maps every error class to correct exception & exit code |
| T-007 | M4 | Implement `formatter.py` helpers (`_safe_repo_name`, `_extract_push_commit_count`, fallback) | T-004 | `src/github_activity/formatter.py` | Never fabricates commit counts; sanitizes untrusted text |
| T-008 | M4 | Implement formatters for all 11 event types + unknown event fallback | T-007 | Completed `formatter.py` | Every event in `04_DATA_MODEL_AND_CLI.md` renders accurately |
| T-009 | M5 | Implement `cli.py` (`argparse`, `main(argv)`, stream separation, exit-code return) and `__main__.py` | T-004, T-006, T-008 | `cli.py`, `__main__.py` | `python -m github_activity --help` works cleanly |
| T-010 | M5 | Add minimal `pyproject.toml` for `github-activity` console script entry point | T-009 | `pyproject.toml` | `github-activity --help` works after install (`TC-051`) |
| T-011 | M6 | Write `tests/test_validation.py` (username rules, boundaries, sanitization) | T-004 | `tests/test_validation.py` | Covers `TC-002`, `TC-020`, `TC-022`–`026`, `TC-034`–`036`, `TC-047` |
| T-012 | M6 | Write `tests/test_client.py` (headers, timeout, HTTP/rate-limit/DNS/JSON/size/redirect errors) | T-006 | `tests/test_client.py` | Covers `TC-005`, `TC-007`–`014`, `TC-019`, `TC-037`, `TC-038`, `TC-049`, `TC-050` |
| T-013 | M6 | Write `tests/test_formatter.py` (11 events, unknown, missing fields, commit-count honesty, perf) | T-008 | `tests/test_formatter.py` | Covers `TC-015`–`018`, `TC-027`–`030`, `TC-033`, `TC-039`, `TC-041`–`045` |
| T-014 | M6 | Write `tests/test_cli.py` (end-to-end mocked CLI, exit codes, stdlib compliance) | T-009 | `tests/test_cli.py` | Covers `TC-001`, `TC-003`, `TC-004`, `TC-006`, `TC-021`, `TC-031`, `TC-032`, `TC-040`, `TC-046` |
| T-015 | M7 | Run full offline test suite and fix any defects | T-011–T-014 | Passing test output | `python -m unittest discover -s tests` exits `0` |
| T-016 | M7 | Execute manual Windows PowerShell smoke check (if internet allowed) and finalize report | T-015 | Verification notes | `TC-048` executed and recorded |

---

## 3. Recommended Implementation Order

1. **Foundation:** `T-002` → `T-003` → `T-004` (errors & validation)
2. **Core Logic (parallelizable after M2):** `T-005` → `T-006` (API client) and `T-007` → `T-008` (formatter)
3. **Wiring:** `T-009` (+ optional `T-010`)
4. **Testing:** `T-011`–`T-014` → `T-015`
5. **Final Check:** `T-016`

---

## 4. Verification Checkpoints

1. **Checkpoint A (Planning Complete):** All six `DOC/` files exist, agree on exit codes, username rules, API headers, event payloads, and test cases. Owner approves start of implementation.
2. **Checkpoint B (Core Modules Ready):** `errors.py`, `validation.py`, `client.py`, and `formatter.py` are implemented with zero third-party imports.
3. **Checkpoint C (CLI Runnable):** `python -m github_activity --help` and mocked `cli.main()` calls behave per spec.
4. **Checkpoint D (Automated Tests Green):** All 49 offline automated tests (`TC-001`–`TC-047`, `TC-049`, `TC-050`) pass with zero warnings/tracebacks.
5. **Checkpoint E (Release Ready):** Windows smoke test (`TC-048`) and console script check (`TC-051`) reviewed and owner signs off on V1.

---

## 5. Definition of Done (V1)

- All approved tasks `T-001`–`T-016` completed.
- Code matches `DOC/02_REQUIREMENTS.md`, `DOC/03_ARCHITECTURE.md`, and `DOC/04_DATA_MODEL_AND_CLI.md`.
- Zero external runtime dependencies imported anywhere in `src/github_activity/`.
- All 49 automated tests pass offline; manual smoke/packaging test statuses (`TC-048`, `TC-051`) documented honestly.
- No fabricated commit counts or unhandled tracebacks under any tested error condition.

---

## 6. Risk Management

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| GitHub `PushEvent` payload lacks commit counts | High | Medium | Implemented truthful fallback rule; never fabricate numbers. |
| Rate-limit exhaustion during manual testing | Low | Medium | Keep automated suite 100% mocked; run at most 1–2 manual checks. |
| Packaging ambiguity (`python -m` vs `github-activity` command) | Medium | Low | Always implement `__main__.py`; confirm `pyproject.toml` console script with owner at Checkpoint A. |
| Scope creep (colors, caching, auth, pagination) | Medium | Medium | Strictly defer post-V1 ideas to Future Enhancements in `01_PROJECT_BRIEF.md`. |

---

## 7. Post-Implementation Quality & Optimization Summary

- **Independent read-only audit:** Verified zero `CRITICAL`/`HIGH` defects, clean DAG architecture, `1,189` production lines / `1,989` test lines (`1.67x` ratio), and zero third-party runtime dependencies.
- **Defect remediation (`T-015`):** Fixed `BUG-001` (legacy `ascii`/`cp1252` `UnicodeEncodeError` via `_write_line` `backslashreplace`), `BUG-002` (locale-independent unsupported-option diagnostic), and added distinct redirect-chain limit tests.
- **Targeted optimization & cleanup (`PERF-001`, `F-003`–`F-005`):** Lazy-imported `client.fetch_events` in `cli.main()` (`-27.9%` to `-40.1%` median CLI startup), tightened `pyproject.toml` discovery to `include = ["github_activity"]` / `namespaces = false` *(fresh wheel rebuild pending after this config tightening)*, removed redundant `assertIs` check in `test_validation.py`, and handled `BrokenPipeError` cleanly on `stdout`.
- **Historical live verification (`T-016`):** 5 unauthenticated public GET requests on 25 December 2026 IST (Windows 11, Python 3.14.10) — `18` events (`PushEvent: 13`, `CreateEvent: 4`, `PublicEvent: 1`), empty-activity `200`, nonexistent user `404`, and byte-for-byte console/module parity.
- **Remaining before GitHub publication:** Create `README.md` (and optional `LICENSE`), remove stray external `02GitHub%20User%20Activity` folder, initialize Git, commit, and publish.
