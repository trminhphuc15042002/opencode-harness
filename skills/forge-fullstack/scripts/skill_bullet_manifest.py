"""Bullet manifest for slimming a skill into references/ (pass/fail, no eyeballing).

usage: python skill_bullet_manifest.py <repo> <base-sha> [skill-dir=skills/forge-fullstack]

Reads the base blobs with `git show <base>:path` and the current files from the working tree,
then prints: SKILL.md size (UTF-8, LF-normalised), titles LOST, titles DUPLICATED, titles whose
body CHANGED, and SKILL.md bullets not shaped `- **Title:** `. Compare each set with the step's
brief (LOST == its drop list, DUPLICATED empty, CHANGED == its trim/pointer list).
"""
import glob
import hashlib
import os
import re
import subprocess
import sys

repo, base = sys.argv[1], sys.argv[2]
D = sys.argv[3] if len(sys.argv) > 3 else "skills/forge-fullstack"


def norm(s):
    return re.sub(r"\s+", " ", s.replace("\r", "")).strip()


def bullets(text):
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):
        m = re.match(r"- \*\*(.+?)\*\*", line)
        if m:
            title = m.group(1).strip().rstrip(":").strip()
            out.append((title, hashlib.sha1(norm(line).encode()).hexdigest()[:10], line))
    return out


def git(*a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True)


def show(path):
    r = git("show", f"{base}:{path}")
    return r.stdout.decode("utf-8") if r.returncode == 0 else ""


base_files = {"SKILL.md"} | set(
    re.findall(r"references/[A-Za-z0-9_.-]+\.md", git("ls-tree", "-r", "--name-only", base, D).stdout.decode())
)
cur_files = ["SKILL.md"] + sorted("references/" + os.path.basename(f) for f in glob.glob(f"{repo}/{D}/references/*.md"))
bb, cb = {}, {}
for f in sorted(base_files):
    for t, h, _ in bullets(show(f"{D}/{f}")):
        bb.setdefault(t, []).append((f, h))
for f in cur_files:
    p = f"{repo}/{D}/{f}"
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for t, h, line in bullets(fh.read()):
                cb.setdefault(t, []).append((f, h, line))
with open(f"{repo}/{D}/SKILL.md", encoding="utf-8") as fh:
    skill = fh.read()
print("SKILL.md bytes (utf8, LF-normalised):", len(skill.replace("\r\n", "\n").encode("utf-8")))
print("LOST titles:", sorted(t for t in bb if t not in cb))
print("DUPLICATED titles (must be empty):", sorted(t for t in cb if len(cb[t]) > max(1, len(bb.get(t, [])))))
print("BODY CHANGED titles:", sorted(t for t in cb if t in bb and {h for _, h in bb[t]} != {h for _, h, _ in cb[t]}))
print("SKILL.md bullets not `- **Title:** ` (must be empty):",
      sorted(t for t, v in cb.items() if any(f == "SKILL.md" and not re.match(r"- \*\*[^*]+:\*\* ", l) for f, _, l in v)))
print("bullet counts base/current:", sum(len(v) for v in bb.values()), sum(len(v) for v in cb.values()))
