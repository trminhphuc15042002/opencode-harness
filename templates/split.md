# <ID> — work split

Copied by Forge to `<ticket worktree>/.forge/split.md` after plan approval, then checked with
`python E:/config_harmess/tools/split_check.py --repo <ticket worktree>` (exit 0 prints the waves).

Rules: `files` is a comma-separated list of globs (no `{a,b}` braces); two slices never match the same
file; shared files (lockfile, package.json, migrations, route/i18n/barrel index) have one owner;
`depends_on` only when a slice needs another slice's output (an API, a type, a contract file);
`tier` is chosen per slice (low = mechanical, medium = multi-file, high = coupled/risky).

## Slices
| id | tier | files | depends_on | verify |
|---|---|---|---|---|
| S1 | medium | `packages/api/src/x/**` | - | `pnpm vitest run packages/api/src/x` |
| S2 | low | `apps/web/src/components/ui/y.tsx` | - | `pnpm vitest run y` |
| S3 | medium | `apps/web/src/features/x/**` | S1 | `pnpm vitest run apps/web/src/features/x` |
