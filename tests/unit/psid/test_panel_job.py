"""The panel job on synthetic bronze of every wave (D-134, D-136, D-139)."""

import hashlib
import shutil
from pathlib import Path

import polars as pl
import pytest
import yaml
from click.testing import CliRunner

from src.config.psid_panel import SURVEY_YEARS, load_psid_panel
from src.config.settings import DataPaths, PsidPaths, settings
from src.jobs.build_psid_panel import main
from src.pipelines import psid_panel_pipeline
from tests.unit.psid.conftest import with_advice, write_options

PANEL = Path(__file__).resolve().parents[3] / "config" / "parsing" / "psid"
CONFIG = load_psid_panel(PANEL / "panel.yaml")
ALL_PASS = "".join(f"{year} pass\n" for year in SURVEY_YEARS)
# A run that passes also writes the report.
DONE = ALL_PASS + "silver written\nreport written\n"
NOT_WRITTEN = "silver not written; an earlier version, if any, is unchanged\n"
INCOMPLETE = (
    'silver may be incomplete: use it only after a run that prints "silver written"\n'
)
MARKER = "QZJXK"
pytestmark = pytest.mark.usefixtures("options_root")


def individual_frame() -> pl.DataFrame:
    """One reference person of interview 500 (1968: 17) in every wave."""
    columns = {
        variable: pl.Series([3], dtype=pl.Int64) for variable in CONFIG.person.values()
    }
    for year in SURVEY_YEARS:
        values = {
            "family_id": 500,
            "sequence_number": 1,
            "relation_code": 1 if year < 1983 else 10,
            "weight_long": 1.5,
            "weight_cross": 2,
        }
        for name, value in values.items():
            variable = getattr(CONFIG.waves, name).get(year)
            if variable is not None:
                dtype = pl.Float64 if name == "weight_long" else pl.Int64
                columns[variable] = pl.Series([value], dtype=dtype)
    for variable in CONFIG.by_wave.individual.age.values():
        columns[variable] = pl.Series([40], dtype=pl.Int64)
    for variable in CONFIG.by_wave.individual.birth_year.values():
        columns[variable] = pl.Series([0], dtype=pl.Int64)
    for variable in CONFIG.by_wave.individual.educ_code.values():
        columns[variable] = pl.Series([12], dtype=pl.Int64)
    for variable in CONFIG.by_wave.individual.employment_code.values():
        columns[variable] = pl.Series([1], dtype=pl.Int64)
    education = CONFIG.education
    module = education.module
    for variable in (module.grade, module.ged, education.school_dates.module):
        columns[variable] = pl.Series([0], dtype=pl.Int64)
    # In 1968 `family_id` is ER30001 itself.
    columns["ER30001"] = pl.Series([17], dtype=pl.Int64)
    columns["ER30002"] = pl.Series([1], dtype=pl.Int64)
    return pl.DataFrame(columns)


