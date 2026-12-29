#!/usr/bin/env python3
"""PreToolUse hook: what an agent role may not do. `guard.py <role>`.

Denies through the hook's JSON answer. Anything unexpected exits 2, which also
blocks the call: a broken guard must not open the door, and any other exit code
lets the call through. A shell command can still write a protected file
(`sed -i`), so gate.sh checks the result as well.
"""

import json
import os
import re
import sys
from pathlib import Path

DEVELOPER_BASH = (
    (
        re.compile(
            r"\bgit\b(?:\s+-{1,2}\S+(?:\s+[^-\s]\S*)?)*\s+"
            r"(?:commit|push|pull|reset|checkout|switch|stash|rebase|merge|cherry-pick"
            r"|clean|restore|add|rm|mv|tag|branch)\b"
        ),
        "git state belongs to the orchestrator: return your work instead",
    ),
    (
        re.compile(r"\buv\s+(?:add|remove|lock|sync|pip)\b|\bpip3?\s+install\b"),
        "a new dependency is a stop trigger: return status BLOCKED",
    ),
    (
        re.compile(r"\bsops\b|secrets\.enc\.env|\bdirenv\b"),
        "secrets are out of reach for agents: return status BLOCKED",
    ),
    (
        re.compile(
            r"\bdocker\b|\bdagster\b|\bdbt\s+(?:run|build|seed|snapshot)\b"
            r"|\bpython3?\s+(?:-\S+\s+)*(?:-m\s+src\.(?:jobs|pipelines)\b"
            r"|src/(?:jobs|pipelines)/)|\bscripts/run_\w+\.sh\b"
        ),
        "jobs, the warehouse and the APIs (network, quota, real data) are not for"
        " agents: test on synthetic data, or return status BLOCKED",
    ),
    (
        re.compile(r"/mnt/p(?![\w-])"),
        "the PSID container is closed to agents (D-134): use synthetic data",
    ),
)
REVIEWER_BASH = re.compile(r"^\s*git\s+(?:show|diff|log|status)(?:\s|$)")
SHELL_CONTROL = re.compile(r"[;&|<>`\n]|\$\(")


def _deny(reason: str) -> None:
    answer = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
    print(json.dumps(answer))


def _project_path(event: dict, raw: str) -> str | None:
    """`raw` relative to the project, None when it lies outside."""
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event["cwd"]
    full = os.path.normpath(os.path.join(root, raw))
    relative = os.path.relpath(full, os.path.normpath(root))
    return None if relative.startswith("..") else relative


def developer_denial(event: dict) -> str | None:
    # Here, inside main's handler: an import error must block too.
    sys.path.insert(0, str(Path(__file__).parent))
    from diff_check import is_protected

    tool, tool_input = event["tool_name"], event["tool_input"]
    if tool == "Bash":
        for pattern, reason in DEVELOPER_BASH:
            if pattern.search(tool_input["command"]):
                return reason
        return None
    if tool in ("Edit", "Write", "NotebookEdit"):
        raw = tool_input.get("file_path") or tool_input["notebook_path"]
        path = _project_path(event, raw)
        if path is None:
            return f"{raw} is outside the project"
        if is_protected(path):
            return f"{path} is protected: return status BLOCKED with what must change"
    return None


def test_writer_denial(event: dict) -> str | None:
    """The developer's limits, and files only under `tests/`."""
    denial = developer_denial(event)
    if denial is not None or event["tool_name"] not in (
        "Edit",
        "Write",
        "NotebookEdit",
    ):
        return denial
    raw = event["tool_input"].get("file_path") or event["tool_input"]["notebook_path"]
    path = _project_path(event, raw)
    if path is None or not path.startswith("tests" + os.sep):
        return f"{raw}: the test writer changes only files under tests/"
    return None


def reviewer_denial(event: dict) -> str | None:
    if event["tool_name"] != "Bash":
        return None
    command = event["tool_input"]["command"]
    if not REVIEWER_BASH.match(command):
        return "the reviewer runs only git show, diff, log and status"
    if SHELL_CONTROL.search(command) or "--output" in command:
        return "the reviewer runs one read-only git command, without shell operators"
    return None


ROLES = {
    "developer": developer_denial,
    "test-writer": test_writer_denial,
    "reviewer": reviewer_denial,
}


def main() -> int:
    try:
        denial = ROLES[sys.argv[1]](json.load(sys.stdin))
    # Any failure must block the call: a broken guard must not open the door.
    except Exception as error:  # noqa: BLE001
        print(f"guard.py failed, blocking the call: {error!r}", file=sys.stderr)
        return 2
    if denial is not None:
        _deny(denial)
    return 0


if __name__ == "__main__":
    sys.exit(main())
