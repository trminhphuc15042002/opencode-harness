# Huly/Jira

Huly is active through the local `huly` skill and its reviewed CLI at `skills/huly/scripts/huly.mjs`. The credential lives in Windows User Environment as `HULY_PAT`; it is never stored in this repository. Base URL is `https://huly.nexoratechno.com`; workspace slug is `nexoratechnology`.

Read operations run without confirmation. Create and update operations require explicit user approval plus the CLI `--confirm` gate. Delete, token-management, workspace deletion and bulk mutation are intentionally unsupported.

The Nexora `hpat_` credential is exchanged at `POST /_accounts` with `getLoginInfoByPersonalToken`; it must never be sent directly as a Bearer token. Business data uses the official `@hcengineering/api-client` WebSocket connection.
