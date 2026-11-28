import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
DOCS = ("OPENCODE-SETUP.md", "REINSTALL-SETUP.md")
LIST = re.compile(r"<!-- skills:list:start -->(.*?)<!-- skills:list:end -->", re.S)
SPAN = re.compile(r"`([^`" + chr(10) + r"]+)`")
SKILL_PATH = re.compile(r"skills[\\/]([A-Za-z0-9_.-]+(?:[\\/][A-Za-z0-9_.-]+)*)")


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def skill_dirs():
    return {p.name for p in SKILLS.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()}


def documented_skills():
    match = LIST.search(read("OPENCODE-SETUP.md"))
    if not match:
        raise AssertionError("OPENCODE-SETUP.md has no skills:list markers")
    return set(re.findall(r"`([^`]+)`", match.group(1)))


class SetupDocsTests(unittest.TestCase):
    def test_every_skill_with_a_skill_md_is_listed(self):
        self.assertEqual(sorted(skill_dirs() - documented_skills()), [], "skill dirs missing from OPENCODE-SETUP.md")

    def test_listed_skills_exist(self):
        self.assertEqual(sorted(documented_skills() - skill_dirs()), [], "OPENCODE-SETUP.md lists skills that are not in skills/")

    def test_skill_paths_in_docs_exist(self):
        for doc in DOCS:
            for span in SPAN.findall(read(doc)):
                if span.startswith(("~", ".")):
                    continue
                for raw in SKILL_PATH.findall(span):
                    path = raw.rstrip(".").replace("\\", "/")
                    self.assertTrue((SKILLS / path).exists(), f"{doc}: skills/{path} does not exist")

    def test_external_skills_are_documented(self):
        data = json.loads((SKILLS / "external-skills.json").read_text(encoding="utf-8"))
        text = read("OPENCODE-SETUP.md")
        for provider in data.values():
            for name in provider["skills"]:
                self.assertIn(f"`{name}`", text, name)

    def test_installer_does_not_clone_skills(self):
        script = (ROOT / "tools" / "install-opencode.ps1").read_text(encoding="utf-8")
        self.assertNotIn("git clone", script)
        self.assertNotIn("skills\\ponytail", script)


if __name__ == "__main__":
    unittest.main()
