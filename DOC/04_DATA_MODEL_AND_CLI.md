# GitHub User Activity CLI — Data Model and CLI Specification

> **Document Status:** Final (Version `0.1.0` — Synchronized with Implemented Code)  
> **Implementation Status:** Implemented and verified against official GitHub REST API and Python documentation (`T-016` live check).

---

## 1. CLI Command Specification

### 1.1 Syntax

```text
github-activity <username>
github-activity -h | --help
```

Fallback module invocation (before/without console script installation):

```text
python -m github_activity <username>
```

### 1.2 Arguments

| Argument | Required | Position | Description |
|----------|----------|----------|-------------|
| `username` | Yes | 1st positional | GitHub account username (login) to query public events for. |
| `-h`, `--help` | No | Optional flag | Show usage text and exit with code `0`. |

Extra positional arguments or unknown flags are rejected with exit code `1`.

### 1.3 Usage Examples

```text
github-activity saurabh-9528
github-activity --help
github-activity                   # Error: missing username (exit 1)
github-activity user_name         # Error: invalid username; underscores disallowed (exit 1)
github-activity saurabh-9528 foo  # Error: unrecognized arguments (exit 1)
```

---

## 2. Input Validation Rules

Per GitHub's official username format rules:

| Rule | Specification | Valid Example | Invalid Example |
|------|---------------|---------------|-----------------|
| Length | 1 to 39 characters | `a`, `saurabh-9528` | `""`, 40-char string |
| Allowed characters | ASCII letters (`A-Z`, `a-z`), digits (`0-9`), single hyphen (`-`) | `octo-cat1` | `user_name`, `user.name`, `user@name` |
| Leading / trailing hyphen | Must NOT begin or end with `-` | `a-b` | `-abc`, `abc-` |
| Consecutive hyphens | Must NOT contain `--` | `a-b-c` | `a--b` |
| Control / whitespace chars | Must NOT contain spaces, tabs, newlines, NUL, ANSI escapes | `octocat` | `"octo cat"`, `"octo\n"`, `"user\x00"` |
| Case sensitivity | GitHub usernames are matched case-insensitively by GitHub API; preserve user input casing in display/URL or send validated string as-is | `Octocat` | — |

Reference validation regex (used with `re.fullmatch(..., flags=re.ASCII)`):

```text
^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$
```

> **Note:** `re.fullmatch` with `re.ASCII` avoids Python's `$` matching a trailing newline (`\n`).

---

## 3. GitHub REST API Contract

| Attribute | Value |
|-----------|-------|
| Endpoint | `GET https://api.github.com/users/{username}/events` |
| Query Parameters (V1) | `per_page=30&page=1` (first page; GitHub max `per_page` is `100`) |
| Path Encoding | `urllib.parse.quote(username, safe="")` |
| Authentication | None (public activity only in V1) |
| Primary Rate Limit (unauthenticated) | **60 requests per hour per IP address** |
| Timeline Window (API limit) | Up to **300 events** total, created within the **past 30 days** |

### 3.1 HTTP Request Headers

| Header | Value | Purpose |
|--------|-------|---------|
| `Accept` | `application/vnd.github+json` | Official recommended GitHub REST API media type. |
| `X-GitHub-Api-Version` | `2026-03-10` | Explicit REST API calendar version (see comparison in Section 3.2). |
| `User-Agent` | `github-activity-cli/1.0` | Required descriptive identifier; GitHub rejects requests without a `User-Agent`. |

### 3.2 API Version Comparison & Recommendation

GitHub uses calendar-based versioning (`YYYY-MM-DD`) via `X-GitHub-Api-Version`:

| Version | Status | Official Notes |
|---------|--------|----------------|
| `2022-11-28` | Supported baseline / default | Requests omitting `X-GitHub-Api-Version` default to `2022-11-28`. Supported for at least 24 months after a newer version is released. |
| `2026-03-10` | Latest supported release | Current calendar version released March 10, 2026 (introduces breaking changes to some legacy media types/schemas). |
| Unsupported version | Rejected | Returns HTTP `410 Gone`. |

