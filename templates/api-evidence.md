# API evidence — <ID>

Written once by the back-end work from the API running live (saved as `api-evidence.md` where the brief's `API evidence:` line says), and never edited by hand afterwards (capture again instead). Front-end work is built from this file only; `python E:/config_harmess/tools/api_evidence.py --repo <ticket worktree>` checks it (`API_EVIDENCE_PASS`).

Base URL: http://localhost:3101
Commit: <back-end commit sha the API was started from>
Captured: 2026-11-28T10:15:00+07:00
Source: live

Rules for the file:
- Header: `Base URL:` (http or https), `Commit:` (HEAD of the back end when captured; it must be HEAD or an ancestor of it, and not older than the last change to the API code), `Captured:` (ISO time), `Source: live`. The checker accepts only `Source: live` and a `Base URL:` that does not look like a mock service; the commit must exist in this repository.
- What `API_EVIDENCE_PASS` proves: the file has the format above and says it is live. It does not prove the responses were really captured: a well-formed file written by hand would pass too. That is why the report names the exact commands and pastes their raw output, to be compared with this file.
- One section `## AC<n> — <title>` for every AC the brief lists under `API ACs`; each holds one or more cases.
- A case is a request block, then a `response` block. The request is a fenced `http` block (method, path or URL, headers, body) or a `bash` block with the exact `curl` command; secrets are written `<token>` or `<redacted>` (Bearer and Authorization values, JWTs, passwords, cookies, API keys, `access_token`). A shell variable such as `$TOKEN` also counts as a placeholder.
- The `response` block is raw: status line (`HTTP/1.1 200 OK`), the relevant headers, a blank line, the full body (pretty or raw JSON). A body cut short is marked `…[truncated N bytes]`. A 2xx or 4xx body that claims JSON must parse.
- An AC whose text names an error (lỗi, invalid, 401, 403, 404, error) should have a 4xx case; a warning when it has none.

## AC1 — <title of the AC>

### Case 1: list returns the new field

```http
GET /api/expenses?limit=2 HTTP/1.1
Authorization: Bearer <token>
Accept: application/json
```

```response
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8

{
  "items": [
    { "id": 41, "accountCode": "6421", "amount": 1200000 },
    { "id": 42, "accountCode": "6422", "amount": 350000 }
  ],
  "total": 2
}
```

### Case 2: unknown account is refused

```bash
curl -i -X POST http://localhost:3101/api/expenses -H 'Authorization: Bearer <token>' -H 'Content-Type: application/json' -d '{"accountCode":"0000","amount":1}'
```

```response
HTTP/1.1 422 Unprocessable Entity
Content-Type: application/json; charset=utf-8

{ "error": "invalid_account", "message": "Tài khoản không tồn tại" }
```
