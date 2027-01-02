"""The advice of the PSID jobs: one text per check, and no data in any (D-134, D-161)."""

import ast
from pathlib import Path

import pytest

from src.parsers.psid.checks import PsidCheckError
from src.parsers.psid.messages import ADVICE, ISSUE, failure_lines

SRC = Path(__file__).resolve().parents[3] / "src"
# Chosen by `failure_lines` from the class of an error, not by a check.
OF_AN_ERROR = {"disk_access", "unexpected"}
MARKER = "QZJXK"


def _is_build(node: ast.AST) -> bool:
    return isinstance(node, ast.FunctionDef) and node.name == "_build"


def named_checks() -> list[ast.expr]:
    """The expression that names the check, in every call over `src/`, and in the
    keys of the warnings of a wave."""
    position = {"PsidCheckError": 1, "advice_lines": 0}
    found = []
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if path.name == "psid_panel_pipeline.py" and _is_build(node):
                found.extend(
                    key
                    for table in ast.walk(node)
                    if isinstance(table, ast.Dict)
                    for key in table.keys
                )
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", None))
            if name not in position:
                continue
            check = node.args[position[name]]
            # `failure_lines` and `_warnings` pass on a check they were given.
            passes_on = path.name in ("messages.py", "psid_panel_pipeline.py")
            if not passes_on or getattr(check, "id", None) != "check":
                found.append(check)
    return found


def test_every_check_has_advice_and_every_advice_a_check():
    checks = named_checks()

    assert all(isinstance(check, ast.Constant) for check in checks)
    literals = {c.value for c in checks if isinstance(c, ast.Constant)}
    assert literals == set(ADVICE) - OF_AN_ERROR


def test_every_text_is_filled_in():
    for advice in ADVICE.values():
        for text in (advice.happened, advice.action):
            assert text
            assert "{" not in text


def test_a_check_is_explained_once():
    explained: set[str] = set()
    error = PsidCheckError("1969", "person_key", "person_id")

    first = failure_lines("1969", error, explained)
    second = failure_lines("1970", error, explained)

    assert first == [
        "1969 person_key person_id fail",
        "    What happened: A person occurs twice in one wave.",
        f"    What to do: {ADVICE['person_key'].action}",
    ]
    assert second == ["1969 person_key person_id fail"]


@pytest.mark.parametrize(
    ("error", "happened", "action"),
    [
        (
            PermissionError,
            "The computer could not read or write a file.",
            "Check that the disk has free space, the container is open and not "
            "read-only, and no other program has the file open. Then run this job again.",
        ),
        (ValueError, "The program failed in a way it does not know.", ISSUE),
    ],
)
def test_an_unexpected_error_is_explained_by_its_class(error, happened, action):
    lines = failure_lines("1969", error(MARKER), set())

    assert lines == [
        f"1969 unexpected_{error.__name__} unknown fail",
        f"    What happened: {happened}",
        f"    What to do: {action}",
    ]


@pytest.mark.parametrize("error", [KeyboardInterrupt, SystemExit])
def test_an_interrupt_is_raised_again(error):
    with pytest.raises(error):
        failure_lines("1969", error(), set())