**Recommendation (pending owner confirmation):** Pin `X-GitHub-Api-Version: 2026-03-10` for new greenfield V1 work, with `2022-11-28` available as a fallback if any unexpected incompatibility is observed on `GET /users/{username}/events` during manual verification. Non-breaking additions apply to all supported versions.

### 3.3 Request Timeout Strategy

- Single blocking socket timeout of **10 seconds** passed to `urllib.request.urlopen(request, timeout=10)`.
- **Accuracy note:** Python's standard library `urllib.request.urlopen` applies this timeout to socket blocking operations (connect/read). It does **not** expose separate DNS resolution vs. TCP connect timeout settings.

---

## 4. Response Structure & Common JSON Fields

Successful requests return HTTP `200 OK` with a JSON array of event objects (newest first).

| Field | Type | Description | Always Present? |
|-------|------|-------------|-----------------|
| `id` | `string` | Unique event identifier. | Usually yes |
| `type` | `string` | Event type name (e.g., `"PushEvent"`). | Yes (defensively checked) |
| `actor` | `object` | Actor metadata (`login`, `display_login`, `id`, `avatar_url`, `url`). | Usually yes |
| `repo` | `object` | Repository metadata (`id`, `name` as `owner/repo`, `url`). | Conditional (may be missing/null) |
| `payload` | `object` | Event-specific payload object. | Conditional (may be `{}` or missing) |
| `public` | `boolean` | Indicates whether the event is public. | Usually yes |
| `created_at` | `string` | ISO 8601 UTC timestamp (e.g., `"2026-12-20T10:30:45Z"`). | Usually yes |

### 4.1 Example HTTP Request & Response

**Request:**

```http
GET /users/saurabh-9528/events?per_page=30 HTTP/1.1
Host: api.github.com
Accept: application/vnd.github+json
X-GitHub-Api-Version: 2026-03-10
User-Agent: github-activity-cli/1.0
```

**Illustrative Response (`200 OK`):**

```json
[
  {
    "id": "10000000001",
    "type": "PushEvent",
    "actor": {
      "id": 12345678,
      "login": "saurabh-9528"
    },
    "repo": {
      "id": 987654321,
      "name": "saurabh-9528/example-repo",
      "url": "https://api.github.com/repos/saurabh-9528/example-repo"
    },
    "payload": {
      "push_id": 2233445566,
      "ref": "refs/heads/main",
      "head": "abc123def456",
      "before": "000111222333"
    },
    "public": true,
    "created_at": "2026-12-20T10:30:45Z"
  },
  {
    "id": "10000000002",
    "type": "WatchEvent",
    "actor": {
      "id": 12345678,
      "login": "saurabh-9528"
    },
    "repo": {
      "id": 112233445,
      "name": "octocat/Hello-World",
      "url": "https://api.github.com/repos/octocat/Hello-World"
    },
    "payload": {
      "action": "started"
    },
    "public": true,
    "created_at": "2026-12-19T14:22:11Z"
  }
]
```

> **Verified API Note (Late-2025 Change):** GitHub updated the Activity Events API in late 2025 to shrink payloads and lower latency, removing `payload.commits` and commit count/summary fields from `PushEvent` responses. Live payload fields for specific accounts should still be spot-checked during integration verification.

---

## 5. Event Type Specifications (11 Target Events)

Every untrusted string (`repo.name`, `ref`, `action`, `tag_name`, `review.state`, `type`) is sanitized via `sanitize_text()` before display.

