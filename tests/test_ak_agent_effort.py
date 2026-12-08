import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import ak_agent_effort as ae  # noqa: E402

LF = b"---\nname: planner\ndescription: d\nmodel: opus\ntools: Read\n---\n\nbody\neffort: high in body stays\n"
CRLF = LF.replace(b"\n", b"\r\n")


class EffortTest(unittest.TestCase):
    def test_round_trip_is_byte_exact(self):
        for original in (LF, CRLF):
            applied = ae.apply_bytes(original, "medium")
            self.assertIn(b"effort: medium", applied.split(b"---")[1])
            self.assertEqual(ae.strip_bytes(applied), original)

    def test_model_as_last_frontmatter_line(self):
        for original in (b"---\nname: x\ndescription: d\nmodel: haiku\n---\nbody\n", b"---\r\nname: x\r\nmodel: haiku\r\n---\r\nbody\r\n"):
            applied = ae.apply_bytes(original, "low")
            self.assertIn(b"effort: low", applied.split(b"---")[1])
            self.assertEqual(ae.strip_bytes(applied), original)

    def test_apply_is_idempotent_and_replaces(self):
        once = ae.apply_bytes(LF, "low")
        self.assertEqual(ae.apply_bytes(once, "low"), once)
        changed = ae.apply_bytes(once, "high")
        self.assertEqual(changed.count(b"\neffort: "), 2)  # one in frontmatter, one in the body
        self.assertEqual(ae.strip_bytes(changed), LF)

    def test_body_line_is_never_touched(self):
        self.assertEqual(ae.strip_bytes(LF), LF)

    def test_strip_apply_check_on_a_folder(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "planner.md"
            p.write_bytes(CRLF)
            self.assertEqual(ae.apply(Path(d)), 0)
            self.assertEqual(ae.check(Path(d)), 0)
            self.assertEqual(ae.strip(Path(d)), 0)
            self.assertEqual(p.read_bytes(), CRLF)
            self.assertEqual(ae.check(Path(d)), 1)

    def test_update_reapplies_even_when_ak_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "planner.md"
            p.write_bytes(ae.apply_bytes(LF, "medium"))
            fake = Path(d) / "fake_ak.py"
            fake.write_text("import sys, pathlib; t = pathlib.Path(sys.argv[1]).read_bytes(); sys.exit(0 if b'effort' not in t.split(b'---')[1] else 9)", encoding="utf-8")
            # the fake "ak" asserts the file was stripped while it ran
            import subprocess
            real_run = subprocess.run
            try:
                subprocess.run = lambda cmd, **kw: real_run([sys.executable, str(fake), str(p)])
                code = ae.update(Path(d), "ak", dry_run=False)
            finally:
                subprocess.run = real_run
            self.assertEqual(code, 0)
            self.assertIn(b"effort: medium", p.read_bytes())


if __name__ == "__main__":
    unittest.main()
