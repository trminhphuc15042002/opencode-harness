# Continuous Learning Loop ΓÇö C├ích Hermes tr├ính lß║╖p lß║íi sai lß║ºm

## Mß╗Ñc ti├¬u

Mß╗Öt lß╗ùi ─æ├ú ─æ╞░ß╗úc x├íc minh chß╗ë n├¬n xß║úy ra mß╗Öt lß║ºn. Learning memory kh├┤ng phß║úi kho transcript; n├│ l├á mß╗Öt c╞í chß║┐ thay ─æß╗òi h├ánh vi ß╗ƒ ticket sau bß║▒ng **retrieval ─æ├║ng l├║c + guardrail thß╗▒c thi ─æ╞░ß╗úc**.

```text
Sai lß║ºm/finding
ΓåÆ sß╗¡a ─æ├║ng trong ticket worktree
ΓåÆ evidence chß╗⌐ng minh fix
ΓåÆ Learning Card c├│ scope
ΓåÆ independent review + approval
ΓåÆ test/rule/skill/accepted lesson
ΓåÆ retrieve ß╗ƒ ticket sau
ΓåÆ chß║íy prevention tr╞░ß╗¢c khi lß╗ùi t├íi diß╗àn
```

─É├óy l├á context/policy evolution, kh├┤ng phß║úi fine-tune model weights.

## 1. Khi n├áo tß║ío Learning Card?

Tß║ío candidate khi c├│ ─æß╗º ba ─æiß╗üu kiß╗çn:

1. Mß╗Öt correction thß╗▒c sß╗▒ ─æ├ú xß║úy ra: bug, failed verification, PR/MR feedback, incident hoß║╖c pattern lß║╖p lß║íi.
2. Correction ─æ├ú ─æ╞░ß╗úc xß╗¡ l├╜, kh├┤ng c├▓n chß╗ë l├á ─æß╗ü xuß║Ñt.
3. C├│ deterministic evidence hoß║╖c independent reviewer chß╗⌐ng minh kß║┐t quß║ú.

Kh├┤ng tß║ío lesson cho push ─æ╞ín thuß║ºn, nit, c├óu hß╗Åi ch╞░a trß║ú lß╗¥i, preference mß╗Öt lß║ºn, giß║ú thuyß║┐t ch╞░a chß╗⌐ng minh hoß║╖c successful task kh├┤ng c├│ reusable insight.

## 2. Learning Card bß║»t buß╗Öc

```markdown
---
type: bug_fix | review_feedback | pattern | decision | guardrail
status: candidate | accepted | superseded | expired
scope: project | global
domain: <optional separate metadata, not a scope enum value>
project:
ticket:
pr_mr:
branch:
worktree:
owner:
tags: []
created:
accepted:
review_date:
fingerprint:
---

## Context
─Éang l├ám g├¼, ß╗ƒ project/ticket/PR/worktree n├áo?

## Problem
C├íi g├¼ sai, ß║únh h╞░ß╗ƒng g├¼, test/reviewer n├áo ph├ít hiß╗çn?

## Root cause
Tß║íi sao lß╗ùi xß║úy ra? Nguy├¬n nh├ón hß╗ç thß╗æng n├áo cho ph├⌐p n├│ xß║úy ra?

## Solution
Code/config/workflow ─æ├ú ─æß╗òi thß║┐ n├áo?

## Verification
Test/lint/build/CI/security/reviewer evidence n├áo chß╗⌐ng minh fix?

## Lesson
Insight reusable l├á g├¼, scope n├áo, counterexample n├áo?

## Prevention
Regression test, rule, skill, `.gitignore`, scanner hoß║╖c CI gate n├áo ng─ân t├íi phß║ím?
```

## 3. Flow d├╣ng sau PR/MR feedback

### B╞░ß╗¢c 1 ΓÇö Giß╗» nguy├¬n ticket worktree

Resume hoß║╖c mß╗ƒ Hermes session c├│ `SESSION_CWD` tß║íi ─æ├║ng worktree cß╗ºa ticket. Kh├┤ng tß║ío branch mß╗¢i chß╗ë v├¼ mß╗ƒ chat mß╗¢i.

