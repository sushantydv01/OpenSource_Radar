#!/usr/bin/env python3
"""Lightweight repository secret scanner for local & CI pre-commit verification."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GitHub Classic PAT", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("GitHub Fine-Grained PAT", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private Key Block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

SKIP_FILES = {
    "scripts/check_secrets.py",
}


def get_tracked_files() -> list[Path]:
    git_bin = shutil.which("git")
    if git_bin is None:
        raise RuntimeError("git executable not found on PATH")
    out = subprocess.check_output([git_bin, "ls-files"], text=True)  # noqa: S603
    return [Path(line) for line in out.splitlines() if line.strip()]


def main() -> int:
    findings: list[str] = []
    for path in get_tracked_files():
        rel = path.as_posix()
        if rel in SKIP_FILES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(f"{rel}:{lineno}: matched {label}")

    if findings:
        print("Secret scan FAILED:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print("Secret scan passed (0 matches across tracked files).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
