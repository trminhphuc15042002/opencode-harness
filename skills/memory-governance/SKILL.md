---
name: memory-governance
description: Use when proposing a reusable lesson from task evidence.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [forge, fullstack, workflow]
  related_skills: [pr-review-learning]
---

# Memory Governance

Promote only evidence-backed, scoped lessons with owner/expiry. Project-local needs reviewer approval; global needs explicit human approval. Prefer a regression test or canonical rule over free-form memory.

## PR/MR review path

When the evidence is pasted PR/MR review feedback, use skill `pr-review-learning` and:

- `tools/capture-review-feedback.py` for learning-card candidates under `memory/candidates/review-feedback/`;
- `tools/promote-review-lesson.py` for gated promotion (`--human-approved` for global/Obsidian **and** for `scope=global` / `proposed_target=global_rule`);
- `tools/retrieve-review-lessons.py` at ticket/session intake (project/domain/tags/query; skip expired).

Every accepted technical lesson is a learning card (Context → Prevention). Prefer regression tests/rules/skills over free-form prose. Never store secrets or raw review dumps in accepted memory or Obsidian.

## Hindsight (Hermes) saves are asynchronous

`hindsight_retain` returns "queued" the moment it accepts the text; fact extraction runs later on the server and can fail without any message in the chat. Never tell the human a lesson is saved on the "queued" reply alone:

1. After a retain, confirm with one `hindsight_recall` using distinctive words from the lesson. Empty result = not stored; say so.
2. Diagnose with `python E:/config_harmess/hermes/hindsight_setup.py status` (a rising `failed_operations` or a `last_memory_write_at` that does not move means writes are failing) and `grep -n "ERROR" ~/.hindsight/profiles/hermes.log | tail`. An `HTTP 402 insufficient_balance` or 401/429 from the extraction LLM means the provider account needs credit or a key, which only the human can fix; reads (recall) keep working. If 402 continues after the human says they topped up, check the balance of the exact key Hindsight uses (`HINDSIGHT_API_LLM_API_KEY` in `~/.hindsight/profiles/hermes.env`): read it into a shell variable without printing it and call the provider's balance endpoint (DeepSeek: `curl -H "Authorization: Bearer $KEY" https://api.deepseek.com/user/balance`). A zero balance there means the credit went to a different account or key; tell the human to top up that key's account or put the funded key in the source config (not only the generated env file) and restart the daemon.
3. Failed operations do not retry after the provider is fixed: re-run the `hindsight_retain` and verify again with recall.
4. While writes are down, keep the lesson where it survives: the evidence file or MR text of the ticket, and a skill patch when it is a reusable rule.
