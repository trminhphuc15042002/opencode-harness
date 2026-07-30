# Selective Open Code Review

Open Code Review is not a required always-on MCP/agent because it would duplicate Arbiter and consume quota on trivial tasks.

Invoke it when a change is T2/T3, spans unfamiliar modules, has broad regression risk, or needs a second external review. Pin and scan the upstream source before its first installation. Its output is advisory; Arbiter and deterministic evidence remain the local completion gate.
