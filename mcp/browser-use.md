# Browser Use Integration Record

> **RETIRED (2026-08-18)** — replaced by the OpenChamber built-in web browser (`openchamber_web`). No Browser Use MCP / CDP Chrome is used by `ui-qa` anymore. Kept for reference; do not re-activate.

- Upstream: `https://github.com/browser-use/browser-use`
- Audited source revision: `f0aa3a8bb03779c71a5aa262d389e3bfe6b77cdc`
- Installed package: `browser-use==0.13.7` in `E:\config_harmess\.runtime\browser-use` (Git-ignored).
- Browser engine: local Chromium installed through the package CLI.
- Transport: local stdio MCP (`browser-use.exe --cli-mcp`) only in the `ui-qa` profile.
- Telemetry: explicitly disabled via Browser Use CLI; no Browser Use cloud/API key configured.
- Browser boundary: dedicated Chromium CDP endpoint at `127.0.0.1:9223` (Chrome if present; local Edge Chromium fallback); never attach to a personal/default browser profile.
- Risk: CLI-MCP exposes a Python-execution browser tool. It is a privileged UI QA capability, not a global general-purpose MCP.
