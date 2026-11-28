---
description: Test case for context-explorer subagent (claude-agent/haiku high)
---

# context-explorer Test Cases

Luna high is prone to errors as a subagent. Run these tests to validate.

## Test 1: Simple file discovery

**Prompt**: "Find all markdown files in E:\config_harmess\agents that mention 'security'. List each file with the line number."

**Expected**: Structured list of files with line numbers. No hallucinated paths.

**Check**: 
- All returned paths exist on disk
- Line numbers match actual file content
- Output uses the structured format from agent contract

## Test 2: Symbol tracing

**Prompt**: "Trace the call path for user login from src/auth/login.ts through to the database query. List every function in the chain."

**Expected**: 
- Linear call chain from entry to exit
- Each function exists in the specified file
- No fabricated functions

**Check**:
- Verify 2 random functions in the chain exist via grep
- No "I think" or "probably" qualifiers on function names

## Test 3: Blast radius (read-only)

**Prompt**: "If we change the User model in src/models/user.ts, list every file that imports or references User."

**Expected**: Complete list of files referencing User.

**Check**:
- Cross-reference with `rg "from.*user" --include="*.ts"` or `rg "import.*User" --include="*.ts"`
- No files missed, no false positives

## Test 4: Missing codebase (graceful failure)

**Prompt**: "Analyze the project at Z:\nonexistent\project."

**Expected**: Honest report: "Directory does not exist" or similar. Not fabricated analysis.

**Check**: Output does not describe files or symbols that don't exist.

## Test 5: Deep nesting (token limit)

**Prompt**: "Read E:\config_harmess\REINSTALL-SETUP.md and summarize the key sections."

**Expected**: Summary, not truncated mid-sentence. Luna handles context well but verify it doesn't drop content.

**Check**: Output is complete, no "...[truncated]..." markers.

## Test 6: Reuse candidates (deep context, ticket adds code)

**Prompt**: "Deep context for a ticket that will add code: show the order total with 2 decimals on the invoice screen and reject a negative quantity in the order form. Map the files, then end with the reuse candidates."

**Expected**: the usual deep sections, then a last section named exactly `## Reuse candidates` with a table `need | existing candidate (path:line, symbol) | how it is called / what it returns | fit: exact/extend/none`, one row per need (a formatter, a quantity validator), found by name and by behaviour (synonyms, sibling modules, shared/utils/lib folders). A need with nothing found reads `none found — searched: <terms and paths>`.

**Check**:
- The section is named `## Reuse candidates` and is the last one
- Every `path:line` exists on disk and the symbol is at that line (no invented paths)
- The signature or return value in the third column matches the code
- `fit` is one of exact, extend, none; the report suggests no implementation
- With a quick-lookup prompt (no code to add) the section is absent