| Event Type | Verified Key Payload Fields | Standard Terminal Output Template | Fallback When Fields Are Missing |
|------------|-----------------------------|------------------------------------|----------------------------------|
| `PushEvent` | `ref` (`refs/heads/...`), `head`, `before`, `push_id`, `repository_id`; *optionally/historically* `size` | If strictly positive non-boolean `payload.size` exists: `- Pushed 1 commit to {repo}` / `- Pushed {N} commits to {repo}`. Otherwise: `- Pushed to {repo}`. | Missing `repo`: `an unknown repository`. **NEVER** infer from `distinct_size`, `commits` length, `push_id`, or SHAs. |
| `IssuesEvent` | `action` (`opened`, `closed`, `reopened`, `edited`, etc.), `issue` (`number`, `title`) | `- {Action} issue #{number} in {repo}` (or `- {Action} an issue in {repo}` if `number` missing) | Missing `action`: `- Updated an issue in {repo}` |
| `WatchEvent` | `action` (typically `"started"`) | `- Starred {repo}` *(GitHub `WatchEvent` represents starring a repository)* | Missing `repo`: `- Starred a repository` |
| `ForkEvent` | `forkee` (repository object with `full_name`) | `- Forked {repo}` (optionally `to {forkee.full_name}` if present) | Missing `repo`: `- Forked a repository` |
| `CreateEvent` | `ref_type` (`repository`, `branch`, `tag`), `ref` (name, `null` for repository) | `- Created a {ref_type} in {repo}` (for `repository`: `- Created repository {repo}`) | Missing `ref_type`: `- Created a resource in {repo}` |
| `DeleteEvent` | `ref_type` (`branch`, `tag`), `ref` (name) | `- Deleted a {ref_type} in {repo}` (optionally include `{ref}`) | Missing `ref_type`: `- Deleted a ref in {repo}` |
| `PullRequestEvent` | `action` (`opened`, `closed`, `reopened`, `merged` via `pull_request.merged` when `closed`), `pull_request` (`number`, `title`, `merged`) | `- {Action} pull request #{number} in {repo}` (`Merged` if `action == "closed"` and `pull_request.merged is True`) | Missing `action`: `- Updated a pull request in {repo}` |
| `IssueCommentEvent` | `action` (`created`, `edited`, `deleted`), `issue` (`number`), `comment` | `- Commented on issue #{number} in {repo}` (for `created`) or `- {Action} a comment on issue #{number} in {repo}` | Missing `issue.number`: `- Commented on an issue in {repo}` |
| `PullRequestReviewEvent` | `action` (`created`, `edited`, `dismissed`), `review` (`state`), `pull_request` (`number`) | `- Reviewed pull request #{number} in {repo}` (optionally append `({state})`) | Missing `pull_request.number`: `- Reviewed a pull request in {repo}` |
| `ReleaseEvent` | `action` (`published`, `created`, `edited`, `prereleased`, etc.), `release` (`tag_name`, `name`, `body`) | `- {Action} release {tag_name} in {repo}` | Missing `tag_name`: `- {Action} a release in {repo}` |
| `PublicEvent` | Empty object `{}` | `- Made {repo} public` | Missing `repo`: `- Made a repository public` |

### 5.1 PushEvent Commit Count Rule

To strictly enforce honesty and never fabricate data:
1. Check `payload.size` **only**: accept if and only if `isinstance(val, int) and not isinstance(val, bool) and val > 0`.
2. Do **not** use `distinct_size` alone as total commits, and do **not** require `size` and `distinct_size` to match.
3. Do **not** infer commit counts from `commits` array length, `push_id`, SHAs, or refs.
4. When a reliable positive `payload.size` is absent (observed in all 13 live `PushEvent` records during `T-016`), return `None` and format as `- Pushed to {repo}`.

Examples:
- `{"size": 1}` → `- Pushed 1 commit to owner/repository`
- `{"size": 5}` → `- Pushed 5 commits to owner/repository`
- `{"distinct_size": 3}` → `- Pushed to owner/repository`
- `{"size": 5, "distinct_size": 3}` → `- Pushed 5 commits to owner/repository`
- `{}` → `- Pushed to owner/repository`

---

## 6. Example Terminal Output

Illustrative output when commit count is available vs. absent:

```text
- Pushed 3 commits to username/repository
- Pushed to username/another-repo
- Opened issue #12 in username/repository
- Starred username/repository
- Created a branch in username/repository
- Forked username/repository
- Published release v1.0.0 in username/repository
- Made username/open-project public
```

---

## 7. Exit Codes & Output Streams

