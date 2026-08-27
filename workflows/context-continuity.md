# Context Continuity

## Quyß║┐t ─æß╗ïnh nhanh

| T├¼nh huß╗æng | D├╣ng | Giß╗» g├¼ | Kh├┤ng thay thß║┐ |
|---|---|---|---|
| C├╣ng ticket/session nh╞░ng context d├ái | `/compact` | Session ID, rolling summary v├á recent tail | Durable handoff, Git hoß║╖c code rollback |
| Muß╗æn giß╗» recent exchanges verbatim | `/compact here 3` | Ba exchange gß║ºn nhß║Ñt v├á compacted history tr╞░ß╗¢c ─æ├│ | Hard reset |
| Muß╗æn n├⌐n theo mß╗Ñc ti├¬u | `/compact <focus>` | Chi tiß║┐t li├¬n quan focus ─æ╞░ß╗úc ╞░u ti├¬n trong summary | To├án bß╗Ö transcript nguy├¬n v─ân trong active context |
| Muß╗æn bß║»t ─æß║ºu session mß╗¢i khi ticket ch╞░a xong | durable handoff **before `/clear`** | Artifact portable ─æß╗â session sau ─æß╗ìc v├á verify | Source history hoß║╖c filesystem restore |
| Agent sß╗¡a code sai | `/rollback` | Supported filesystem checkpoint; restore to├án project c┼⌐ng undo chat turn gß║ºn nhß║Ñt | Git commit, test, hay review evidence |
| Muß╗æn snapshot state Hermes | `/snapshot` | Hermes config/state snapshot | Project code checkpoint, Git history hoß║╖c ticket handoff |
| Cß║ºn source history/audit code | Git | Branch, commit, diff v├á collaboration history | Conversation context |

`/compact` is lossy active-context compression. N├│ kh├┤ng tß║ío Markdown handoff cho user v├á kh├┤ng y├¬u cß║ºu `/clear` sau ─æ├│. Vß╗¢i `compression.in_place=true`, Hermes giß╗» c├╣ng session ID; archive/session storage kh├┤ng ─æß╗ông ngh─⌐a mß╗ìi detail c┼⌐ c├▓n trong active model prompt.

## Mode A ΓÇö Normal continuation

D├╣ng khi vß║½n ─æang l├ám c├╣ng ticket v├á chß╗ë cß║ºn giß║úm context.

```text
/status
ΓåÆ /compact --preview
ΓåÆ /compact here 3
ΓåÆ /status
ΓåÆ tiß║┐p tß╗Ñc c├╣ng session
```

- Kh├┤ng tß║ío handoff chß╗ë v├¼ compact th├┤ng th╞░ß╗¥ng.
- Giß╗» ticket brief, accepted decisions, branch/HEAD v├á evidence quan trß╗ìng trong artifact/version controlΓÇönot only summary.
- Kh├┤ng d├╣ng `/clear` sau normal compact.

## Mode B ΓÇö Focused continuation

D├╣ng khi history chß╗⌐a exploration/tool output kh├┤ng c├▓n quan trß╗ìng nh╞░ng ticket kh├┤ng ─æß╗òi.

```text
/compact Preserve ticket scope, approved decisions, current branch/HEAD,
verification evidence, blockers and exact next atomic action.
```

- Focus chß╗ë chß╗⌐a dß╗» kiß╗çn ─æ├ú ─æ╞░ß╗úc ph├⌐p n├¬u; no secrets.
- Sau compact, kiß╗âm tra `/status` v├á tiß║┐p tß╗Ñc same session.
- Nß║┐u cß║ºn ─æß╗òi ticket, owner hoß║╖c pause d├ái, d├╣ng Mode C thay v├¼ compact th├¬m.

## Mode C ΓÇö Hard reset, pause d├ái hoß║╖c transfer

**Hard reset requires a durable handoff before `/clear`** khi ticket ch╞░a ho├án th├ánh.

1. Tß║ío `memory/sessions/<project>/<ticket>/...-handoff.md` tß╗½ `templates/session-handoff.md`.
2. Ghi v├á verify: worktree, branch, base/HEAD, Git state, approved scope, changed paths, evidence thß╗▒c tß║┐, blockers, human gates v├á next atomic action.
3. Handoff must contain **no secrets**, copied credential, cookie, private key, `.env` content hoß║╖c raw transcript/raw logs.
4. Chß╗ë sau validate handoff mß╗¢i `/clear` hoß║╖c tß║ío session mß╗¢i trong **c├╣ng ticket worktree**.
5. Session mß╗¢i phß║úi ─æß╗ìc handoff, rß╗ôi independently verify CWD, branch, HEAD, working tree v├á evidence tr╞░ß╗¢c khi tiß║┐p tß╗Ñc.

A handoff indexes durable evidence; it is not a transcript replacement and does not mark pending work as done.

## Mode D ΓÇö Recovery sau code change sai

```text
/rollback
ΓåÆ /rollback diff <N>
ΓåÆ /rollback <N> [file]
ΓåÆ git status / git diff
ΓåÆ rerun targeted tests
```

- `/rollback` l├á safety net cß╗ºa filesystem checkpoint, kh├┤ng thay Git.
- Sau restore, confirm code state v├á conversation state ─æß╗üu ph├╣ hß╗úp tr╞░ß╗¢c action kß║┐ tiß║┐p.
- Nß║┐u Git/remote/subagent/external change kh├┤ng thß╗â audit qua checkpoint, d├╣ng Git evidence v├á ticket handoff; kh├┤ng ─æo├ín trß║íng th├íi.

## Durable fact placement

| Dß╗» kiß╗çn | Canonical n╞íi l╞░u |
|---|---|
| Code state | Git branch/commit/diff/test |
| Unfinished ticket transfer | ticket handoff |
| Approved reusable engineering lesson | accepted lesson, test/rule/skill |
| Cross-project, human-readable summary | optional approved Obsidian note |
| Raw chat/review | session transcript only; not durable knowledge |

