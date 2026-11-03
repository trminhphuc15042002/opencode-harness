# Bypass checklist for agent tool guards (pre-tool hooks, diff scanners)

Use when building or reviewing a guard that limits what an LLM agent may do through tool calls (shell, file writes) or a diff-scan run at review time. The threat is an agent that slips by mistake or reward-hacks, not a human with OS access. Probe each item with a real call through the guard, not just by reading code.

## Shell command parsing
- **Unquoted newlines separate commands.** `shlex(whitespace_split=True)` treats `\n` as whitespace, so `echo hi` + newline + `git add -A` turns into one segment that starts with `echo` and is never checked. Split on unquoted `\n`/`\r\n` the same way as on `;`, `&&`, `||` and `|`. Agents write multi-line commands all the time, so this is the bypass that actually gets hit.
- Check nested shells (`bash -c "..."`, `eval ...`, which needs the same re-parse), env-var prefixes, absolute paths to `git`, and `git -C <dir>`.
- **Heredoc bodies: never quote-track them, never drop them from scanning.** An apostrophe in a body (`Don't`) opens a fake quote that hides later real lines (`git add -A` after `EOF`). Detect unquoted `<<`/`<<-` (not `<<<`; strip `$` from `$'EOF'`/`$"EOF"` delimiters), several per line; cut each body (up to the line that exactly equals the delimiter, CR stripped, leading tabs for `<<-`) out of the outer line, then scan every body line and the delimiter line as standalone commands. Why: any rule that drops text the guard *thinks* is data gets bypassed whenever detection is wrong (`bash -c "$(cat <<EOF ...)"` re-parsed without the outer `bash`, `$'EOF'`, `(( 1<<N ))`), while over-scanning only over-blocks a body that literally contains a blocked command. Do not detect heredocs inside `((`…`))`/`$((`…`))` arithmetic. If the delimiter never appears, keep the lines (fail closed).
- **Do not simulate the shell's cwd.** Tracking `cd` to decide which file a relative path names is a bypass factory: heredoc bodies, comments with a stray `(`, subshells, `pushd`, `{ cd; }`, `then cd`, `builtin cd`, `x=1 cd`, `cd` in functions and globbed targets all desync the tracker, and each fix opens the next hole. Instead resolve staging paths only against the tool call's `workdir`, and block any call that contains a `cd`/`pushd`/`popd` word anywhere (heredoc bodies and comments included; quoted words like `-m "fix cd"` excluded) together with `git add/stage/commit/update-index`, telling the agent to set `workdir` and run git in a separate call. Routine `cd sub && npm test` stays allowed.
- **Other directory changers without a `cd` word:** `env -C <dir>` / `env --chdir` (anywhere among env's options, e.g. `env -i -C .`, `env FOO=1 -C sub`), `git --work-tree` / `--git-dir`, `GIT_WORK_TREE` / `GIT_DIR` / `GIT_INDEX_FILE` / `GIT_COMMON_DIR` as inline assignment, env argument or `export`, and `git -C <path>` that resolves outside the repo or contains `$`, a backtick, a glob or `~`. Block them together with add/stage (fail closed); do not try to follow them.
- **Scan every token, not the command position.** Detecting `git`, `bash|sh|zsh|dash|ksh -c` or `eval` only as the first word after a known-wrapper list is bypassed by any wrapper that takes an option value or is not on the list (`sudo -u x`, `env -u FOO`, `time -p`, `nice`, `timeout 5`, `ionice -c3`, `env -S 'bash -c'`, `bash -c -- '...'`). Treat ANY token whose basename (lowercased, `.exe` stripped) is `git` as the start of a git command, and any shell/`eval` token as a re-parse point (`-c`, combined `-lc`/`-ec`, skip `--`, re-split `env -S`; unparseable or deeply nested text -> block when git is mentioned). Accepted over-block: an unquoted `echo git add -A`.
- **Quoted punctuation is a word, not an operator.** After shlex removes quotes, `-m ';' -a` and `-m '>' -a` look like separators/redirects and hide `-a`; use a tokenizer that returns `(word, is_operator)` and treat only unquoted `();<>|&` runs as operators.
- **Track `$(` frames inside double quotes.** In `git commit -m "$(cat <<'EOF' ... EOF)"` an odd `"` in the message otherwise flips quote state and hides the next line. Use a frame stack (`'`, `"`, `$(`, parens), not one quote flag.
- **Redirections are not arguments.** shlex with `punctuation_chars` splits `<`/`>` into their own tokens; if only `;&|()` count as separators, `2`, `>&`, `1`, `/dev/null` stay as words. That over-blocks routine commands (`git commit -m x 2>&1` read as a pathspec) AND hides commands (`>/dev/null git add -A` starts with `>` so it is never recognised as git). Drop each redirect operator with its target and a preceding fd number; treat paren tokens as separators so `cat <(git add -A)` is still scanned.
- **Every block rule needs allow-tests for routine forms.** A remediation that adds block rules without tests for `2>&1`, `>/dev/null`, `| tail`, `-F - <<EOF` and `$(cat <<EOF)` commit messages ships an over-block that stops workers from committing. Brief allow and block cases together.
- **Interactive input path.** If the agent can start a pty shell and send it text (a process write/submit tool), run the same command rules on that text or block those actions.

## git staging (for "no `git add -A`" / "never stage .env" rules)
All of these stage everything or stage protected files without saying `-A`:
- magic pathspecs: `':!x'` (exclude-only means everything), `:/.env`
- a quoted `'*'`: git's own glob matches dotfiles
- a directory pathspec (`git add config`) that contains a protected file
- `git add -u` / `--update` / `--no-ignore-removal`
- `git commit <pathspec>` (e.g. `git commit .`), which behaves like `commit -a`
- `git -c alias.x=add x -A`, and the same through `--config-env`, `GIT_CONFIG_*` env (incl. `export GIT_CONFIG_COUNT=...`), `git config alias.*` / `include.*` writes
- `git update-index --add` / `--cacheinfo` / `--index-info`

Fix: block `:`-prefixed pathspecs, `-u`/`--no-ignore-removal`, commit with a positional pathspec, `git -c`/`--config-env`/any `GIT_CONFIG*` token, alias/include config writes (reads with `--get*`/`--list` stay allowed) and update-index staging flags. Expand glob and directory specs with `git ls-files -mo --exclude-standard -- <spec>` (argv list, no shell), check every result, and block if the expansion fails.

## Diff-based scanners
- **`.gitattributes` can blind them.** A `-diff`/`binary` attribute makes `git diff` print "Binary files differ" with no +/- lines, so secret and test checks see nothing. Run `git -c core.attributesFile=<devnull> diff --text --no-ext-diff --no-textconv`, report any binary-only change, and protect `.gitattributes`.
- Take the allow-list from the reviewer's brief, not from a file the agent can write.

## Guard config
- **A missing policy file means "no rules" (fail open).** Block shell commands that mention the policy file name, matching each shell token's basename too (fnmatch for globs like `forge-perm*.json`, and after quote removal for `"forge-""permissions.json"`), so the guarded agent cannot delete or rename its own policy.
- **Malformed config fails closed, including for the coordinator.** Name the recovery command in the block message and document that a human must run it. The fail-closed branch must cover every tool the guard checks, including process stdin tools (write/submit), not only edit and shell tools.
- **Hook exceptions.** If the host swallows hook exceptions and runs the tool anyway, wrap the whole hook body and block on any exception.

## Secret detection
- Cover AWS `AKIA` and temporary `ASIA` keys, GitHub classic and fine-grained tokens, GitLab, Slack, `sk-`/`sk-ant-`, Stripe `sk_live_`/`rk_live_`, Hugging Face, npm, JWT and PEM private-key headers.
- Apply the placeholder test (`${`, `<`, `process.env`, `example`) to the matched value only, not to the rest of the line, or a trailing comment containing `<` hides a real key.
- Do not flag code expressions (`password = getPassword()`, member access). That keeps false positives low enough that workers don't stall on them.
- Never echo the matched value in block messages or scan output.

## Accepted limits to state explicitly
Test-weakening heuristics (counting skip markers and assertions) miss `assert True` swaps, renamed test functions and runner-config edits. Say so in the reviewer brief so every test diff still gets read.

Deliberate-step shell indirection (`$(echo git) add`, `xargs git add`, command substitution inside double quotes, stdin split across several process writes, git plumbing like `read-tree`/`hash-object`) is cheaper to leave to the mandatory review-time diff-scan than to parse; list it in a comment next to the terminal rules and ask the human to accept it.
