import importlib.util
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("split_check", ROOT / "tools" / "split_check.py")
sc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sc)

HEAD = "## Slices\n| id | tier | files | depends_on | verify |\n|---|---|---|---|---|\n"
API_HEAD = "## Slices\n| id | tier | files | depends_on | verify | api |\n|---|---|---|---|---|---|\n"


class SplitCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
            subprocess.run(["git", "-C", self.repo, *args], check=True)
        for rel in ("src/a/page.tsx", "src/a/util.ts", "src/b/page.tsx", "src/c/api.ts", "package.json", "src/index.ts"):
            p = Path(self.repo, rel)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x\n", encoding="utf-8")
        subprocess.run(["git", "-C", self.repo, "add", "-A"], check=True)
        subprocess.run(["git", "-C", self.repo, "commit", "-q", "-m", "base"], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_split(self, rows, max_parallel=4, head=HEAD):
        path = Path(self.repo, "split.md")
        path.write_text(head +"\n".join(rows) + "\n", encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = sc.main(["--repo", self.repo, "--split", str(path), "--max-parallel", str(max_parallel)])
        return code, buf.getvalue()

    def test_disjoint_slices_pass_and_print_waves(self):
        code, out = self.run_split([
            "| S1 | medium | src/a/** | - | t |",
            "| S2 | low | src/b/** | - | t |",
            "| S3 | high | src/c/** | S1 | t |",
        ])
        self.assertEqual(code, 0, out)
        self.assertIn("wave 0: S1(medium), S2(low)", out)
        self.assertIn("wave 1: S3(high)", out)

    def test_same_tier_slices_can_share_a_wave(self):
        code, out = self.run_split(["| S1 | medium | src/a/** | - | t |", "| S2 | medium | src/b/** | - | t |"])
        self.assertEqual(code, 0, out)
        self.assertIn("wave 0: S1(medium), S2(medium)", out)

    def test_overlapping_files_fail(self):
        code, out = self.run_split(["| S1 | medium | src/** | - | t |", "| S2 | low | src/b/** | - | t |"])
        self.assertEqual(code, 1)
        self.assertIn("overlap S1 & S2", out)

    def test_shared_file_with_two_owners_fails(self):
        code, out = self.run_split(["| S1 | medium | src/a/**, package.json | - | t |", "| S2 | low | src/b/**, package.json | - | t |"])
        self.assertEqual(code, 1)
        self.assertIn("shared-file S1 & S2", out)

    def test_globs_in_one_folder_that_never_meet_pass_cleanly(self):
        code, out = self.run_split(["| S1 | medium | src/a/*.tsx | - | t |", "| S2 | low | src/a/*.css | - | t |"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("overlap", out)

    def test_cycle_unknown_dep_tier_and_duplicates_fail(self):
        code, out = self.run_split([
            "| S1 | medium | src/a/** | S2 | t |",
            "| S2 | low | src/b/** | S1 | t |",
            "| S3 | huge | src/c/** | S9 | t |",
            "| S3 | low | - | - | t |",
        ])
        self.assertEqual(code, 1)
        for needle in ("dependency-cycle", "unknown-dependency S3 -> S9", "bad-tier S3", "duplicate-id S3", "no-files S3"):
            self.assertIn(needle, out)

    def test_wave_is_capped(self):
        code, out = self.run_split([f"| S{i} | low | src/{d}/** | - | t |" for i, d in enumerate("abc", 1)], max_parallel=2)
        self.assertEqual(code, 0, out)
        self.assertIn("wave 0: S1(low), S2(low)", out)
        self.assertIn("wave 1: S3(low)", out)

    def test_same_new_file_in_two_slices_fails(self):
        code, out = self.run_split(["| S1 | low | src/new.ts | - | t |", "| S2 | low | src/new.ts, src/b/** | - | t |"])
        self.assertEqual(code, 1, out)
        self.assertIn("same-glob S1 & S2", out)

    def test_new_file_inside_another_slices_glob_fails(self):
        for a, b in (("apps/web/**", "apps/web/src/new.ts"), ("packages/db/**", "packages/db/drizzle/0012.sql"),
                     ("packages/*/drizzle/**", "packages/db/drizzle/0012_x.sql"), ("**/*.sql", "db/migrations/0001.sql"),
                     ("newthing.ts", "src/newthing.ts")):
            with self.subTest(a=a, b=b):
                code, out = self.run_split([f"| S1 | low | {a} | - | t |", f"| S2 | low | {b} | - | t |"])
                self.assertEqual(code, 1, out)
                self.assertRegex(out, r"(overlap|shared-dir|same-glob) S1 & S2")

    def test_glob_inside_another_glob_fails(self):
        for a, b in (("packages/*/drizzle/**", "packages/db/drizzle/*.sql"), ("**/*.sql", "db/migrations/*.sql"),
                     ("src/**/*.ts", "src/a/*.ts"), ("**", "src/*.ts"), ("app/[id]/page.tsx", "app/[id]/*.tsx"),
                     # crossing globs: each is wider in a different place
                     ("*.test.ts", "src/a/*.ts"), ("**/*.test.ts", "src/a/**"), ("app/*/page.tsx", "app/dashboard/**"),
                     ("src/*/index.ts", "src/a/*"), ("src/*.ts", "src/a*"), ("*/db/migrations/*.sql", "apps/*/migrations/*.sql")):
            with self.subTest(a=a, b=b):
                code, out = self.run_split([f"| S1 | low | {a} | - | t |", f"| S2 | low | {b} | - | t |"])
                self.assertEqual(code, 1, out)
                self.assertRegex(out, r"(overlap|shared-dir|shared-file|same-glob) S1 & S2")

    def test_globs_that_never_meet_are_not_errors(self):
        for a, b in (("src/a/*.tsx", "src/a/*.css"), ("src/a/**", "src/ab/x.ts"), ("apps/web/**", "apps/webx/**"),
                     ("src/w/x.ts", "src/*/y.ts"), ("src/*", "src/a/x.ts"), ("apps/web/src/features/a/**", "apps/web/src/features/b/**"),
                     ("src/locales/**", "src/a/**"), ("src/a/*.test.ts", "src/b/*.ts")):
            with self.subTest(a=a, b=b):
                code, out = self.run_split([f"| S1 | low | {a} | - | t |", f"| S2 | low | {b} | - | t |"])
                self.assertEqual(code, 0, out)

    def test_multi_star_segments_are_exact(self):
        for a, b, meets in (("*.test.*", "src/a/index.ts", False), ("*.spec.*", "*.css", True),  # a.spec.css
                            ("*.spec.ts", "*.css", False), ("*.spec.*", "*.tsx.snap", True),  # a.spec.tsx.snap
                            ("src/*.stories.*", "src/a/*.ts", False),
                            ("src/*.config.*", "src/main.ts", False), ("*.test.*", "src/a/x.test.ts", True),
                            ("a*b*c", "abc", True), ("a?c", "abcd", False), ("*b*", "x", False)):
            with self.subTest(a=a, b=b):
                self.assertEqual(sc._globs_meet(sc._norm_glob(a), sc._norm_glob(b)), meets)

    def test_double_star_inside_a_segment_is_rejected(self):
        code, out = self.run_split(["| S1 | low | src/**.ts | - | t |", "| S2 | low | lib/** | - | t |"])
        self.assertEqual(code, 1, out)
        self.assertIn("bad-glob S1", out)

    def test_repeated_and_dot_slashes_count_as_the_same_glob(self):
        code, out = self.run_split(["| S1 | low | a//b.ts | - | t |", "| S2 | low | ./a/b.ts | - | t |"])
        self.assertEqual(code, 1, out)
        self.assertIn("same-glob S1 & S2", out)

    def test_two_slices_adding_to_one_migrations_folder_fail(self):
        code, out = self.run_split([
            "| S1 | medium | src/a/**, packages/db/drizzle/0012_a.sql | - | t |",
            "| S2 | medium | src/b/**, packages/db/drizzle/0013_b.sql | - | t |",
        ])
        self.assertEqual(code, 1, out)
        self.assertIn("shared-dir S1 & S2", out)

    def test_globs_leaving_the_repo_fail(self):
        code, out = self.run_split(["| S1 | low | ../other/** | - | t |", "| S2 | low | C:/x/** | - | t |"])
        self.assertEqual(code, 1, out)
        self.assertIn("bad-glob S1", out)
        self.assertIn("bad-glob S2", out)

    def test_bom_before_the_section_is_accepted(self):
        path = Path(self.repo, "split.md")
        path.write_text("\ufeff" + HEAD + "| S1 | low | src/a/** | - | t |\n", encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(sc.main(["--repo", self.repo, "--split", str(path)]), 0, buf.getvalue())

    def test_waves_are_filled_greedily(self):
        rows = [f"| S{i} | low | src/x{i}/** | - | t |" for i in range(1, 6)] + ["| S6 | low | src/x6/** | S1 | t |"]
        code, out = self.run_split(rows, max_parallel=4)
        self.assertEqual(code, 0, out)
        self.assertIn("wave 0: S1(low), S2(low), S3(low), S4(low)", out)
        self.assertIn("wave 1: S5(low), S6(low)", out)

    def test_missing_section_fails(self):
        path = Path(self.repo, "split.md")
        path.write_text("# nothing\n", encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(sc.main(["--repo", self.repo, "--split", str(path)]), 1)

    def api_split(self, rows):
        return self.run_split(rows, head=API_HEAD)

    def test_a_front_end_slice_after_the_slice_that_produces_the_evidence_passes(self):
        code, out = self.api_split(["| S1 | medium | src/c/** | - | t | produces AC1, AC3 |",
                                    "| S2 | low | src/a/** | - | t | - |",
                                    "| S3 | medium | src/b/** | S1 | t | needs AC1, AC3 |"])
        self.assertEqual(code, 0, out)
        self.assertIn("wave 0: S1(medium), S2(low)", out)
        self.assertIn("wave 1: S3(medium)", out)

    def test_a_front_end_slice_that_does_not_depend_on_the_api_slice_fails(self):
        code, out = self.api_split(["| S1 | medium | src/c/** | - | t | produces AC1 |", "| S2 | medium | src/b/** | - | t | needs AC1 |"])
        self.assertEqual(code, 1, out)
        self.assertIn("api-evidence-order S2: needs API evidence for AC1 but does not depend on S1", out)
        self.assertIn("later wave", out)

    def test_a_dependency_through_another_slice_counts(self):
        code, out = self.api_split(["| S1 | medium | src/c/** | - | t | produces AC1 |", "| S2 | low | src/a/** | S1 | t | - |",
                                    "| S3 | medium | src/b/** | S2 | t | needs AC1 |"])
        self.assertEqual(code, 0, out)
        self.assertIn("wave 2: S3(medium)", out)

    def test_the_acs_must_match_and_a_producer_must_exist(self):
        code, out = self.api_split(["| S1 | medium | src/c/** | - | t | produces AC2 |", "| S2 | medium | src/b/** | S1 | t | needs AC1, AC2 |"])
        self.assertEqual(code, 1, out)
        self.assertIn("api-evidence-order S2: needs API evidence for AC1 but no slice 'produces' it", out)
        self.assertNotIn("for AC2", out)
        code, out = self.api_split(["| S1 | medium | src/b/** | - | t | needs |"])
        self.assertEqual(code, 1, out)
        self.assertIn("api-evidence-order S1: needs API evidence for its API but no slice 'produces' it", out)

    def test_needs_without_acs_and_produces_without_acs_cover_everything(self):
        code, out = self.api_split(["| S1 | medium | src/c/** | - | t | produces |", "| S2 | medium | src/b/** | S1 | t | needs AC4 |",
                                    "| S3 | medium | src/a/** | S1 | t | needs |"])
        self.assertEqual(code, 0, out)

    def test_a_bad_api_cell_is_a_bad_split_and_the_column_is_optional(self):
        for cell in ("maybe AC1", "needs 1", "produces AC1; AC2", "needs AC1 AC2"):
            with self.subTest(cell=cell):
                code, out = self.api_split([f"| S1 | medium | src/c/** | - | t | {cell} |"])
                self.assertEqual(code, 1, out)
                self.assertIn("bad-split slice S1: api cell", out)
        slices = sc.parse_split(HEAD + "| S1 | low | src/a/** | - | t |\n")
        self.assertEqual(slices[0]["api"], None)
        slices = sc.parse_split(API_HEAD + "| S1 | low | src/a/** | - | t | Needs `AC2`, AC1 |\n")
        self.assertEqual(slices[0]["api"], {"kind": "needs", "acs": [1, 2]})

    def test_the_split_template_is_a_valid_api_first_split(self):
        text = (ROOT / "templates/split.md").read_text(encoding="utf-8")
        code, out = self.api_split([ln for ln in text.splitlines() if ln.startswith("| S")])
        self.assertEqual(code, 0, out)
        self.assertIn("wave 1: S3(medium)", out)


if __name__ == "__main__":
    unittest.main()
