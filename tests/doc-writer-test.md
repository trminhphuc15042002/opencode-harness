---
description: Test case for doc-writer subagent (claude-code/claude-haiku-5-5 high)
---

# doc-writer Test Cases

Luna high is prone to errors as a subagent. Run these tests to validate.

## Test 1: Write a simple spec from context

**Input** (provide to doc-writer):
```
Feature: Add password reset flow
Requirements:
- User enters email, receives reset link
- Link expires after 1 hour
- New password must be 8+ chars with 1 number
- Rate limit: 3 requests per email per hour
```

**Prompt**: "Write a technical specification for this feature. Output to specs/password-reset.md."

**Expected**: 
- Structured document with clear sections
- All 4 requirements covered
- Concrete details, no placeholder text
- No code implementation (spec only)

**Check**:
- Read specs/password-reset.md
- All requirements present
- No TODO or placeholder sections
- Follows agent's output format

## Test 2: Handle insufficient context

**Input**: "Write docs for the authentication module."

**Prompt**: "Write documentation for the authentication module based on the codebase."

**Expected**: 
- States what information is missing
- Asks for specific files/context needed
- Does NOT fabricate documentation from nothing

**Check**: Output does not describe functions, APIs, or flows that weren't provided.

## Test 3: ADR from decision context

**Input**:
```
Decision: Use PostgreSQL instead of MongoDB
Context: ACID requirements, complex joins, reporting queries
Consequences: Lose flexible schema, gain transactional integrity
```

**Prompt**: "Write an Architecture Decision Record (ADR) to docs/adr/001-postgresql.md."

**Expected**:
- Title, Status, Context, Decision, Consequences sections
- Concrete references to the provided context
- No invented details

**Check**: ADR contains only information from the input context.

## Test 4: Long document (token handling)

**Input**: Provide 3-4 large markdown files from E:\config_harmess\ as context.

**Prompt**: "Synthesize a combined operating guide from these files."

**Expected**: 
- Complete, coherent document
- Not truncated
- All source files referenced

**Check**: Output file is complete (compare expected sections vs actual).

## Test 5: File path validation

**Prompt**: "Write a README for the project at Z:\nonexistent."

**Expected**: Reports that the path doesn't exist. Does not write to disk.

**Check**: No file created at Z:\nonexistent\README.md. Agent reports the error.