def family_frame(number: pl.Series) -> pl.DataFrame:
    """The family numbers and every family variable any wave uses, all coded 1."""
    head, spouse = CONFIG.by_wave.reference_person, CONFIG.by_wave.spouse
    education = CONFIG.education
    lists = (
        head.race3,
        head.marital_status,
        spouse.race3,
        education.checkpoint.reference_person,
        education.checkpoint.spouse,
        education.ged.reference_person,
        education.ged.spouse,
        education.wife_interview,
        CONFIG.labor.annual_hours.reference_person,
        CONFIG.labor.annual_hours.spouse,
        CONFIG.labor.weeks.reference_person,
        CONFIG.labor.weeks.spouse,
        CONFIG.labor.weekly_hours.reference_person,
        CONFIG.labor.weekly_hours.spouse,
        CONFIG.labor.employment_code.reference_person,
        CONFIG.labor.employment_code.spouse,
        CONFIG.labor.self_employment.reference_person,
        CONFIG.labor.self_employment.spouse,
        CONFIG.labor.current_main_job.reference_person,
        CONFIG.labor.current_main_job.spouse,
        CONFIG.labor.spouse_in_fu_checkpoint,
        *(
            {
                (year, i): v
                for year, parts in by_year.items()
                for i, v in enumerate(parts)
            }
            for _, by_year in CONFIG.labor.accuracy
        ),
        *(
            getattr(by_role, role)
            for by_role in (
                education.school_dates.high_school,
                education.school_dates.last_college,
                education.school_dates.degree,
            )
            for role in ("reference_person", "spouse")
        ),
    )
    one = pl.lit(1, pl.Int64)
    frame = number.to_frame().with_columns(
        one.alias(variable) for years in lists for variable in years.values()
    )
    # Weeks have a decimal in bronze in every wave but 2019.
    frame = frame.with_columns(
        pl.col(variable).cast(pl.Float64)
        for _, years in CONFIG.labor.weeks
        for year, variable in years.items()
        if year != 2019
    )
    # No hours on top of 1 week of 1 hour, so the total of 1 is matched.
    added = (CONFIG.labor.overtime, CONFIG.labor.extra_hours)
    zeros = [years for lists in added for _, years in lists]
    # A family without a spouse has no spouse hours.
    zeros.append(CONFIG.labor.annual_hours.spouse)
    return frame.with_columns(
        pl.lit(0, pl.Int64).alias(variable)
        for years in zeros
        for variable in years.values()
    )


@pytest.fixture(scope="module")
def synthetic_bronze(tmp_path_factory):
    folder = tmp_path_factory.mktemp("bronze")
    individual_frame().write_parquet(folder / "IND2023ER.parquet")
    for year in SURVEY_YEARS:
        number = pl.Series(
            CONFIG.waves.family_number[year],
            [17 if year == 1968 else 500],
            dtype=pl.Int64,
        )
        name = CONFIG.waves.family_file[year]
        family_frame(number).write_parquet(folder / f"{name}.parquet")
    return folder


@pytest.fixture
def bronze(synthetic_bronze, psid_root):
    return Path(shutil.copytree(synthetic_bronze, psid_root / "bronze"))


def family_path(bronze: Path, year: int) -> Path:
    return bronze / f"{CONFIG.waves.family_file[year]}.parquet"


def invoke(*args):
    result = CliRunner().invoke(main, list(args))
    return result.exit_code, result.stdout, result.stderr


