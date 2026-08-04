# Hermes → AgentPet bridge

`agentpet_hermes_hook.py` is an official-Hermes-shell-hook adapter for the local AgentPet executable at `E:\agentpet\agentpet.exe`.

It forwards only a normalized AgentPet state, Hermes session id, current working directory, and a short safe activity label. It never forwards prompts, responses, tool input, tool output, environment variables, or secrets.

## Lifecycle mapping

| Hermes hook | AgentPet state |
| --- | --- |
| `on_session_start` | `registered` |
| `pre_llm_call`, `pre_tool_call`, `post_tool_call` | `working` |
| `pre_approval_request` | `waiting` |
| `post_approval_response` | `working` |
| `post_llm_call` | `done` |

Unknown/finalization-only events are intentionally no-ops to avoid duplicate completion credit.

## Verification

```bash
hermes hooks list
hermes hooks doctor
hermes hooks test pre_llm_call
```

Remove the AgentPet command entries from the `hooks` config block, then restart Hermes, to roll back.
