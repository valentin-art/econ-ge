#!/usr/bin/env python3
"""Pyright (the engine of Pylance) on the changed Python files given as arguments.

Fails only on errors HEAD does not have: the repository had 110 when this was added.
"""

import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

PYRIGHT = "pyright==1.1.414"
CHECKED = ("src/", "tests/")


def pyright(root: Path, files: list[str], python: Path) -> list[dict]:
    """The errors of `files`, each with its path relative to `root`."""
    run = subprocess.run(
        ["uvx", PYRIGHT, "--pythonpath", str(python), "--outputjson", *files],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if run.returncode not in (0, 1):  # 1: errors found
        raise SystemExit(f"pyright did not run: {run.stderr or run.stdout}")
    return [
        found | {"path": os.path.relpath(found["file"], root)}
        for found in json.loads(run.stdout)["generalDiagnostics"]
        if found["severity"] == "error"
    ]


def key(error: dict, root: Path) -> tuple[str, str, str]:
    """An error without its line, which moves with every edit above it."""
    message = error["message"].replace(str(root), "")
    return error["path"], error.get("rule", ""), message


def new_errors(now: list[dict], root: Path, before: Counter) -> list[dict]:
    left = Counter(before)
    result = []
    for error in now:
        if left[key(error, root)] > 0:
            left[key(error, root)] -= 1
        else:
            result.append(error)
    return result


def errors_at_head(root: Path, files: list[str], python: Path) -> Counter:
    listed = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", "HEAD", "--", *files],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    if not listed:
        return Counter()
    with tempfile.TemporaryDirectory() as name:
        old = Path(name).resolve()
        archive = subprocess.run(
            ["git", "archive", "HEAD", *CHECKED], cwd=root, stdout=-1, check=True
        )
        subprocess.run(["tar", "-x", "-C", old], input=archive.stdout, check=True)
        return Counter(key(error, old) for error in pyright(old, listed, python))


def main(files: list[str]) -> int:
    files = [f for f in files if f.endswith(".py") and f.startswith(CHECKED)]
    if not files:
        print("no Python file in src/ or tests/ changed")
        return 0
    root = Path.cwd().resolve()
    python = root / ".venv" / "bin" / "python"
    now = pyright(root, files, python)
    new = new_errors(now, root, errors_at_head(root, files, python)) if now else []
    for error in new:
        line = error["range"]["start"]["line"] + 1
        print(f"{error['path']}:{line}: {error['message']} [{error.get('rule', '')}]")
    print(f"{len(new)} new type errors, {len(now) - len(new)} that HEAD has too")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