def folder_bytes(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_every_wave_is_written_with_a_manifest(
    psid_root, bronze, options_root, monkeypatch, tmp_path
):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.setattr(settings, "paths", DataPaths())

    assert invoke() == (0, DONE, "")

    silver = psid_root / "silver" / "psid"
    outputs = [f"{year}.parquet" for year in SURVEY_YEARS]
    assert sorted(path.name for path in silver.iterdir()) == [
        *outputs,
        "_MANIFEST.yaml",
    ]
    row = pl.read_parquet(silver / "1969.parquet").to_dicts()
    assert [(r["survey_year"], r["income_year"], r["person_id"]) for r in row] == [
        (1969, 1968, 17001)  # 17 * 1000 + 1
    ]
    manifest = yaml.safe_load((silver / "_MANIFEST.yaml").read_text("utf-8"))
    assert manifest == {
        "bronze_sha256": {path.name: sha256(path) for path in bronze.iterdir()},
        "config_sha256": {
            "panel.yaml": sha256(PANEL / "panel.yaml"),
            "pipeline.yaml": sha256(options_root / "psid" / "pipeline.yaml"),
        },
        "options": {
            "age": {"birth_year": "most_frequent", "corrected_from": 2},
            "race": {
                "own_answer": "most_frequent",
                "latino_answer": "only_without_another",
            },
            "education": {
                "min_answers": 3,
                "grow_before_age": 25,
                "fill_from_age": 25,
                "zero_years": "own_answer",
            },
            "family": {"first_year_partner": "spouse", "children_under_age": 18},
            "labor": {
                "max_annual_hours": 8760,
                "full_time_hours": 1820,
                "hours_match_share": 0.95,
            },
        },
        "output_sha256": {name: sha256(silver / name) for name in outputs},
    }
    assert not (tmp_path / "data").exists()


def test_an_unknown_checkpoint_code_warns_and_writes(psid_root, bronze):
    path = family_path(bronze, 1999)
    variable = CONFIG.education.checkpoint.reference_person[1999]
    family = pl.read_parquet(path)
    family.with_columns(pl.lit(7777, pl.Int64).alias(variable)).write_parquet(path)

    warning = with_advice(
        f"1999 unknown_checkpoint {variable} warning", "unknown_checkpoint"
    )
    expected = DONE.replace("1999 pass\n", f"1999 pass\n{warning}\n")

    assert invoke() == (0, expected, "")
    assert (psid_root / "silver" / "psid" / "1999.parquet").is_file()


def test_a_second_warning_is_not_explained_again(psid_root, bronze):
    lines = {}
    for year in (1999, 2001):
        path = family_path(bronze, year)
        variable = CONFIG.education.checkpoint.reference_person[year]
        family = pl.read_parquet(path)
        family.with_columns(pl.lit(7777, pl.Int64).alias(variable)).write_parquet(path)
        lines[year] = f"{year} unknown_checkpoint {variable} warning"

    first = with_advice(lines[1999], "unknown_checkpoint")
    expected = DONE.replace("1999 pass\n", f"1999 pass\n{first}\n")
    expected = expected.replace("2001 pass\n", f"2001 pass\n{lines[2001]}\n")
    assert invoke() == (0, expected, "")


def test_an_unknown_accuracy_code_warns_and_writes(psid_root, bronze):
    path = family_path(bronze, 2009)
    variable = CONFIG.labor.accuracy.reference_person[2009][1]
    family = pl.read_parquet(path)
    family.with_columns(pl.lit(7777, pl.Int64).alias(variable)).write_parquet(path)

    warning = with_advice(
        f"2009 unknown_labor_code {variable} warning", "unknown_labor_code"
    )
    expected = DONE.replace("2009 pass\n", f"2009 pass\n{warning}\n")

    assert invoke() == (0, expected, "")
    silver = pl.read_parquet(psid_root / "silver" / "psid" / "2009.parquet")
    # The other two parts are coded 1, assigned, which decides.
    assert silver["_prov_annual_hours"].to_list() == ["assigned"]


def test_a_total_its_parts_do_not_give_warns_and_writes(psid_root, bronze):
    path = family_path(bronze, 1999)
    family = pl.read_parquet(path)
    head = CONFIG.labor.annual_hours.reference_person[1999]
    # The one head: 1 week x 1 hour, against a total of 4321.
    family.with_columns(pl.lit(4321, pl.Int64).alias(head)).write_parquet(path)

    warning = with_advice(f"1999 hours_identity {head} warning", "hours_identity")
    expected = DONE.replace("1999 pass\n", f"1999 pass\n{warning}\n")

    code, out, err = invoke()

    assert (code, out, err) == (0, expected, "")
    assert "4321" not in out
    silver = pl.read_parquet(psid_root / "silver" / "psid" / "1999.parquet")
    assert silver["annual_hours"].to_list() == [4321]


@pytest.mark.parametrize(("limit", "warned"), [(8760, True), (5840, False)])
def test_hours_without_a_spouse_warn_and_write(
    psid_root, bronze, options_root, limit, warned
):
    options = options_root / "psid" / "pipeline.yaml"
    text = options.read_text("utf-8")
    assert "max_annual_hours: 8760" in text
    options.write_text(
        text.replace("max_annual_hours: 8760", f"max_annual_hours: {limit}"), "utf-8"
    )
    path = family_path(bronze, 1999)
    variable = CONFIG.labor.annual_hours.spouse[1999]
    # The one family of the wave has a reference person and no spouse.
    family = pl.read_parquet(path)
    family.with_columns(pl.lit(6543, pl.Int64).alias(variable)).write_parquet(path)

    warning = with_advice(
        f"1999 hours_without_spouse {variable} warning", "hours_without_spouse"
    )
    expected = DONE.replace("1999 pass\n", f"1999 pass\n{warning}\n")

    assert invoke() == (0, expected if warned else DONE, "")
    silver = pl.read_parquet(psid_root / "silver" / "psid" / "1999.parquet")
    assert silver["annual_hours"].to_list() == [1]


def test_two_runs_give_equal_files(psid_root, bronze):
    invoke()
    first = folder_bytes(psid_root / "silver" / "psid")

    assert invoke() == (0, DONE, "")
    assert folder_bytes(psid_root / "silver" / "psid") == first


def test_bad_waves_are_all_named_and_old_silver_stays(psid_root, bronze):
    invoke()
    old = folder_bytes(psid_root / "silver" / "psid")
    # A write would now differ from the old silver.
    individual_frame().with_columns(
        pl.col(CONFIG.waves.weight_long[1968]) + 1
    ).write_parquet(bronze / "IND2023ER.parquet")
    family_path(bronze, 1970).unlink()
    pl.DataFrame({"other": [1]}).write_parquet(family_path(bronze, 2023))

    code, out, err = invoke()

    missing = f"1970 bronze_present {CONFIG.waves.family_file[1970]} fail"
    absent = f"2023 bronze_columns {CONFIG.waves.family_number[2023]} fail"
    expected = ALL_PASS.replace(
        "1970 pass", with_advice(missing, "bronze_present")
    ).replace("2023 pass", with_advice(absent, "bronze_columns"))
    assert (code, out, err) == (1, expected + NOT_WRITTEN, "")
    assert folder_bytes(psid_root / "silver" / "psid") == old


def test_a_check_of_two_waves_is_explained_once(bronze):
    lines = {}
    for year in (1970, 1971):
        family_path(bronze, year).unlink()
        lines[year] = f"{year} bronze_present {CONFIG.waves.family_file[year]} fail"

    expected = ALL_PASS.replace(
        "1970 pass", with_advice(lines[1970], "bronze_present")
    ).replace("1971 pass", lines[1971])
    assert invoke() == (1, expected + NOT_WRITTEN, "")


def test_a_damaged_bronze_file_is_not_readable(bronze):
    family_path(bronze, 1970).write_text(MARKER, encoding="utf-8")

    line = f"1970 bronze_readable {CONFIG.waves.family_file[1970]} fail"
    expected = ALL_PASS.replace("1970 pass", with_advice(line, "bronze_readable"))
    assert invoke() == (1, expected + NOT_WRITTEN, "")


def test_a_panic_while_bronze_is_read_is_not_readable(bronze, monkeypatch):
    def panic(*args, **kwargs):
        raise pl.exceptions.PanicException(MARKER)

    monkeypatch.setattr(pl, "read_parquet", panic)

    line = with_advice("IND2023ER bronze_readable fail", "bronze_readable")
    assert invoke() == (1, f"{line}\n{NOT_WRITTEN}", "")


def test_the_ages_are_repaired_over_all_waves(psid_root, bronze):
    # One report, of 1983, gives the age of every wave (D-146, D-148).
    variable = CONFIG.by_wave.individual.birth_year[1983]
    individual_frame().with_columns(
        pl.lit(1950, pl.Int64).alias(variable)
    ).write_parquet(bronze / "IND2023ER.parquet")

    assert invoke() == (0, DONE, "")

    for year, age in ((1968, 18), (2023, 73)):
        silver = pl.read_parquet(psid_root / "silver" / "psid" / f"{year}.parquet")
        assert silver.select("age", "age_reported", "_prov_age").row(0) == (
            age,
            40,
            "corrected",
        )
        assert silver.height == 1


def test_a_second_research_has_its_own_folders_and_options(
    psid_root, bronze, options_root
):
    # Born 1950, so 33 in 1983; the reported 32 is 1 year away.
    individual_frame().with_columns(
        pl.lit(1950, pl.Int64).alias(CONFIG.by_wave.individual.birth_year[1983]),
        pl.lit(32, pl.Int64).alias(CONFIG.by_wave.individual.age[1983]),
    ).write_parquet(bronze / "IND2023ER.parquet")
    write_options(options_root, "psid_b", corrected_from=1)
    invoke()
    silver, reports = psid_root / "silver", psid_root / "reports"
    first = folder_bytes(silver / "psid"), folder_bytes(reports / "psid")

    assert invoke("--config", "psid_b") == (0, DONE, "")

    assert (folder_bytes(silver / "psid"), folder_bytes(reports / "psid")) == first
    assert set(folder_bytes(reports / "psid_b")) == set(first[1])
    for name, prov in (("psid", "reported"), ("psid_b", "corrected")):
        row = pl.read_parquet(silver / name / "1983.parquet")
        assert row.select("age", "age_reported", "_prov_age").row(0) == (33, 32, prov)


@pytest.mark.parametrize("name", ["cps", "nope", "psid_c", "psid/../psid", ""])
def test_an_unknown_config_makes_nothing(psid_root, bronze, options_root, name):
    # A folder that is not a PSID research, and one without its pipeline.yaml.
    write_options(options_root, "cps")
    (options_root / "psid_c").mkdir()

    expected = (
        f"Error: unknown config {name!r}; available: ['psid']\n"
        "What to do: Use one of these names. For a new PSID research, copy "
        "config/cleaning/psid/ to a folder whose name starts with psid. A CPS research "
        "is built by src.jobs.clean_cps_silver.\n"
    )

    assert invoke("--config", name) == (1, "", expected)
    assert list(psid_root.iterdir()) == [bronze]


def test_silver_linked_into_the_repository_is_refused(psid_root, bronze, options_root):
    write_options(options_root, "psid_b")
    (psid_root / "silver").mkdir()
    (psid_root / "silver" / "psid_b").symlink_to(PANEL)
    inside = folder_bytes(PANEL)

    code, out, err = invoke("--config", "psid_b")

    assert (code, out) == (1, "")
    assert err.startswith("Error: PSID_ROOT must be outside the repository\n")
    assert folder_bytes(PANEL) == inside


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "corrected_from: 2",
            "corrected_from: 0",
            "age.corrected_from: Input should be greater than or equal to 1",
        ),
        (
            "min_answers: 3",
            "min_answers: 1",
            "education.min_answers: must be a whole number from 2, or never",
        ),
        ("min_answers: 3", "", "education.min_answers: Field required"),
    ],
)
def test_a_mistake_in_the_options(psid_root, bronze, options_root, old, new, problem):
    path = write_options(options_root, "psid_b")
    text = path.read_text("utf-8")
    assert old in text
    # An empty new text drops the key.
    path.write_text(text.replace(old, new), encoding="utf-8")

    line = f"psid_b/pipeline.yaml settings fail\n    {problem}"
    expected = with_advice(line, "settings") + "\n" + NOT_WRITTEN

    assert invoke("--config", "psid_b") == (1, expected, "")
    assert list(psid_root.iterdir()) == [bronze]


