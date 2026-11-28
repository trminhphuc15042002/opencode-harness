import importlib.util
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TOKEN = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
SPAN = re.compile(r"`([^`\n]+)`")
SKILLS_MARK = re.compile(r"Skills\s?[:(]")

STOP_WORDS = {
    "mermaid": "diagram format, not a skill",
    "import-mermaid": "a `diagram-design` command",
    "tdd": "card name",
    "debug": "card name",
    "contract": "card name",
    "mutation": "card name",
    "side": "ticket label",
    "integrate": "ticket label",
    "ping": "Figwright tool",
    "auto": "value of Cards:",
}


def reserved_skills():
    spec = importlib.util.spec_from_file_location("sync_claude_code", ROOT / "tools" / "sync_claude_code.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {name.lower() for name in module.RESERVED_SKILLS}


def tracked_skill_files(root):
    result = subprocess.run(
        ["git", "ls-files", "skills"], cwd=root, capture_output=True, text=True, encoding="utf-8", check=True
    )
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def frontmatter_name(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            return None
        match = re.match(r"name:\s*(\S+)\s*$", line)
        if match:
            return match.group(1).strip("'\"")
    return None


def external_names(root):
    path = root / "skills" / "external-skills.json"
    if not path.is_file():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    names = set()
    for entry in data.values():
        runtimes = entry.get("runtimes")
        if entry.get("provider") and isinstance(runtimes, dict) and "installed" in runtimes.values():
            names.update(entry.get("skills", []))
    return names


def external_collisions(root):
    path = root / "skills" / "external-skills.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    listed = {name for entry in data.values() for name in entry.get("skills", [])}
    return sorted(name for name in listed if (root / "skills" / name).is_dir())


def skill_tokens(text):
    found = []
    in_skills = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            in_skills = line.startswith("## Skills")
        if not (in_skills or SKILLS_MARK.search(line)):
            continue
        for span in SPAN.findall(line):
            if TOKEN.match(span) and span not in STOP_WORDS:
                found.append((number, span))
    return found


def resolves(name, root, tracked, reserved, external):
    if name in external:
        return True
    skill_file = root / "skills" / name / "SKILL.md"
    if not skill_file.is_file() or name.lower() in reserved:
        return False
    if tracked is not None and f"skills/{name}/SKILL.md" not in tracked:
        return False
    return frontmatter_name(skill_file) == name


def dangling(root, prompts, tracked=None):
    reserved = reserved_skills()
    external = external_names(root)
    return [
        f"agents/{prompt.name}:{number} {name}"
        for prompt in prompts
        for number, name in skill_tokens(prompt.read_text(encoding="utf-8"))
        if not resolves(name, root, tracked, reserved, external)
    ]


class SkillReferenceTests(unittest.TestCase):
    def test_every_skill_named_in_agent_prompts_resolves(self):
        prompts = sorted((ROOT / "agents").glob("*.md"))
        self.assertEqual([], dangling(ROOT, prompts, tracked_skill_files(ROOT)))

    def test_external_names_do_not_collide_with_skill_folders(self):
        self.assertEqual([], external_collisions(ROOT))

    def test_external_name_that_is_also_a_folder_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "skills" / "dup").mkdir(parents=True)
            (root / "skills" / "external-skills.json").write_text(
                json.dumps({"p": {"provider": "pkg", "runtimes": {"opencode": "installed"}, "skills": ["dup", "only-external"]}}),
                encoding="utf-8",
            )
            self.assertEqual(["dup"], external_collisions(root))

    def test_untracked_skill_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents").mkdir()
            (root / "skills" / "real").mkdir(parents=True)
            (root / "skills" / "real" / "SKILL.md").write_text("---\nname: real\n---\n", encoding="utf-8")
            prompt = root / "agents" / "x.md"
            prompt.write_text("## Skills\n- `real`\n", encoding="utf-8")
            self.assertEqual(["agents/x.md:2 real"], dangling(root, [prompt], tracked=set()))
            self.assertEqual([], dangling(root, [prompt], tracked={"skills/real/SKILL.md"}))

    def test_missing_name_is_reported_with_file_and_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents").mkdir()
            (root / "skills" / "real").mkdir(parents=True)
            (root / "skills" / "real" / "SKILL.md").write_text("---\nname: real\n---\n", encoding="utf-8")
            prompt = root / "agents" / "x.md"
            prompt.write_text("intro\n## Skills (max 2)\n- `real`, `no-such-skill`\n## Other\n`also-missing`\n", encoding="utf-8")
            self.assertEqual(["agents/x.md:3 no-such-skill"], dangling(root, [prompt]))

    def test_inline_skills_marker_is_scanned_outside_a_skills_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents").mkdir()
            (root / "skills").mkdir()
            prompt = root / "agents" / "x.md"
            prompt.write_text("Skills: `gone-one`\nplain `not-scanned`\n", encoding="utf-8")
            self.assertEqual(["agents/x.md:1 gone-one"], dangling(root, [prompt]))

    def test_nested_only_skill_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents").mkdir()
            (root / "skills" / "pack" / "x").mkdir(parents=True)
            (root / "skills" / "pack" / "x" / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
            prompt = root / "agents" / "x.md"
            prompt.write_text("## Skills\n- `x`\n", encoding="utf-8")
            self.assertEqual(["agents/x.md:2 x"], dangling(root, [prompt]))

    def test_frontmatter_name_must_match_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents").mkdir()
            (root / "skills" / "a").mkdir(parents=True)
            (root / "skills" / "a" / "SKILL.md").write_text("---\nname: b\n---\n", encoding="utf-8")
            prompt = root / "agents" / "x.md"
            prompt.write_text("## Skills\n- `a`\n", encoding="utf-8")
            self.assertEqual(["agents/x.md:2 a"], dangling(root, [prompt]))

    def test_reserved_skill_name_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents").mkdir()
            (root / "skills" / "synced").mkdir(parents=True)
            (root / "skills" / "synced" / "SKILL.md").write_text("---\nname: synced\n---\n", encoding="utf-8")
            prompt = root / "agents" / "x.md"
            prompt.write_text("## Skills\n- `synced`\n", encoding="utf-8")
            self.assertEqual(["agents/x.md:2 synced"], dangling(root, [prompt]))

    def test_external_entry_resolves_only_with_provider_and_runtimes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents").mkdir()
            (root / "skills").mkdir()
            prompt = root / "agents" / "x.md"
            prompt.write_text("## Skills\n- `ext-skill`\n", encoding="utf-8")
            manifest = root / "skills" / "external-skills.json"
            manifest.write_text(json.dumps({"p": {"skills": ["ext-skill"]}}), encoding="utf-8")
            self.assertEqual(["agents/x.md:2 ext-skill"], dangling(root, [prompt]))
            manifest.write_text(
                json.dumps({"p": {"provider": "pkg", "runtimes": {"opencode": "installed"}, "skills": ["ext-skill"]}}),
                encoding="utf-8",
            )
            self.assertEqual([], dangling(root, [prompt]))
            manifest.write_text(
                json.dumps({"p": {"provider": "pkg", "runtimes": {"opencode": "not installed"}, "skills": ["ext-skill"]}}),
                encoding="utf-8",
            )
            self.assertEqual(["agents/x.md:2 ext-skill"], dangling(root, [prompt]))
            manifest.write_text(
                json.dumps({"p": {"provider": "pkg", "runtimes": {"opencode": "not installed", "claude-code": "installed"}, "skills": ["ext-skill"]}}),
                encoding="utf-8",
            )
            self.assertEqual([], dangling(root, [prompt]))


if __name__ == "__main__":
    unittest.main()
