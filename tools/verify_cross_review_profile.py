#!/usr/bin/env python3
"""Verify the effective runtime contract of the local cross-review profile."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CLI = {"terminal", "file", "skills", "todo", "clarify"}
EXPECTED_NON_CLI = {"todo"}


def parse_enabled_toolsets(output: str) -> set[str]:
    return set(re.findall(r"\benabled\s+([a-z0-9_]+)\b", output))


def validate_effective_matrix(matrix: dict[str, set[str]]) -> list[str]:
    errors: list[str] = []
    if "cli" not in matrix:
        errors.append("missing cli platform")
    elif matrix["cli"] != EXPECTED_CLI:
        errors.append(
            f"cli enabled={sorted(matrix['cli'])}; expected={sorted(EXPECTED_CLI)}"
        )
    for platform, enabled in sorted(matrix.items()):
        if platform == "cli":
            continue
        if enabled != EXPECTED_NON_CLI:
            errors.append(
                f"{platform} enabled={sorted(enabled)}; expected={sorted(EXPECTED_NON_CLI)}"
            )
    return errors


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hermes_executable() -> str:
    executable = shutil.which("hermes")
    if not executable:
        raise RuntimeError("hermes executable not found on PATH")
    return executable


def run_hermes(executable: str, *args: str) -> str:
    environment = os.environ.copy()
    environment.setdefault("NO_COLOR", "1")
    completed = subprocess.run(
        [executable, *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=environment,
    )
    output = completed.stdout + completed.stderr
    if completed.returncode:
        raise RuntimeError(
            f"hermes {' '.join(args)} failed with {completed.returncode}:\n{output}"
        )
    return output


def runtime_platforms() -> list[str]:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", ""))
    source_root = local_app_data / "hermes" / "hermes-agent"
    if not source_root.is_dir():
        raise RuntimeError(f"Hermes source root not found: {source_root}")
    sys.path.insert(0, str(source_root))
    try:
        from hermes_cli.tools_config import PLATFORMS
    finally:
        sys.path.pop(0)
    platforms = list(PLATFORMS)
    if "cli" not in platforms:
        raise RuntimeError("installed Hermes runtime does not expose cli platform")
    return platforms


def is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def verify(profile: str, source_skill: Path) -> tuple[list[str], dict[str, set[str]]]:
    errors: list[str] = []
    executable = hermes_executable()
    platforms = runtime_platforms()
    matrix: dict[str, set[str]] = {}

    for platform in platforms:
        output = run_hermes(
            executable, "-p", profile, "tools", "list", "--platform", platform
        )
        matrix[platform] = parse_enabled_toolsets(output)
    errors.extend(validate_effective_matrix(matrix))

    profile_output = run_hermes(executable, "profile", "show", profile)
    if "gpt-5.6-sol (openai-codex)" not in profile_output:
        errors.append("profile model/provider is not gpt-5.6-sol (openai-codex)")

    skills_output = run_hermes(
        executable, "-p", profile, "skills", "list", "--enabled-only"
    )
    if "cross-pr-review" not in skills_output or "1 enabled shown" not in skills_output:
        errors.append("cross-pr-review is not the only enabled profile skill")

    mcp_output = run_hermes(executable, "-p", profile, "mcp", "list")
    if "No MCP servers configured" not in mcp_output:
        errors.append("profile has an MCP server configured")

    local_app_data = Path(os.environ.get("LOCALAPPDATA", ""))
    profile_root = local_app_data / "hermes" / "profiles" / profile
    runtime_skill = profile_root / "skills" / "cross-pr-review" / "SKILL.md"
    if not source_skill.is_file():
        errors.append(f"source skill missing: {source_skill}")
    if not runtime_skill.is_file():
        errors.append(f"runtime skill missing: {runtime_skill}")
    if source_skill.is_file() and runtime_skill.is_file():
        if sha256(source_skill) != sha256(runtime_skill):
            errors.append("runtime skill SHA-256 differs from source candidate")
        if runtime_skill.is_symlink() or not is_within(runtime_skill, profile_root):
            errors.append("runtime skill is a symlink/junction outside the profile")

    return errors, matrix


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", default="cross-review")
    parser.add_argument(
        "--source-skill",
        type=Path,
        default=ROOT / "skills" / "cross-pr-review" / "SKILL.md",
    )
    args = parser.parse_args(argv)

    try:
        errors, matrix = verify(args.profile, args.source_skill.resolve())
        executable = hermes_executable()
        version = run_hermes(executable, "--version").strip()
    except Exception as exc:
        print(f"CROSS_REVIEW_PROFILE_INVALID\n- {exc}")
        return 1

    print(f"HERMES_VERSION={version}")
    print(f"PLATFORMS={','.join(matrix)}")
    for platform, enabled in matrix.items():
        print(f"EFFECTIVE[{platform}]={','.join(sorted(enabled))}")
    if errors:
        print("CROSS_REVIEW_PROFILE_INVALID")
        for error in errors:
            print(f"- {error}")
        return 1
    print("CROSS_REVIEW_PROFILE_VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
