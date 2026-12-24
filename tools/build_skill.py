#!/usr/bin/env python3
"""Build the generic skill from an explicit file list using the standard library."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

PACKAGE = "project-memory-skill"
# Review additions here. Repository automation, private archives and arbitrary files
# must never be swept recursively into the release ZIP.
FILES = (
    "LICENSE",
    "README.md",
    "SKILL.md",
    "assets/examples/orbit-notes-current.json",
    "assets/examples/orbit-notes-entry.json",
    "assets/examples/orbit-notes-state.json",
    "assets/examples/orbit-notes-state-later.json",
    "assets/examples/orbit-notes-test-en.json",
    "assets/examples/orbit-notes-test.json",
    "assets/examples/window-focus-offline.log",
    "assets/templates/en/AGENTS.md",
    "assets/templates/en/Global/RULES.md",
    "assets/templates/en/INDEX.md",
    "assets/templates/en/Projects/CONTEXT.md",
    "assets/templates/en/Projects/DECISIONS.md",
    "assets/templates/en/Projects/ISSUES.md",
    "assets/templates/en/Projects/PROGRESS.md",
    "assets/templates/en/Projects/ROADMAP.md",
    "assets/templates/en/Projects/TESTING.md",
    "assets/templates/zh-CN/AGENTS.md",
    "assets/templates/zh-CN/Global/RULES.md",
    "assets/templates/zh-CN/INDEX.md",
    "assets/templates/zh-CN/Projects/CONTEXT.md",
    "assets/templates/zh-CN/Projects/DECISIONS.md",
    "assets/templates/zh-CN/Projects/ISSUES.md",
    "assets/templates/zh-CN/Projects/PROGRESS.md",
    "assets/templates/zh-CN/Projects/ROADMAP.md",
    "assets/templates/zh-CN/Projects/TESTING.md",
    "references/cli-en.md",
    "references/cli-zh-CN.md",
    "references/usage-en.md",
    "references/usage-zh-CN.md",
    "scripts/localization.py",
    "scripts/project_memory.py",
    "scripts/pm_flow.py",
    "tests/test_flow.py",
    "tests/test_archive_binding.py",
    "references/flow.md",
    "tests/test_recovery.py",
    "tests/test_state_compare.py",
    "tests/test_entries.py",
)
SEMVER = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?")
def version(root):
    front = (root / "SKILL.md").read_text(encoding="utf-8").split("---", 2)
    if len(front) != 3 or front[0].strip():
        raise ValueError("SKILL.md front matter is missing")
    found = re.findall(r"^  version: ['\"]?([^'\"\s]+)['\"]?\s*$", front[1], re.M)
    if len(found) != 1 or not SEMVER.fullmatch(found[0]):
        raise ValueError("SKILL.md must contain one valid metadata version")
    return found[0]

def checked_sources(root):
    for rel in FILES:
        path = root / rel
        if any(p.is_symlink() for p in (path, *path.parents) if p != root.parent and p.is_relative_to(root)):
            raise ValueError("Linked package path: " + rel)
        if not path.is_file():
            raise ValueError("Missing package file: " + rel)
    # Detect newly added skill source/document/example files instead of silently omitting them.
    for dirname in ("assets", "references", "scripts", "tests"):
        for path in (root / dirname).rglob("*"):
            rel = path.relative_to(root)
            if "__pycache__" in rel.parts or path.suffix in {".pyc", ".pyo"}:
                continue
            if path.is_symlink() or (path.is_file() and rel.as_posix() not in FILES):
                raise ValueError("Unreviewed package path (update FILES explicitly): " + rel.as_posix())

def zip_skill(root, target):
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in sorted(FILES):
            info = zipfile.ZipInfo(f"{PACKAGE}/{rel}", (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, (root / rel).read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)

def build(root, output, expected_tag):
    checked_sources(root)
    ver = version(root)
    if expected_tag and expected_tag != "v" + ver:
        raise ValueError(f"Tag/version mismatch: {expected_tag!r} != v{ver}")
    if os.environ.get("GITHUB_REF_TYPE") == "tag":
        tag = os.environ.get("GITHUB_REF_NAME")
        if tag != "v" + ver:
            raise ValueError(f"Tag/version mismatch: {tag!r} != v{ver}")
    name = f"Project_Memory_Skill_v{ver}.zip"
    archive, checksum = output / name, output / (name + ".sha256")
    if archive.exists() or checksum.exists():
        raise ValueError("Output exists; choose a new output directory")
    with tempfile.TemporaryDirectory(prefix="project-memory-build-") as tmp:
        stage = Path(tmp)
        candidate = stage / name
        zip_skill(root, candidate)
        # Validate exact names/CRC and run the trusted packaged regression entry point.
        with zipfile.ZipFile(candidate) as z:
            if z.testzip() is not None or set(z.namelist()) != {f"{PACKAGE}/{rel}" for rel in FILES}:
                raise ValueError("Archive validation failed")
            z.extractall(stage / "extract")
        extracted = stage / "extract" / PACKAGE
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                       cwd=extracted, check=True, timeout=180)
        digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
        output.mkdir(parents=True, exist_ok=True)
        # Exclusive creation: never overwrite an existing artifact.
        with archive.open("xb") as out, candidate.open("rb") as inp:
            shutil.copyfileobj(inp, out)
        try:
            with checksum.open("x", encoding="ascii", newline="\n") as out:
                out.write(f"{digest}  {name}\n")
        except Exception:
            archive.unlink()
            raise
        print(f"{name}: {digest}")
        print(f"Packaged {len(FILES)} reviewed files.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("dist"))
    parser.add_argument("--expected-tag", help="Optional v-prefixed tag/version check for local builds")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        build(root, args.output_dir.resolve(), args.expected_tag)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Build failed: {exc}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
