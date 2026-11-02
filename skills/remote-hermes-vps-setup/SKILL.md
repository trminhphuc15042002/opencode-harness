---
name: remote-hermes-vps-setup
description: Use when setting up Hermes + Telegram bot on a remote VPS.
---

# Remote Hermes on a Linux VPS

## SSH from the Windows host
- No sshpass in git-bash. Use paramiko via uv: write a tiny script to `$TMPDIR` that connects with password from env vars (`H`, `P`) and runs one command with `get_pty=True`; run it with `uv run --quiet --with paramiko python <path>`.
- Pass the script path in native form (`cygpath -m $TMPDIR`); bare `/tmp` fails with native python.
- Test reachability first (socket connect to port 22, ping, github.com:22 as control). Timeout on 22 with other hosts fine = provider firewall, VPS still booting, or ISP/hotspot blocking the IP range; not a credentials problem. Do not retry blindly; ask user to check the console/firewall or switch network.
- Never store passwords/tokens in memory or skills; remind the user to rotate root password, BotFather token and API keys pasted in chat.

## Check install
`export PATH=$HOME/.local/bin:$PATH; hermes --version; ls ~/.hermes`. Install dir `~/.hermes/hermes-agent`. A running `hermes setup` in another pts is the user's wizard; leave it.

## Telegram gateway
1. Append to `~/.hermes/.env` (start with a newline; file may lack a trailing one): `TELEGRAM_BOT_TOKEN=...` and `TELEGRAM_ALLOWED_USERS=<numeric id>` (get id via @userinfobot). Without the allowlist the bot denies everyone (pairing: `hermes pairing approve`).
2. `hermes gateway install </dev/null` then `hermes gateway restart` (systemd user service + linger; needs `XDG_RUNTIME_DIR=/run/user/0` over SSH). Wrap in `timeout` and `</dev/null`; without it the call can hang the SSH session.
3. Check `~/.hermes/logs/gateway.log` for Telegram connect and `set_my_commands OK`.

## Model provider gotcha
Changing `model.provider` is not enough: also fix `model.base_url` in `~/.hermes/config.yaml` (default ships as openrouter.ai). Symptom: `HTTP 401: Missing Authentication header` from DeepSeek. For DeepSeek: key in `.env` as `DEEPSEEK_API_KEY`, `provider: deepseek`, `base_url: https://api.deepseek.com/v1`, default `deepseek-chat` (auto-normalized to deepseek-flash). Verify the key with `curl https://api.deepseek.com/user/balance -H "Authorization: Bearer $KEY"`, then `hermes gateway restart` and `hermes chat -q "..."` to confirm.

VPS is 1 GB RAM: keep gateway-only, no browsers.