| Exit Code | Category | Trigger Conditions | Stream |
|-----------|----------|--------------------|--------|
| `0` | Success | Activity printed, empty activity message printed, or `--help` displayed | `stdout` |
| `1` | Usage / Input Error | Missing username, extra/unknown CLI args (overriding `argparse` default exit `2`), invalid username format | `stderr` |
| `2` | API / HTTP Error | HTTP `404`, `403`, `429`, `410`, `500`, `503`, or other non-2xx HTTP status | `stderr` |
| `3` | Network Error | Socket timeout (>10 s), DNS failure, connection refused/reset, TLS/SSL error, unexpected redirect | `stderr` |
| `4` | Response Format Error | Invalid UTF-8/JSON body, response exceeding 5 MiB limit, or top-level JSON is not an array (`list`) | `stderr` |

---

## 8. Edge-Case Handling

### 8.1 Pagination Strategy
- **V1:** No multi-page traversal. Requests page 1 with `per_page=30` (maximum 30 events).
- **Future:** Parse `Link` response headers and support `--page` / `--limit` up to GitHub's 300-event ceiling.

### 8.2 Rate Limit Handling
- Inspect `x-ratelimit-remaining` and `x-ratelimit-reset` (UTC epoch seconds) on HTTP `403` and `429` responses.
- Header names are matched case-insensitively (`response.headers.get("x-ratelimit-remaining")`).
- When `x-ratelimit-remaining == "0"`, print a clear message indicating the unauthenticated rate limit (60 req/hr) was exhausted, and include the formatted reset time from `x-ratelimit-reset` if it is a valid integer epoch timestamp.
- Do **not** automatically sleep or retry in V1.

### 8.3 Empty Activity Handling
- When the API returns `200 OK` with `[]`, print:
  ```text
  No recent public activity found for <username>.
  ```
- Exit with code `0` (not an error).

### 8.4 Missing Field Handling
- Missing `repo`, `payload`, `actor`, `action`, `ref`, or `issue`/`pull_request`/`release` sub-objects degrade cleanly using the table in Section 5.
- Non-dict values inside `payload` (e.g., `"payload": null`) are treated as `{}`.

### 8.5 Unknown Event Handling
- Any unrecognized `type` (e.g., `"GollumEvent"`, `"MemberEvent"`, or a future event type) outputs:
  - With `repo.name`: `- {sanitized_type} in {sanitized_repo}`
  - Without `repo.name`: `- {sanitized_type}`
- Missing or empty `type` outputs `- Unknown event in {sanitized_repo}` (or `- Unknown event`).

### 8.6 Malformed & Oversized Response Handling
- Read at most `5 MiB + 1` bytes from the response stream; bodies larger than 5 MiB raise `ResponseFormatError` → `stderr` + exit code `4`.
- Non-UTF-8 bytes, invalid JSON syntax, or non-list top-level JSON (e.g., `{}`, `"error"`, `123`) raise `ResponseFormatError` → `stderr` message + exit code `4`.
- Non-dict items inside the top-level JSON array are skipped gracefully so valid sibling events still display.

---

## 9. Unverified API Details & Items to Confirm During Implementation

| Item | Status | Notes |
|------|--------|-------|
| Exact live `PushEvent` payload shape for `saurabh-9528` | Unverified (no live API calls made during planning phase) | Late-2025 GitHub docs/changelog confirm commit arrays/counts were trimmed; code must handle both absent and present count fields. |
| Whether `saurabh-9528` currently has public events in the past 30 days | Unverified (no live network call in this phase) | Verify manually only during approved manual testing. |
| Secondary rate-limit response header (`Retry-After`) presence | Partially documented by GitHub | If `Retry-After` is present on `403`/`429`, optionally display its value in the error message. |

---

## 10. Official References

- GitHub REST API — List public events for a user: <https://docs.github.com/en/rest/activity/events>
- GitHub REST API — Event types: <https://docs.github.com/en/rest/using-the-rest-api/github-event-types>
- GitHub REST API — Rate limits: <https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api>
- Python `urllib.request`: <https://docs.python.org/3/library/urllib.request.html>
- Python `urllib.error`: <https://docs.python.org/3/library/urllib.error.html>
- Python `argparse`: <https://docs.python.org/3/library/argparse.html>
