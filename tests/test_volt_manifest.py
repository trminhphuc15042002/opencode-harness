import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOLT = ROOT / "skills" / "volt"
MANIFEST = ROOT / "skills" / "volt.upstream.json"
SCAN = ROOT / "skills" / "volt.scan.md"
SCRIPT = VOLT / "download-all.ps1"
BRANCH = re.compile(r"(?<![\w-])(main|master|canary|develop|trunk|HEAD)(?![\w-])", re.I)


def pack_hash(directory):
    # Same algorithm as Get-PackHash in skills/volt/download-all.ps1.
    digest = hashlib.sha256()
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        rel = path.relative_to(directory).as_posix()
        data = path.read_bytes().replace(b"\r\n", b"\n")
        digest.update(rel.encode() + b"\0" + hashlib.sha256(data).hexdigest().encode() + b"\n")
    return digest.hexdigest()


def vendored_packs():
    return {p.name for p in VOLT.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()}


class VoltManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        cls.packs = cls.manifest["packs"]

    def test_every_vendored_pack_has_an_entry_and_back(self):
        self.assertEqual(sorted(vendored_packs() ^ set(self.packs)), [])

    def test_revision_is_a_full_sha_or_the_pack_is_unresolved(self):
        for name, pack in self.packs.items():
            self.assertIn(pack["status"], ("pinned", "unresolved"), name)
            if pack["status"] == "pinned":
                self.assertRegex(pack["revision"], r"^[0-9a-f]{40}$", name)
                self.assertTrue(pack["license"], f"{name}: pinned pack without a licence")
            else:
                self.assertIsNone(pack["revision"], name)
                self.assertTrue(pack.get("reason"), f"{name}: unresolved without a reason")

    def test_entries_name_a_repository_and_the_files_on_disk(self):
        for name, pack in self.packs.items():
            self.assertRegex(pack["repository"], r"^https://github\.com/[\w.-]+/[\w.-]+$", name)
            self.assertTrue(pack["path"] and not pack["path"].startswith("/"), name)
            on_disk = sorted(p.relative_to(VOLT / name).as_posix() for p in (VOLT / name).rglob("*") if p.is_file())
            self.assertEqual(pack["files"], on_disk, name)

    def test_content_hashes_match_the_repo(self):
        for name, pack in self.packs.items():
            self.assertRegex(pack["contentHash"], r"^[0-9a-f]{64}$", name)
            self.assertEqual(pack_hash(VOLT / name), pack["contentHash"], f"{name}: content changed, update skills/volt.upstream.json and rescan")

    def test_download_script_fetches_pins_not_branches(self):
        text = SCRIPT.read_text(encoding="utf-8")
        found = BRANCH.search(text)
        self.assertIsNone(found, found and found.group(0))
        self.assertIn("volt.upstream.json", text)
        self.assertRegex(text, r"\$got\s+-ne\s+\$pack\.contentHash")
        self.assertIn("hash mismatch", text)
        self.assertIn("raw.githubusercontent.com/$slug/$($pack.revision)/", text)

    def test_every_pack_has_a_scan_row(self):
        scan = SCAN.read_text(encoding="utf-8")
        for name in self.packs:
            self.assertRegex(scan, rf"(?m)^\| {re.escape(name)} \|", name)


if __name__ == "__main__":
    unittest.main()
