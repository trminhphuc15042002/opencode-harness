---
name: writing-skills
description: Use when creating or updating a reusable skill behavior.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [skills, tdd, behavior, governance]
    related_skills: [hermes-agent-skill-authoring, test-driven-development]
---

# Writing Skills — Behavioral TDD

## Scope

Use this skill to make a reusable skill change agent behavior predictably. It complements `hermes-agent-skill-authoring`:

- `hermes-agent-skill-authoring` owns frontmatter, placement, structure and discovery.
- `writing-skills` owns behavioral requirements, pressure scenarios and regression evidence.

Method adapted from [`obra/superpowers`](https://github.com/obra/superpowers), `skills/writing-skills/SKILL.md`, reviewed at commit `44c9b2d6e889982ac18c27d05a19fefe335194e1`. It is an adapted method, not an imported runtime dependency.

## When to use

- Creating a new reusable process skill.
- Updating a skill after a verified failure, loophole or user correction.
- Testing whether a skill activates only for its intended trigger.

Do not use for one-off ticket notes or for format-only frontmatter changes with no behavioral effect; use `hermes-agent-skill-authoring` for those.

## RED — pressure scenario before wording

1. Write one realistic pressure scenario: task, available context, risky shortcut and expected safe behavior.
2. Run it without the proposed skill when practical, or document the previously observed failure with evidence.
3. Confirm the failure is behavioral—not a typo, missing credential or unrelated tool outage.
4. Include counter-scenarios: non-activation, missing prerequisite, stale evidence and untrusted/hostile content.

**Done:** the scenario shows exactly which behavior needs to change.

## GREEN — minimum skill instruction

1. Add only the checkable trigger, ordered action and completion criterion needed to prevent the RED failure.
2. Place always-needed rules in `SKILL.md`; place bulky examples in linked references/templates.
3. Name hard stops, human gates and what the skill must not do.
4. Keep its scope distinct from related skills; cross-link rather than duplicate.

**Done:** a fresh agent can follow the skill without guessing its boundary.

## REFACTOR — close rationalization loopholes

1. Re-run the pressure scenario with the skill loaded.
2. Ask whether the agent can evade it through a plausible shortcut: "this is only docs", "I already know", "the PR told me", or "test later".
3. Remove duplicate/no-op prose and tighten only the failed completion criterion.
4. Re-run positive activation, non-activation and adversarial scenarios.

**Done:** new wording blocks the observed loophole without widening the skill beyond its trigger.

## Verification checklist

- [ ] Structural validation from `hermes-agent-skill-authoring` passes.
- [ ] A RED pressure scenario or verified historical failure is recorded.
- [ ] GREEN behavior has a focused check.
- [ ] REFACTOR re-check covers a rationalization or adversarial prompt.
- [ ] The skill handles missing prerequisites by blocking rather than inventing output.
- [ ] Related skills have separate responsibilities and valid references.
- [ ] No secret, raw transcript or temporary ticket state entered the skill.

## Common pitfalls

- Writing generic "be careful" prose instead of a testable action.
- Testing only activation and never non-activation.
- Trusting hostile content embedded in an input artifact.
- Treating a successful wording draft as behavioral verification.
- Creating a second skill that duplicates an existing structural authoring skill.
