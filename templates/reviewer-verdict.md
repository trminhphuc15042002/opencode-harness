# Reviewer Verdict — <TICKET-ID>

The same sections as `## Output format` in `agents/arbiter.md`; a section with nothing to report says `none`.

## Disposition
approve | request changes | blocked
## Risk hypotheses
- <one of the 3 likeliest ways this change breaks, written before reading the diff> | held / did not hold | <evidence>
## Checklist
- <AC or checklist item> | pass / fail | <command + result, or file:line>
## Findings
- <ID> | <file:line> | <what is wrong> | <evidence> | <required action> | blocking: yes/no
## Behaviour changes
- <changed rule, default, validation, permission, calculation or user-facing text> | <the AC that asks for it, or `none`>
## drive_by
- <hunk with no checklist item> | accepted because <reason> / failed item
## Plan gaps
- <what the brief missed> | blocking: yes/no
## Tried to break
- <what you ran or mutated> | <result>
## Next action
<who does what next>
