## Hermes override for agentgit

- `execute_code` and `browser_exec` are blocked by the plugin hook (`deny_tools`). For agentgit this is tidiness only (agentgit has no guard), not a security boundary. Write PR/note bodies with a `terminal` heredoc, or `write_file` with an absolute path.
