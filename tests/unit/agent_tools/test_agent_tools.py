"""The automation of /run-phase: what the guard blocks and how a change is measured.

A hole here fails no user-visible test: an agent would just edit the decisions,
read the secrets or commit on its own.
"""

import importlib.util
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / ".claude" / "scripts"
GUARD = SCRIPTS / "guard.py"
PROJECT = "/work/econ-ge"


def load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


diff_check = load("diff_check", SCRIPTS / "diff_check.py")
type_check = load("type_check", SCRIPTS / "type_check.py")


def run_guard(role: str, stdin: str, env: dict[str, str] | None = None):
    # No CLAUDE_PROJECT_DIR unless given: the event's `cwd` is the project.
    return subprocess.run(
        [sys.executable, str(GUARD), role],
        check=False,
        input=stdin,
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", **(env or {})},
    )


def denied(role: str, tool: str, tool_input: dict[str, str]) -> bool:
    event = {"tool_name": tool, "tool_input": tool_input, "cwd": PROJECT}
    result = run_guard(role, json.dumps(event))
    assert result.returncode == 0, result.stderr
    if not result.stdout:
        return False
    answer = json.loads(result.stdout)["hookSpecificOutput"]
    assert answer["permissionDecisionReason"]
    return answer["permissionDecision"] == "deny"


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("uv run pytest tests/unit/cleaning -q", False),
        ("uv run pre-commit run --files src/cleaning/base.py", False),
        ("git status", False),
        ("git diff HEAD", False),
        ("grep -rn Settings src/jobs", False),
        ("python3 .claude/scripts/diff_check.py", False),
        ('git commit -m "x"', True),
        ("uv run pytest && git commit -m x", True),
        ("git -C /tmp commit -m x", True),
        ("git --no-pager add .", True),
        ("git push origin main", True),
        ("git switch main", True),
        ("git stash", True),
        ("uv add requests", True),
        ("uv sync --extra dev", True),
        ("pip install x", True),
        ("sops -d secrets.enc.env", True),
        ("cat secrets.enc.env", True),
        ("docker compose up -d", True),
        ("cd dbt && .venv/bin/dbt run", True),
        ("dbt build --select marts", True),
        ("cd orchestration && .venv/bin/dagster dev", True),
        ("uv run python -m src.jobs.extract_bea", True),
        ("uv run python -m src.pipelines.ipums_extract_pipeline", True),
        ("uv run python src/jobs/ipums_bronze.py", True),
        ("bash scripts/run_bea_pipeline.sh", True),
        ("ls /mnt/p", True),
        ("cat /mnt/p/raw/fam1968.zip", True),
        ("ls /mnt/project", False),
    ],
)
def test_developer_bash(command, expected):
    assert denied("developer", "Bash", {"command": command}) is expected


@pytest.mark.parametrize(
    ("file_path", "expected"),
    [
        ("src/cleaning/steps/band_filter.py", False),
        (f"{PROJECT}/tests/unit/cleaning/test_context.py", False),
        ("config/cleaning/cps/pipeline.yaml", False),  # watched, not protected
        ("DECISIONS.md", True),
        ("CLAUDE.md", True),
        ("docs/reports/EP-1.md", True),
        (".claude/agents/developer.md", True),
        ("pyproject.toml", True),
        ("uv.lock", True),
        ("secrets.enc.env", True),
        (".env", True),
        ("dbt/dbt_project.yml", True),
        ("aa_clean/launcher.do", True),
        ("/etc/passwd", True),
        ("../meal-planner/src/x.py", True),
    ],
)
@pytest.mark.parametrize("tool", ["Edit", "Write"])
def test_developer_files(tool, file_path, expected):
    assert denied("developer", tool, {"file_path": file_path}) is expected


@pytest.mark.parametrize(
    ("file_path", "expected"),
    [
        ("tests/unit/cleaning/test_context.py", False),
        ("src/cleaning/base.py", True),
        ("testsuite/x.py", True),
        ("DECISIONS.md", True),
    ],
)
def test_test_writer_files(file_path, expected):
    assert denied("test-writer", "Write", {"file_path": file_path}) is expected


def test_test_writer_keeps_the_developer_bash_limits():
    assert denied("test-writer", "Bash", {"command": "git commit -m x"})
    assert not denied("test-writer", "Bash", {"command": "uv run pytest -q"})


def test_paths_are_relative_to_the_project_dir_not_the_cwd():
    event = {
        "tool_name": "Edit",
        "tool_input": {"file_path": "/repo/DECISIONS.md"},
        "cwd": "/repo/src",
    }
    result = run_guard(
        "developer", json.dumps(event), env={"CLAUDE_PROJECT_DIR": "/repo"}
    )
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == (
        "deny"
    )


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git show --stat HEAD", False),
        ("git diff main..HEAD -- src", False),
        ("git log --oneline -5", False),
        ("git status", False),
        ("uv run pytest", True),
        ("git commit -m x", True),
        ("git diff | tee out", True),
        ("git show HEAD; rm -rf x", True),
        ("git diff --output=x", True),
        ("git log $(whoami)", True),
    ],
)
def test_reviewer_bash(command, expected):
    assert denied("reviewer", "Bash", {"command": command}) is expected


