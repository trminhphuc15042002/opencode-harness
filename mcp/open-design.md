# Open Design MCP

Local-first design workspace daemon wired into opencode (`opencode.json` → MCP `open-design`).

## Connection

- MCP client spawns `daemon-cli.mjs mcp --daemon-url http://127.0.0.1:62089` (fixed URL in config).
- The daemon must be running headless on port 62089 for MCP to reach it.

## Why a scheduled task

The Open Design GUI app starts its daemon on an ephemeral port, so the MCP config's fixed
`62089` fails unless a dedicated daemon is running there. The app's bundled `better-sqlite3`
is compiled for a newer Node ABI than `E:\opendesign\node24`, so the standalone daemon must
run under the Electron runtime (`ELECTRON_RUN_AS_NODE=1`).

## Setup

- Launcher: `C:\Users\trmin\AppData\Local\Temp\opencode\od-daemon-start.cmd`
- Task: `OpenDesignDaemon` (scheduled at logon) → starts headless daemon on `127.0.0.1:62089`.
- Logs: `C:\Users\trmin\AppData\Local\Temp\opencode\od-daemon.log`

## Health check

```powershell
& "E:\opendesign\node24\node-v24.18.0-win-x64\node.exe" "E:\opendesign\Open Design\resources\app\prebundled\daemon\daemon-cli.mjs" daemon status --daemon-url http://127.0.0.1:62089
```

## Notes

- If the GUI app is launched first, it spawns its own daemon on a random port; that daemon and
  the headless 62089 daemon can coexist. Restart the MCP client if the daemon restarts.
- Upstream: `https://github.com/nexu-io/open-design` (installed v0.12.0 at `E:\opendesign`).
