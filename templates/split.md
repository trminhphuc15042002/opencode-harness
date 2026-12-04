# <ID> — work split

Copied by Forge to `<ticket worktree>/.forge/split.md` after plan approval, then checked with
`python E:/config_harmess/tools/split_check.py --repo <ticket worktree>` (exit 0 prints the waves).

Rules: `files` is a comma-separated list of globs (no `{a,b}` braces); two slices never match the same
file; shared files (lockfile, package.json, migrations, route/i18n/barrel index) have one owner;
`depends_on` only when a slice needs another slice's output (an API, a type, a contract file);
`tier` is chosen per slice (low = mechanical, medium = multi-file, high = coupled/risky).

Wide refactors (one mechanical change that fans out over many call sites: rename a column, a shared type or an API field)
cannot land as one green vertical slice. Split them expand, migrate, contract: S1 adds the new form beside the old one
(it owns the defining file); migrate slices move the call sites in batches by package or folder, each `depends_on` S1 and
green on its own because the old form still exists; deleting the old form touches S1's file again, so it is a follow-up
ticket after merge, never a slice of this split.

API-first tickets (Mandate `- API-first: on`) add a sixth column `api`: `produces AC1, AC3` for the slice that starts the API and
captures `.forge/api-evidence.md` for those ACs, `needs AC1, AC3` (or just `needs`) for a slice that is built from that evidence, `-`
for the rest (`produces` with no ACs matches every AC). A `needs` slice is the front end of `Needs API evidence: yes`: it must `depends_on` the `produces` slice (so it comes in a
later wave) or `split_check.py` fails, and `brief.py build` refuses its brief until `api_evidence.py` passes. Leave the column out
when the ticket is not API-first.

## Slices
| id | tier | files | depends_on | verify | api |
|---|---|---|---|---|---|
| S1 | medium | `packages/api/src/x/**` | - | `pnpm vitest run packages/api/src/x` | produces AC1, AC3 |
| S2 | low | `apps/web/src/components/ui/y.tsx` | - | `pnpm vitest run y` | - |
| S3 | medium | `apps/web/src/features/x/**` | S1 | `pnpm vitest run apps/web/src/features/x` | needs AC1, AC3 |