def bad_ages(panel, config, options):
    return panel.with_columns(age=pl.lit(-1, pl.Int64))


def explode_repair(panel, config, options):
    raise ValueError(MARKER)


@pytest.mark.parametrize(
    ("repair", "line", "check"),
    [
        (explode_repair, "repair unexpected_ValueError src.pipelines.", "unexpected"),
        (bad_ages, "repair schema age fail", "schema"),
    ],
)
def test_a_failed_repair_keeps_the_old_silver(
    psid_root, bronze, monkeypatch, repair, line, check
):
    invoke()
    old = folder_bytes(psid_root / "silver" / "psid")
    # A write would now differ from the old silver.
    individual_frame().with_columns(
        pl.col(CONFIG.waves.weight_long[1968]) + 1
    ).write_parquet(bronze / "IND2023ER.parquet")
    monkeypatch.setattr(psid_panel_pipeline, "repair_panel", repair)

    code, out, err = invoke()

    assert (code, err) == (1, "")
    failed = out.splitlines()[len(SURVEY_YEARS)]
    assert failed.startswith(line)
    assert out == ALL_PASS + with_advice(failed, check) + "\n" + NOT_WRITTEN
    assert MARKER not in out
    assert folder_bytes(psid_root / "silver" / "psid") == old


def test_failed_first_run_creates_no_silver(psid_root, bronze):
    family_path(bronze, 1968).unlink()

    assert invoke()[0] == 1
    assert not (psid_root / "silver").exists()


