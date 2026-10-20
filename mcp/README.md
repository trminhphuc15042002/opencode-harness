# MCP Policy

MCP is capability infrastructure, not an install-all catalog. Every server needs a manifest, reviewed source, least privilege and a smoke test after installation (`opencode mcp list`, then one read-only tool call).

Baseline: CodeGraph local code intelligence. Huly is available through the local `huly` skill with runtime secrets and explicit confirmation for writes; see `huly-jira.md`. Jira remains deferred. Disable MCP sampling for untrusted servers.
