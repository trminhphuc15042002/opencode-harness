from pathlib import Path
import json
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("apple-design", "emil-design-eng")


class VendoredLicenseTests(unittest.TestCase):
    def test_both_skills_carry_the_mit_licence(self):
        for name in SKILLS:
            path = ROOT / "skills" / name / "LICENSE"
            self.assertTrue(path.is_file(), str(path))
            text = path.read_text(encoding="utf-8")
            self.assertIn("MIT License", text, name)
            self.assertIn("Permission is hereby granted", text, name)

    def test_pin_file_records_licence_as_local_change_not_excluded(self):
        pin = json.loads((ROOT / "skills" / "emilkowalski-skills.upstream.json").read_text(encoding="utf-8"))
        self.assertTrue(any("LICENSE" in item for item in pin["localChanges"]))
        self.assertFalse(any("LICENSE" in item for item in pin["excluded"]))


if __name__ == "__main__":
    unittest.main()
