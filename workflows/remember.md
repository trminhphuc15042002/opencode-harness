Explicitly save an insight, decision, or learning to Hindsight for future sessions. Wraps the `retain` MCP tool.

## Usage

```
/remember [what to remember]
```

## Instructions

1. Extract the core insight, decision, or fact; write it as one self-contained paragraph (preserve the user's phrasing).
2. Build tags: `project:<repo-name>` (omit if global), `type:<pattern|preference|architecture|bug|workflow|fact>`, plus `lesson` for prevention lessons.
3. Call `retain` with `content` and `tags`; mention relevant file paths inside the content.
4. Confirm the save and show the tags so the user knows retrieval terms.