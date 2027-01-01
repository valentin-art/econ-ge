"""A mistake in a settings file is named, without any other typed text (D-162)."""

from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from src.config.settings import settings
from src.jobs.build_psid_panel import main as panel_job
from src.jobs.parse_psid_bronze import main as bronze_job
from tests.unit.psid.conftest import with_advice
from tests.unit.psid.default_options import DEFAULT_OPTIONS

PANEL = Path(__file__).resolve().parents[3] / "config" / "parsing" / "psid"
PANEL_TEXT = (PANEL / "panel.yaml").read_text(encoding="utf-8")
OPTIONS_TEXT = yaml.safe_dump(DEFAULT_OPTIONS)
MARKER = "QZJXK"
NOT_WRITTEN = "silver not written; an earlier version, if any, is unchanged\n"
VARIABLES = "files:\n  FAM1968:\n    variables: [V2]\n"
INT_RULE = "Input should be a valid integer, unable to parse string as an integer"


def edited(old: str, new: str) -> str:
    assert old in PANEL_TEXT
    return PANEL_TEXT.replace(old, new, 1)


def run_job(job, name, content, monkeypatch, tmp_path):
    """Run `job` on a settings folder that holds only `content`, or nothing."""
    root = tmp_path / "config"
    path = root / "psid" / name
    path.parent.mkdir(parents=True)
    # The panel job accepts a research only by its pipeline.yaml.
    if job is panel_job:
        (root / "psid" / "pipeline.yaml").write_text(OPTIONS_TEXT, encoding="utf-8")
    if content is not None:
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    monkeypatch.setattr(settings, "parsing_config_root", root)
    monkeypatch.setattr(settings, "cleaning_config_root", root)
    result = CliRunner().invoke(job, [])
    return result.exit_code, result.stdout, result.stderr


def explained(name: str, *problems: str) -> str:
    lines = [f"psid/{name} settings fail", *(f"    {p}" for p in problems)]
    return with_advice("\n".join(lines), "settings") + "\n"


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (
            f"{VARIABLES}extra_key: {MARKER}\n",
            "extra_key: Extra inputs are not permitted",
        ),
        (
            f"files:\n  FAM1968:\n    variables: {MARKER}\n",
            "files.FAM1968.variables: Input should be a valid tuple",
        ),
        (
            "files:\n  FAM1968:\n    variables: [V2, V2]\n",
            "files.FAM1968: duplicate names: ['V2']",
        ),
        (f"{VARIABLES}files: {MARKER}\n", "duplicate keys: ['files']"),
        (f"files:\n  FAM1968: {MARKER}: 2\n", "line 2: not valid YAML"),
        (f"files: \x07{MARKER}\n", "not valid YAML"),
        (f"\xff{MARKER}\n".encode("latin-1"), "the file is not UTF-8 text"),
        (None, "the file is missing"),
    ],
)
def test_a_mistake_in_the_variables(monkeypatch, tmp_path, psid_root, content, problem):
    result = run_job(bronze_job, "variables.yaml", content, monkeypatch, tmp_path)

    # No closing line: no file was tried.
    assert result == (1, explained("variables.yaml", problem), "")
    assert list(psid_root.iterdir()) == []


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (
            f"{PANEL_TEXT}\nextra_key: {MARKER}\n",
            "extra_key: Extra inputs are not permitted",
        ),
        (edited("max_age: ", f"max_age: {MARKER} #"), f"repair.max_age: {INT_RULE}"),
        (f"{PANEL_TEXT}\nroles: {MARKER}\n", "duplicate keys: ['roles']"),
        (f"waves: 1\nby_wave: {MARKER}: 2\n", "line 2: not valid YAML"),
        # A rule of our own on the whole file has no key path.
        (
            edited("  src: [", "  src: [3001, 3511] #"),
            "empty or overlapping sample range at 3001",
        ),
        (None, "the file is missing"),
    ],
)
def test_a_mistake_in_the_panel(monkeypatch, tmp_path, psid_root, content, problem):
    (psid_root / "bronze").mkdir()

    result = run_job(panel_job, "panel.yaml", content, monkeypatch, tmp_path)

    assert result == (1, explained("panel.yaml", problem) + NOT_WRITTEN, "")
    assert MARKER not in result[1]
    assert not (psid_root / "silver").exists()


def test_every_mistake_is_listed(monkeypatch, tmp_path, psid_root):
    (psid_root / "bronze").mkdir()
    content = f"{PANEL_TEXT}\nfirst_key: {MARKER}\nsecond_key: {MARKER}\n"

    out = run_job(panel_job, "panel.yaml", content, monkeypatch, tmp_path)[1]

    assert (
        out
        == explained(
            "panel.yaml",
            "first_key: Extra inputs are not permitted",
            "second_key: Extra inputs are not permitted",
        )
        + NOT_WRITTEN
    )


def test_the_panel_job_writes_nothing_after_another_error_of_the_loader(
    monkeypatch, tmp_path, psid_root
):
    (psid_root / "bronze").mkdir()
    content = edited("max_age: ", f"max_age: !!int {MARKER} #")

    code, out, err = run_job(panel_job, "panel.yaml", content, monkeypatch, tmp_path)

    first = out.splitlines()[0]
    assert first.startswith("psid unexpected_ValueError src.config.psid_parsing:")
    expected = with_advice(first, "unexpected") + "\n" + NOT_WRITTEN
    assert (code, out, err) == (1, expected, "")
    assert MARKER not in out


@pytest.mark.parametrize(
    ("content", "error"),
    [
        # A constructor's ValueError quotes the typed text, so it is not a loader message.
        (f"files: !!int {MARKER}\n", "ValueError"),
        (f"files: [{MARKER}]\n? [a]\n: 1\n", "TypeError"),
    ],
)
def test_another_error_of_the_loader_hides_its_message(
    monkeypatch, tmp_path, content, error
):
    code, out, err = run_job(
        bronze_job, "variables.yaml", content, monkeypatch, tmp_path
    )

    first = out.splitlines()[0]
    assert first.startswith(f"psid unexpected_{error} src.config.psid_parsing:")
    assert (code, out, err) == (1, with_advice(first, "unexpected") + "\n", "")
    assert MARKER not in out