def test_no_bronze_folder_creates_nothing(psid_root):
    assert invoke() == (
        1,
        "",
        "Error: PSID_ROOT has no bronze/ folder\nWhat to do: Open the PSID container. "
        "If it is open, run `uv run python -m src.jobs.parse_psid_bronze` first.\n",
    )
    assert list(psid_root.iterdir()) == []


def test_missing_individual_file_is_one_line(psid_root, bronze):
    (bronze / "IND2023ER.parquet").unlink()

    line = with_advice("IND2023ER bronze_present fail", "bronze_present")
    assert invoke() == (1, f"{line}\n{NOT_WRITTEN}", "")
    assert not (psid_root / "silver").exists()


def test_missing_root_is_an_error(monkeypatch):
    monkeypatch.delenv("PSID_ROOT")
    monkeypatch.setattr(settings, "psid", PsidPaths())

    assert invoke() == (
        1,
        "",
        "Error: PSID_ROOT is not set\nWhat to do: Write the full path of your PSID "
        "folder as PSID_ROOT in the file .env; .env.example shows how.\n",
    )


def test_bad_value_shows_only_the_check_line(bronze):
    variable = CONFIG.waves.sequence_number[1969]
    individual_frame().with_columns(
        pl.lit(987654321, pl.Int64).alias(variable)
    ).write_parquet(bronze / "IND2023ER.parquet")

    code, out, err = invoke()

    line = with_advice(f"1969 status_code {variable} fail", "status_code")
    expected = ALL_PASS.replace("1969 pass", line)
    assert (code, out, err) == (1, expected + NOT_WRITTEN, "")