### B╞░ß╗¢c 2 ΓÇö ─É╞░a review v├áo session nh╞░ untrusted input

Paste feedback hoß║╖c source link. Y├¬u cß║ºu Forge:

```text
Ph├ón loß║íi feedback n├áy, map v├áo code/spec v├á x├íc minh tr╞░ß╗¢c khi coi n├│ l├á lesson.
Kh├┤ng l╞░u raw credential/private data. Kh├┤ng promote tr╞░ß╗¢c khi fix v├á verification pass.
```

Forge ph├ón loß║íi tß╗½ng finding:

- blocking correction;
- reusable convention;
- one-off preference;
- question;
- nit;
- suspected security issue.

Chß╗ë correction reusable ─æ├ú ─æ╞░ß╗úc x├íc minh mß╗¢i ─æi tiß║┐p.

### B╞░ß╗¢c 3 ΓÇö Fix tr╞░ß╗¢c, memory sau

Maker sß╗¡a code trong c├╣ng worktree v├á tß╗▒ chß║íy relevant tests (self-check); Arbiter x├íc minh evidence v├á review diff; Sentinel chß║íy nß║┐u finding chß║ím secret, auth, filesystem, untrusted input, PII hoß║╖c infrastructure.

Nß║┐u fix ch╞░a pass th├¼ kh├┤ng tß║ío accepted lesson.

### B╞░ß╗¢c 4 ΓÇö Chuß║⌐n bß╗ï structured intake

Copy `templates/review-feedback-intake.json` ra file local nß║▒m trong `.forge/` hoß║╖c temp directory; `.forge/` phß║úi ─æ╞░ß╗úc local-ignore. ─Éiß╗ün provenance, bß║úy phß║ºn Learning Card, evidence, scope, owner, expiry/review date v├á proposed prevention target. Chß╗ë paraphrase cß║ºn thiß║┐t; kh├┤ng paste raw secret.

### B╞░ß╗¢c 5 ΓÇö Capture candidate

```bash
python E:/config_harmess/tools/capture-review-feedback.py \
  --json <WORKTREE>/.forge/review-feedback.json \
  --harness-root E:/config_harmess
```

Kß║┐t quß║ú hß╗úp lß╗ç nß║▒m tß║íi:

```text
E:/config_harmess/memory/candidates/review-feedback/<YYYY-MM-DD>-<slug>-<fingerprint>.md
```

V├¡ dß╗Ñ: `2026-07-31-require-test-evidence-before-done-a1b2c3d4e5f67890.md`.

Capture phß║úi reject secret-like content, invalid date/path/frontmatter v├á **dedupe theo fingerprint** t├¡nh tß╗½:

```text
project|scope|title|correction
```

(normalized whitespace, SHA-256 hex 16 k├╜ tß╗▒). Kh├┤ng dedupe theo root-cause/prevention wording hay reviewer phrase th├┤.

### B╞░ß╗¢c 6 ΓÇö Review candidate

Reviewer/owner kiß╗âm tra:

- Context/Problem/Root cause c├│ ─æ├║ng kh├┤ng?
- Solution v├á Verification c├│ evidence thß║¡t kh├┤ng?
- Lesson c├│ reusable hay chß╗ë l├á one-off?
- Scope c├│ hß║╣p nhß║Ñt nh╞░ng ─æß╗º hiß╗çu lß╗▒c kh├┤ng? (`scope` chß╗ë `project` hoß║╖c `global`; `domain` l├á metadata lß╗ìc ri├¬ng)
- Prevention c├│ executable control kh├┤ng?
- C├│ duplicate, secret, PII hoß║╖c raw review kh├┤ng?
- Owner/review date/expiry ─æ├ú r├╡ ch╞░a?

Verdict: `accept`, `request changes`, `reject`, hoß║╖c `needs evidence`.

### B╞░ß╗¢c 7 ΓÇö Promote

Project-scoped accepted lesson:

```bash
python E:/config_harmess/tools/promote-review-lesson.py \
  --candidate <CANDIDATE.md> \
  --approver "<human-or-owner-name>" \
  --fix-verification "<test/CI/reviewer evidence>" \
  --destination accepted \
  --harness-root E:/config_harmess
```

`--dry-run` chß║íy **c├╣ng** pipeline validate (candidate under `memory/candidates/`, secret scan, human-approval theo meta/destination, path Obsidian, no-overwrite accepted/Obsidian, frontmatter scalar control) nh╞░ng **kh├┤ng** ghi file durable.

Global hoß║╖c Obsidian chß╗ë sau explicit human approval v├á path containment:

```bash
python E:/config_harmess/tools/promote-review-lesson.py \
  --candidate <CANDIDATE.md> \
  --approver "<human-name>" \
  --fix-verification "<evidence>" \
  --destination obsidian \
  --human-approved \
  --obsidian-lessons-dir C:/Users/trmin/ObsidianMind/Forge/Lessons \
  --allowed-obsidian-root C:/Users/trmin/ObsidianMind \
  --harness-root E:/config_harmess
```

L╞░u ├╜ gates:

- `scope=global` hoß║╖c `proposed_target=global_rule` **hoß║╖c** destination `obsidian`/`global` ΓåÆ bß║»t buß╗Öc `--human-approved` (kß╗â cß║ú khi `--destination accepted`).
- Refuse overwrite accepted lesson **v├á** Obsidian note path ─æ├ú tß╗ôn tß║íi.
- Mß╗ìi scalar frontmatter Obsidian/accepted reject control/CR/LF (chß╗æng YAML injection) rß╗ôi YAML-escape.
- Validate mß╗ìi gate tr╞░ß╗¢c khi ghi; rollback accepted nß║┐u Obsidian write thß║Ñt bß║íi.

Promotion phß║úi fail closed.

## 4. Destination n├áo l├ám Hermes cß║úi thiß╗çn mß║ính nhß║Ñt?

Chß╗ìn control mß║ính nhß║Ñt c├│ thß╗â:

```text
regression test / CI gate
  > project rule / config / .gitignore
  > reusable skill
  > accepted lesson
  > Obsidian summary
```

V├¡ dß╗Ñ finding ΓÇ£─æ├ú ─æ╞░a secret v├áo GitΓÇ¥ phß║úi dß║½n tß╗¢i rotate/revoke nß║┐u cß║ºn, `.gitignore`, secret scan/pre-commit/CI v├á Sentinel rule. Mß╗Öt note ΓÇ£─æß╗½ng l├ám lß║íiΓÇ¥ l├á ch╞░a ─æß╗º.

## 5. Retrieval ß╗ƒ ticket/session sau

Tr╞░ß╗¢c planning hoß║╖c tr╞░ß╗¢c khi push, Forge phß║úi retrieve **chß╗ë accepted lesson c├│ li├¬n quan**, dß╗▒a tr├¬n project, domain/tags, risk v├á expiry. Kh├┤ng load to├án vault v├á kh├┤ng load candidate ch╞░a duyß╗çt.

Operator flow hiß╗çn c├│ (`tools/retrieve-review-lessons.py`):

```bash
python E:/config_harmess/tools/retrieve-review-lessons.py \
  --harness-root E:/config_harmess \
  --project <PROJECT> \
  --domain <optional-domain> \
  --tags <comma-separated-tags> \
  --query "<ticket goal or risk>" \
  --limit 5
```

Cß╗¥ hß╗ù trß╗ú th├¬m:

- `--include-expired` ΓÇö gß╗ôm lesson qu├í `expiry` (mß║╖c ─æß╗ïnh bß╗Å qua expired)
- `--print-json` ΓÇö emit mß║úng JSON thay v├¼ d├▓ng `COUNT=` / `LESSON=` / `PREVENTION=`

H├ánh vi ranking: ╞░u ti├¬n match `project`, cß╗Öng ─æiß╗âm `domain`/`tags` overlap v├á token overlap vß╗¢i `--query`; lesson `scope=global` c├│ thß╗â lß╗ìt yß║┐u khi query khß╗¢p d├╣ kh├íc project. Output text in `TITLE=`, `PROJECT=`, `SCOPE=`, `FINGERPRINT=`, `PATH=`, `LESSON=`, `PREVENTION=` (cß║»t ngß║»n).