def test_reviewer_reads_are_not_its_business():
    assert not denied("reviewer", "Read", {"file_path": "secrets.enc.env"})


@pytest.mark.parametrize(
    ("role", "stdin"),
    [("developer", "not json"), ("developer", "{}"), ("nobody", "{}")],
)
def test_a_broken_guard_blocks(role, stdin):
    assert run_guard(role, stdin).returncode == 2


@pytest.mark.parametrize("script", ["guard.py", "diff_check.py", "type_check.py"])
def test_scripts_compile_on_the_system_python(script):
    # The hooks run on the system python3, not on the project venv.
    result = subprocess.run(
        ["/usr/bin/python3", "-m", "py_compile", str(SCRIPTS / script)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


LIMITS = {"MAX_SRC_LINES": 400, "MAX_FILES": 15}


@pytest.mark.parametrize(
    ("changed", "src_lines", "files", "over"),
    [
        ({"src/a.py": 400}, 400, 1, False),
        ({"src/a.py": 401}, 401, 1, True),
        ({"src/a.py": 300, "tests/unit/test_a.py": 900}, 300, 2, False),
        ({f"src/m{i}.py": 1 for i in range(16)}, 16, 16, True),
        ({"src/a.py": 10, "docs/x.md": 500, "TICKETS.md": 50}, 10, 1, False),
    ],
)
def test_size(changed, src_lines, files, over):
    report = diff_check.check(changed, LIMITS)
    assert (report.src_lines, report.files, report.over) == (src_lines, files, over)


def test_protected_and_watched_files_are_listed():
    changed = {
        "src/cleaning/base.py": 5,
        "DECISIONS.md": 3,
        "config/cleaning/cps/topcode/wage.yaml": 2,
        "config/gold/cps.yaml": 2,
        "config/models/college_gap.yaml": 6,
        "src/config/sources.py": 1,
        "src/schemas/silver/bea_silver.py": 4,
    }
    report = diff_check.check(changed, LIMITS)
    assert report.protected == ["DECISIONS.md"]
    assert report.watched == [
        "config/cleaning/cps/topcode/wage.yaml",
        "config/gold/cps.yaml",
        "config/models/college_gap.yaml",
        "src/config/sources.py",
        "src/schemas/silver/bea_silver.py",
    ]
    # Watched files are still code: they count toward the size.
    assert report.src_lines == 20


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def test_changes_count_modified_staged_and_untracked_files(repo):
    (repo / "src" / "a.py").write_text("x = 2\ny = 3\n")
    (repo / "src" / "b.py").write_text("z = 1\n")
    (repo / "src" / "c.py").write_text("c = 1\n")
    git(repo, "add", "src/c.py")
    assert diff_check.changes(repo) == {"src/a.py": 3, "src/b.py": 1, "src/c.py": 1}


@pytest.mark.parametrize(("path", "code"), [("src/b.py", 0), ("DECISIONS.md", 1)])
def test_main_exits_1_only_for_a_changed_protected_file(repo, path, code):
    (repo / path).write_text("text\n")
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "diff_check.py")],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == code, result.stdout + result.stderr


def test_limits_come_from_the_settings_file(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "run-phase.env").write_text(
        "MAX_SRC_LINES=120   # comment\nTESTS=user\n"
    )
    assert diff_check.load_limits(tmp_path) == {"MAX_SRC_LINES": 120, "MAX_FILES": 15}


def test_the_project_settings_file_is_readable():
    limits = diff_check.load_limits(ROOT)
    assert set(limits) == {"MAX_SRC_LINES", "MAX_FILES"}


def test_only_type_errors_that_head_lacks_are_new():
    def error(line, message="bad", path="src/a.py"):
        start = {"range": {"start": {"line": line}}}
        return {"path": path, "rule": "r", "message": message} | start

    root = Path("/repo")
    before = Counter([type_check.key(error(3), root)])

    # the old error moved from line 3 to 9; a second one like it is new
    now = [error(1, path="src/b.py"), error(9), error(12), error(1, "other")]

    assert type_check.new_errors(now, root, before) == [now[0], now[2], now[3]]


def test_type_check_skips_what_it_does_not_cover(capsys):
    assert type_check.main(["README.md", "src/a.sql", "orchestration/a.py"]) == 0
    assert "no Python file" in capsys.readouterr().out


@pytest.mark.parametrize(("code", "out"), [(1, ""), (2, ""), (3, "{}")])
def test_type_check_fails_when_pyright_does_not_run(monkeypatch, code, out):
    run = subprocess.CompletedProcess([], code, stdout=out, stderr="no network")
    monkeypatch.setattr(type_check.subprocess, "run", lambda *_, **__: run)

    with pytest.raises((SystemExit, ValueError)):  # both exit with 1
        type_check.main(["src/a.py"])


def test_a_new_type_error_fails_the_check(monkeypatch):
    error = {"path": "src/a.py", "message": "bad", "range": {"start": {"line": 0}}}
    monkeypatch.setattr(type_check, "pyright", lambda *_: [error])
    monkeypatch.setattr(type_check, "errors_at_head", lambda *_: Counter())

    assert type_check.main(["src/a.py"]) == 1
