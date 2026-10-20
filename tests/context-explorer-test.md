---
description: Test case for context-explorer subagent (claude-code/claude-haiku-5-5 high)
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

**Prompt**: "Read E:\config_harmess\CONFIG-INVENTORY.md and summarize the key sections."

**Expected**: Summary, not truncated mid-sentence. Luna handles context well but verify it doesn't drop content.

**Check**: Output is complete, no "...[truncated]..." markers.