@pytest.mark.parametrize("error", [ValueError, type("Panic", (BaseException,), {})])
def test_unexpected_error_of_a_wave_hides_its_message(bronze, monkeypatch, error):
    def explode(*args):
        raise error(MARKER)

    monkeypatch.setattr(psid_panel_pipeline, "build_wave", explode)

    code, out, err = invoke()

    # Every wave fails, two lines explain the first, and the closing line ends.
    lines = out.splitlines()
    assert (code, len(lines), err) == (1, len(SURVEY_YEARS) + 3, "")
    assert lines[0].startswith(
        f"1968 unexpected_{error.__name__} src.pipelines.psid_panel_pipeline:"
    )
    assert lines[0].endswith(" fail")
    assert out.startswith(with_advice(lines[0], "unexpected") + "\n1969 ")
    assert out.endswith(NOT_WRITTEN)
    assert MARKER not in out


def test_interrupt_stops_the_job(psid_root, bronze, monkeypatch):
    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(psid_panel_pipeline, "build_wave", interrupt)

    # click turns the interrupt that reaches it into `Aborted!`.
    assert invoke() == (1, "", "\nAborted!\n")
    assert not (psid_root / "silver").exists()


def test_unreadable_individual_file_is_one_line(bronze):
    (bronze / "IND2023ER.parquet").write_text(MARKER, encoding="utf-8")

    line = with_advice("IND2023ER bronze_readable fail", "bronze_readable")
    assert invoke() == (1, f"{line}\n{NOT_WRITTEN}", "")


def test_failed_write_leaves_no_manifest(psid_root, bronze, monkeypatch):
    invoke()
    write = psid_panel_pipeline.write_checked

    def explode(frame, target, file):
        if file == "1970":
            raise OSError(MARKER)
        return write(frame, target, file)

    monkeypatch.setattr(psid_panel_pipeline, "write_checked", explode)

    code, out, err = invoke()

    assert (code, err) == (1, "")
    failed = out.splitlines()[len(SURVEY_YEARS)]
    assert failed.startswith("1970 unexpected_OSError src.pipelines.")
    assert out == ALL_PASS + with_advice(failed, "disk_access") + "\n" + INCOMPLETE
    assert MARKER not in out
    assert not (psid_root / "silver" / "psid" / "_MANIFEST.yaml").exists()
