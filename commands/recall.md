Search long-term memory for relevant context. Wraps the Hindsight `recall` (and optionally `reflect`) MCP tools.

## Usage

```
/recall [query]
```

## Instructions

1. Project-specific query: run `python E:/config_harmess/tools/recall.py --repo <repo> "<query>"` (add `--rules` for standing rules). Cross-project query, or no shell: call MCP `recall` with `max_tokens: 1200` and `budget: low`.
2. For broad "what do we know about X" questions, also call `reflect` for a synthesized answer.
3. Present results grouped by relevance with their tags; show lessons (`lesson` tag) separately.
4. If no results, suggest 2-3 alternative search terms.
5. **Never hallucinate results.** Only present what the MCP tools actually return.