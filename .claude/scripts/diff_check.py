#!/usr/bin/env python3
"""Size of the uncommitted change and whether it touches protected files.

Used by gate.sh and by the developer agent. Exits 1 only for protected files:
an oversized change is the orchestrator's decision, not a failed check. Watched
files are methodology and data contracts: a change to one is listed, not red,
and the orchestrator checks that the ticket names it.
"""

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# The documents, dependencies, the agents' own setup, secrets, the dbt project
# wiring (D-8) and the legacy Stata reference.
PROTECTED = re.compile(
    r"^(?:ARCHITECTURE\.md|DECISIONS\.md|QUESTIONS\.md|TICKETS\.md|BACKLOG\.md"
    r"|implementation-plan\.md|audit-plan\.md|README\.md|CLAUDE\.md"
    r"|docs/.*|\.claude/.*|pyproject\.toml|uv\.lock|\.python-version"
    r"|secrets\.enc\.env|\.sops\.yaml|\.env.*|\.pre-commit-config\.yaml"
    r"|\.secrets\.baseline|dbt/profiles\.yml|dbt/dbt_project\.yml|aa_clean/.*)$"
)
# Methodology (D-6) and data contracts: a ticket names each one it changes.
WATCHED = re.compile(
    r"^(?:config/(?:cleaning|gold|models|parsing)/.*|src/config/sources\.py|src/schemas/.*)$"
)
TESTS = re.compile(r"^tests/")
DOCS = re.compile(r"\.md$")
DEFAULT_LIMITS = {"MAX_SRC_LINES": 400, "MAX_FILES": 15}


@dataclass(frozen=True)
class Report:
    src_lines: int
    files: int
    protected: list[str]
    over: bool
    watched: list[str]


def is_protected(path: str) -> bool:
    return PROTECTED.match(path) is not None


def is_counted_file(path: str) -> bool:
    return not (DOCS.search(path) or is_protected(path))


def is_source(path: str) -> bool:
    return is_counted_file(path) and not TESTS.search(path)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout


def _text_lines(path: Path) -> int:
    try:
        return len(path.read_text(encoding="utf-8").splitlines())
    except (OSError, UnicodeDecodeError):
        return 0  # gone or binary: not a line of code


def changes(root: Path) -> dict[str, int]:
    """Changed lines per file relative to HEAD, untracked files included."""
    result: dict[str, int] = {}
    for line in _git(root, "diff", "HEAD", "--numstat", "--no-renames").splitlines():
        added, deleted, path = line.split("\t", 2)
        binary = added == "-"
        result[path] = 0 if binary else int(added) + int(deleted)
    for path in _git(root, "ls-files", "-o", "--exclude-standard").splitlines():
        result[path] = _text_lines(root / path)
    return result


def check(changed: dict[str, int], limits: dict[str, int]) -> Report:
    src_lines = sum(lines for path, lines in changed.items() if is_source(path))
    files = sum(is_counted_file(path) for path in changed)
    over = src_lines > limits["MAX_SRC_LINES"] or files > limits["MAX_FILES"]
    protected = sorted(path for path in changed if is_protected(path))
    watched = sorted(path for path in changed if WATCHED.match(path))
    return Report(src_lines, files, protected, over, watched)


def load_limits(root: Path) -> dict[str, int]:
    limits = dict(DEFAULT_LIMITS)
    config = root / ".claude" / "run-phase.env"
    if config.exists():
        for line in config.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("#")[0].partition("=")
            if key.strip() in limits:
                limits[key.strip()] = int(value)
    return limits


def main() -> int:
    root = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    limits = load_limits(root)
    report = check(changes(root), limits)
    print(f"src lines: {report.src_lines} / {limits['MAX_SRC_LINES']}")
    print(f"files: {report.files} / {limits['MAX_FILES']}")
    print(f"size: {'OVER' if report.over else 'ok'}")
    print(f"protected: {', '.join(report.protected) or 'none'}")
    if report.watched:
        print(
            f"watched (methodology/contract, the ticket must name it): {', '.join(report.watched)}"
        )
    return 1 if report.protected else 0


if __name__ == "__main__":
    sys.exit(main())
