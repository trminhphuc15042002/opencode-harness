# Security and Secret Handling

- Never put tokens, passwords, private keys, connection strings or OAuth artifacts in Markdown, Git, task briefs, prompts or handoffs.
- A credential pasted into chat is treated as exposed; rotate it rather than reusing it.
- Pass a least-privilege environment only to approved MCP servers; never inherit all secrets.
- Sentinel review is mandatory for auth, authorization, payments, PII, migration, untrusted input, command execution, public API, infrastructure or low-rollback/high-impact changes.
- Before importing a third-party skill/MCP: pin source and license, scan/inspect, review network/subprocess/env access, and install the minimum required component.