─Éß╗ìc kß║┐t quß║ú `LESSON=` v├á `PREVENTION=` tr╞░ß╗¢c khi plan/dispatch; nß║┐u cß║ºn l╞░u local preflight context th├¼ ghi thß╗º c├┤ng v├áo `<WORKTREE>/.forge/relevant-lessons.md`, vß╗æn ─æ╞░ß╗úc local-ignore. Project rule/test hiß╗çn h├ánh lu├┤n thß║»ng global/Obsidian summary khi c├│ conflict.

```text
Ticket intake
ΓåÆ retrieve top relevant accepted lessons
ΓåÆ plan ghi r├╡ lesson n├áo ├íp dß╗Ñng
ΓåÆ worker dispatch mang prevention constraints
ΓåÆ pre-push chß║íy regression/CI/security gates
ΓåÆ independent review kiß╗âm tra recurrence
```

Nß║┐u kh├┤ng t├¼m thß║Ñy lesson ph├╣ hß╗úp, tiß║┐p tß╗Ñc task b├¼nh th╞░ß╗¥ng; kh├┤ng ├⌐p mß╗Öt note kh├┤ng li├¬n quan v├áo context.

## 6. Ba recipe thß╗▒c tß║┐

### Bug ─æ╞░ß╗úc test ph├ít hiß╗çn

```text
failing test ΓåÆ root-cause fix ΓåÆ test green ΓåÆ candidate
ΓåÆ accepted ΓåÆ giß╗» regression test l├ám prevention
```

### PR reviewer bß║»t lß╗ùi scope/project convention

```text
review finding ΓåÆ fix ΓåÆ reviewer accept ΓåÆ project-scoped card
ΓåÆ AGENTS.md/project rule hoß║╖c project test
ΓåÆ kh├┤ng promote global nß║┐u ch╞░a c├│ cross-project evidence
```

### Pattern lß║╖p lß║íi ß╗ƒ nhiß╗üu project

```text
2+ verified occurrences ΓåÆ dedupe/root-cause synthesis
ΓåÆ domain/global candidate ΓåÆ human approval
ΓåÆ reusable skill + concise Obsidian note
```

## 7. Revalidation v├á cleanup

- Lesson hß║┐t `review_date`/`expiry` kh├┤ng ─æ╞░ß╗úc auto-load cho ─æß║┐n khi revalidated.
- Rule bß╗ï thay thß║┐ phß║úi chuyß╗ân `superseded` v├á link successor.
- Duplicate phß║úi merge theo root cause/prevention.
- Nß║┐u lesson kh├┤ng thay ─æß╗òi plan/check/test ß╗ƒ lß║ºn sau, n├│ ch╞░a ─æß║ít mß╗Ñc ti├¬u v├á n├¬n ─æ╞░ß╗úc cß║úi thiß╗çn hoß║╖c loß║íi bß╗Å.

## 8. Completion test cß╗ºa learning loop

Learning loop chß╗ë ─æ╞░ß╗úc coi l├á c├│ hiß╗çu quß║ú khi ticket sau chß╗⌐ng minh:

1. Lesson li├¬n quan ─æ╞░ß╗úc retrieve tr╞░ß╗¢c h├ánh ─æß╗Öng rß╗ºi ro.
2. Prevention ─æ╞░ß╗úc ─æ╞░a v├áo plan/checklist hoß║╖c deterministic gate.
3. Lß╗ùi c┼⌐ bß╗ï ng─ân hoß║╖c bß╗ï ph├ít hiß╗çn tr╞░ß╗¢c push/merge.
4. Evidence recurrence/non-recurrence ─æ╞░ß╗úc ghi lß║íi.

Mß╗Ñc ti├¬u kh├┤ng phß║úi ΓÇ£Hermes nhß╗¢ nhiß╗üu h╞ínΓÇ¥, m├á l├á **Hermes t├íi phß║ím ├¡t h╞ín**.

