import re
from pathlib import Path

import pytest
import yaml

from src.config.psid_panel import load_psid_panel
from src.config.psid_parsing import load_psid_variables
from src.parsers.psid.setup_file import parse_setup

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config" / "parsing" / "psid" / "panel.yaml"
BRONZE = ROOT / "config" / "parsing" / "psid" / "variables.yaml"
SETUP_DIR = ROOT / "docs" / "psid" / "setup"
YEARS = [*range(1968, 1998), *range(1999, 2024, 2)]
INDIVIDUAL_NAMES = (
    "family_id",
    "sequence_number",
    "relation_code",
    "weight_long",
    "weight_cross",
)


def test_waves_and_the_two_gaps():
    waves = load_psid_panel(CONFIG).waves

    assert len(YEARS) == 43
    for name, by_year in waves:
        gaps = {
            "sequence_number": [1968],
            "weight_cross": [y for y in YEARS if y < 1997],
        }
        assert sorted(by_year) == [y for y in YEARS if y not in gaps.get(name, [])]


def test_first_and_last_wave():
    waves = load_psid_panel(CONFIG).waves

    assert {name: by_year[1968] for name, by_year in waves if 1968 in by_year} == {
        "family_file": "FAM1968",
        "family_number": "V3",
        "family_id": "ER30001",
        "relation_code": "ER30003",
        "weight_long": "ER30019",
    }
    assert {name: by_year[2023] for name, by_year in waves} == {
        "family_file": "FAM2023ER",
        "family_number": "ER82002",
        "family_id": "ER35101",
        "sequence_number": "ER35102",
        "relation_code": "ER35103",
        "weight_long": "ER35264",
        "weight_cross": "ER35265",
    }
    assert waves.sequence_number[1969] == "ER30021"
    assert waves.weight_long[1996] == "ER33318"
    assert waves.weight_long[1997] == "ER33430"
    assert waves.weight_cross[1997] == "ER33438"


def test_person_samples_and_roles():
    config = load_psid_panel(CONFIG)

    assert config.person == {
        "ER30001": "ER30001",
        "ER30002": "ER30002",
        "ER32006": "ER32006",
        "stratum": "ER31996",
        "cluster": "ER31997",
        "sex": "ER32000",
    }
    assert config.samples == {
        "src": (1, 2930),
        "immigrant_1997": (3001, 3511),
        "immigrant_2017": (4001, 4851),
        "seo": (5001, 6872),
        "latino": (7001, 9308),
    }
    bands = {
        year: (band.reference_person, band.spouse)
        for year in (1968, 1969, 1982, 1983, 2015, 2017, 2023)
        for band in [config.role_band(year)]
    }
    assert bands == {
        1968: ((1,), (2,)),
        1969: ((1,), (2, 9)),
        1982: ((1,), (2, 9)),
        1983: ((10,), (20, 22, 88, 90)),
        2015: ((10,), (20, 22, 88, 90)),
        2017: ((10,), (20, 22, 88, 90, 92)),
        2023: ((10,), (20, 22, 88, 90, 92)),
    }
    records = {year: config.role_band(year).spouse_record for year in bands}
    assert records == {
        1968: (2,),
        1969: (2,),
        1982: (2,),
        1983: (20, 22),
        2015: (20, 22),
        2017: (20, 22),
        2023: (20, 22),
    }


def test_first_year_cohabitors_are_listed_where_the_band_has_their_code():
    for band in load_psid_panel(CONFIG).roles:
        expected = (88,) if 88 in band.spouse else ()
        assert band.spouse_first_year == expected, band.first


def test_names_are_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)

    individual = set(bronze["IND2023ER"].variables)
    assert set(config.person.values()) <= individual
    for name in INDIVIDUAL_NAMES:
        assert set(getattr(config.waves, name).values()) <= individual
    for _, by_year in config.by_wave.individual:
        assert set(by_year.values()) <= individual
        assert not set(by_year.values()) & set(bronze["IND2023ER"].decimals)
    for year, file in config.waves.family_file.items():
        assert file == f"FAM{year}" + ("ER" if year >= 1994 else "")
        assert config.waves.family_number[year] in bronze[file].variables
    # `_select_people` expects Float64 for the longitudinal weight only.
    decimals = set(bronze["IND2023ER"].decimals)
    assert set(config.waves.weight_long.values()) <= decimals
    assert not set(config.waves.weight_cross.values()) & decimals


def weight_long_label(year):
    if year <= 1989:
        return "INDIVIDUAL WEIGHT"
    if year <= 1992:
        return "CORE IND WEIGHT"
    if year <= 1996:
        return "CORE INDIVIDUAL LONGITUDINAL WEIGHT"
    return "CORE/IMM INDIVIDUAL LONGITUDINAL WT"


def individual_label(name, year):
    yy = f"{year % 100:02d}"
    return {
        "family_id": f"{year} INTERVIEW NUMBER",
        "sequence_number": f"SEQUENCE NUMBER +{yy}",
        "relation_code": f"RELATION(SHIP)? TO (HEAD|REFERENCE PERSON) +{yy}",
        "weight_long": f"{weight_long_label(year)} +{yy}",
        "weight_cross": f"CORE/IMM INDIVIDUAL CROSS-SECTION WT +{yy}",
    }[name]


def setup_labels(file):
    text = (SETUP_DIR / f"{file}.do").read_text(encoding="cp1252")
    return {v.name: v.label for v in parse_setup(text, file).variables}


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_individual_names_have_the_wave_and_concept_of_their_labels():
    labels = setup_labels("IND2023ER")
    waves = load_psid_panel(CONFIG).waves

    for name in INDIVIDUAL_NAMES:
        for year, variable in getattr(waves, name).items():
            assert re.fullmatch(individual_label(name, year), labels[variable]), (
                name,
                year,
            )


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_family_numbers_have_the_wave_and_concept_of_their_labels():
    waves = load_psid_panel(CONFIG).waves

    for year, file in waves.family_file.items():
        label = setup_labels(file)[waves.family_number[year]]
        if year == 1968:
            assert label == "FAMILY NUMBER"
        else:
            yy = f"{year % 100:02d}"
            expected = rf"({year}|{yy}) .*\b(INT|INTERVIEW|INTERVEW|ID)\b.*"
            assert re.fullmatch(expected, label), year


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_person_names_have_the_concept_of_their_labels():
    labels = setup_labels("IND2023ER")
    person = load_psid_panel(CONFIG).person

    assert labels[person["ER30001"]] == "1968 INTERVIEW NUMBER"
    assert re.fullmatch("PERSON NUMBER +68", labels[person["ER30002"]])
    assert labels[person["ER32006"]] == "WHETHER SAMPLE OR NONSAMPLE"
    assert labels[person["stratum"]] == "SAMPLING ERROR STRATUM"
    assert labels[person["cluster"]] == "SAMPLING ERROR CLUSTER"
    assert labels[person["sex"]] == "SEX OF INDIVIDUAL"


def test_age_has_every_wave():
    ages = load_psid_panel(CONFIG).by_wave.individual.age

    assert sorted(ages) == YEARS
    assert (ages[1968], ages[2013], ages[2015], ages[2023]) == (
        "ER30004",
        "ER34204",
        "ER34305",
        "ER35104",
    )


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_age_names_have_the_wave_and_concept_of_their_labels():
    labels = setup_labels("IND2023ER")

    for year, variable in load_psid_panel(CONFIG).by_wave.individual.age.items():
        expected = f"AGE OF INDIVIDUAL +{year % 100:02d}"
        assert re.fullmatch(expected, labels[variable]), year


def test_birth_year_has_every_wave_from_1983():
    born = load_psid_panel(CONFIG).by_wave.individual.birth_year

    assert sorted(born) == [year for year in YEARS if year >= 1983]
    assert (born[1983], born[1993], born[1994], born[2023]) == (
        "ER30404",
        "ER30811",
        "ER33106",
        "ER35106",
    )


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_birth_year_names_have_the_wave_and_concept_of_their_labels():
    labels = setup_labels("IND2023ER")

    for year, variable in load_psid_panel(CONFIG).by_wave.individual.birth_year.items():
        expected = f"YEAR (IND|INDIVIDUAL) BORN +{year % 100:02d}"
        assert re.fullmatch(expected, labels[variable]), year


EDUC_LABEL = (
    "YRS SCHL COMPL|COMPLETED EDUCATION|HIGHEST GRADE FINISH|K49 EDUCATION|"
    "EDUCATION ATTAINED|COMPLETED EDUC|COMPLETED EDUC-IND|"
    "YRS COMPLETED EDUC|YRS COMPLETED EDUCATION|YEARS COMPLETED EDUCATION"
)


def test_education_waves_and_variables():
    educ = load_psid_panel(CONFIG).by_wave.individual.educ_code

    assert sorted(educ) == [y for y in YEARS if y not in (1969, 1970, 1971, 1973, 1974)]
    assert (educ[1968], educ[1976], educ[1993], educ[1994], educ[2023]) == (
        "ER30010",
        "ER30197",
        "ER30820",
        "ER33115",
        "ER35152",
    )


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_education_names_have_the_wave_and_concept_of_their_labels():
    labels = setup_labels("IND2023ER")

    for year, variable in load_psid_panel(CONFIG).by_wave.individual.educ_code.items():
        expected = f"({EDUC_LABEL}) +{year % 100:02d}"
        assert re.fullmatch(expected, labels[variable]), year


def family_lists(config):
    """(name of the list, its first wave, variables by year) of every family list."""
    head, spouse = config.by_wave.reference_person, config.by_wave.spouse
    return (
        ("head_race", 1968, head.race3),
        ("marital", 1968, head.marital_status),
        ("wife_race", 1985, spouse.race3),
    )


def test_family_variables_waves_and_ends():
    lists = family_lists(load_psid_panel(CONFIG))

    for name, first, by_year in lists:
        assert sorted(by_year) == [y for y in YEARS if y >= first], name
    assert [(by_year[first], by_year[2023]) for _, first, by_year in lists] == [
        ("V181", "ER85121"),
        ("V239", "ER85782"),
        ("V12293", "ER84994"),
    ]


def test_family_variables_are_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)

    for _, _, by_year in family_lists(config):
        for year, variable in by_year.items():
            file = bronze[config.waves.family_file[year]]
            assert variable in file.variables, year
            assert variable not in file.decimals, year


def test_annual_hours_and_wild_codes():
    labor = load_psid_panel(CONFIG).labor
    head, spouse = labor.annual_hours.reference_person, labor.annual_hours.spouse

    assert (head[1968], head[1993], head[2023]) == ("V47", "V21634", "ER85436")
    assert (spouse[1968], spouse[1976], spouse[2023]) == ("V53", "V4344", "ER85457")
    assert labor.wild_codes == {
        1994: {"ER4107": 6730, "ER4095": 3120, "ER4105": 5200},
        1996: {"ER9187": 7800, "ER9186": 3744},
        1997: {"ER10086": 4},
        1999: {"ER16470": 3380},
        2001: {"ER20398": 3880},
        2007: {"ER40875": (1339, 1428)},
        2009: {"ER46765": 1560},
    }
    assert labor.wild_values(2007, "ER40875") == (1339, 1428)
    assert labor.wild_values(2009, "ER46765") == (1560,)
    assert labor.wild_values(2005, "ER27885") == ()


def test_overtime_and_extra_hours_of_the_check():
    labor = load_psid_panel(CONFIG).labor
    head, spouse = labor.overtime.reference_person, labor.overtime.spouse

    assert (head[1994], head[2023], spouse[2021]) == ("ER4094", "ER85434", "ER81601")
    extra = labor.extra_hours
    assert (extra.reference_person[1994], extra.spouse[2001]) == ("ER4095", "ER20409")
    assert set(extra.spouse) == {1994, 1995, 1996, 1997, 1999, 2001}


def test_overtime_and_extra_hours_are_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)

    for by_role in (config.labor.overtime, config.labor.extra_hours):
        for _, by_year in by_role:
            for year, variable in by_year.items():
                file = bronze[config.waves.family_file[year]]
                assert variable in file.variables, year
                assert variable not in file.decimals, year


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_overtime_and_extra_hours_have_the_concept_of_their_labels():
    config = load_psid_panel(CONFIG)
    concepts = {"overtime": r"OVERTIME", "extra_hours": r"EXTRA JOB"}

    for name, concept in concepts.items():
        for role, by_year in getattr(config.labor, name):
            for year, variable in by_year.items():
                label = setup_labels(config.waves.family_file[year])[variable]
                assert re.search(concept, label), (year, variable)
                of_spouse = bool(re.search(r"WIFE|\bWF\b|SPOUSE|\bSP\b", label))
                assert of_spouse == (role == "spouse"), (year, variable)


def test_annual_hours_are_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)

    for _, by_year in config.labor.annual_hours:
        for year, variable in by_year.items():
            file = bronze[config.waves.family_file[year]]
            assert variable in file.variables, year
            assert variable not in file.decimals, year


def test_weeks_and_weekly_hours_from_1994():
    labor = load_psid_panel(CONFIG).labor
    waves = {*range(1994, 1998), *range(1999, 2024, 2)}

    for by_role in (labor.weeks, labor.weekly_hours):
        for role, by_year in by_role:
            assert set(by_year) == waves, role
    assert (labor.weeks.reference_person[1994], labor.weeks.spouse[2023]) == (
        "ER4092",
        "ER85451",
    )
    hours = labor.weekly_hours
    assert (hours.reference_person[2019], hours.spouse[2019]) == ("ER77251", "ER77272")


def test_weeks_and_weekly_hours_are_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)

    for by_role, has_decimal in (
        (config.labor.weeks, True),
        (config.labor.weekly_hours, False),
    ):
        for _, by_year in by_role:
            for year, variable in by_year.items():
                file = bronze[config.waves.family_file[year]]
                assert variable in file.variables, year
                # The weeks of 2019 are whole.
                decimal = has_decimal and year != 2019
                assert (variable in file.decimals) == decimal, year


def test_the_waves_of_the_questions_at_the_interview():
    config = load_psid_panel(CONFIG)
    labor = config.labor
    status, worker = labor.employment_code, labor.self_employment
    job = labor.current_main_job

    assert set(status.reference_person) == set(range(1968, 1980))
    assert status.spouse == {1976: "V4841", 1979: "V6591"}
    assert (status.reference_person[1968], status.reference_person[1979]) == (
        "V196",
        "V6492",
    )
    assert (worker.reference_person[1968], worker.spouse[2023]) == ("V198", "ER82505")
    assert sorted(worker.spouse)[:3] == [1976, 1979, 1980]
    assert min(job.reference_person) == min(job.spouse) == 2003
    assert (job.reference_person[2003], job.spouse[2023]) == ("ER21128", "ER82483")
    individual = config.by_wave.individual.employment_code
    assert (min(individual), individual[1980], individual[2023]) == (
        1980,
        "ER30323",
        "ER35116",
    )


def test_the_head_variables_come_before_the_spouse_ones():
    # Every family file has the section of the head before the one of the spouse.
    labor = load_psid_panel(CONFIG).labor

    for by_role in (
        labor.employment_code,
        labor.self_employment,
        labor.current_main_job,
    ):
        for year, spouse in by_role.spouse.items():
            head = by_role.reference_person[year]
            assert head.rstrip("0123456789") == spouse.rstrip("0123456789"), year
            assert int(head.lstrip("ERV")) < int(spouse.lstrip("ERV")), year


def test_the_questions_at_the_interview_are_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)
    labor = config.labor

    for by_role in (
        labor.employment_code,
        labor.self_employment,
        labor.current_main_job,
    ):
        for _, by_year in by_role:
            for year, variable in by_year.items():
                file = bronze[config.waves.family_file[year]]
                assert variable in file.variables, year
                assert variable not in file.decimals, year
    for variable in config.by_wave.individual.employment_code.values():
        assert variable in bronze["IND2023ER"].variables


def test_the_spouse_checkpoint_of_1994_to_1996_is_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)
    checkpoint = config.labor.spouse_in_fu_checkpoint

    assert checkpoint == {1994: "ER3475", 1995: "ER6476", 1996: "ER8593"}
    for year, variable in checkpoint.items():
        file = bronze[config.waves.family_file[year]]
        assert variable in file.variables, year
        assert variable not in file.decimals, year


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_the_questions_at_the_interview_have_the_concept_of_their_labels():
    config = load_psid_panel(CONFIG)
    concepts = {
        "employment_code": r"EMP|WORKING NOW",
        "self_employment": r"SELF",
        "current_main_job": r"MAIN JOB",
    }

    for name, concept in concepts.items():
        for role, by_year in getattr(config.labor, name):
            for year, variable in by_year.items():
                label = setup_labels(config.waves.family_file[year])[variable]
                assert re.search(concept, label), (year, variable, label)
    individual = setup_labels("IND2023ER")
    for year, variable in config.by_wave.individual.employment_code.items():
        label = individual[variable]
        assert re.search(rf"EMPL.*\b{year % 100:02d}$", label), (year, label)


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_weeks_and_weekly_hours_have_the_concept_of_their_labels():
    config = load_psid_panel(CONFIG)
    concepts = {"weeks": r"WEEKS|WKS", "weekly_hours": r"WEEKLY|WKLY"}

    for name, concept in concepts.items():
        for role, by_year in getattr(config.labor, name):
            for year, variable in by_year.items():
                label = setup_labels(config.waves.family_file[year])[variable]
                assert re.search(concept, label), (year, variable)
                of_spouse = bool(re.search(r"WIFE|\bWF\b|SPOUSE|\bSP\b", label))
                assert of_spouse == (role == "spouse"), (year, variable)


def test_accuracy_variables_and_codes():
    labor = load_psid_panel(CONFIG).labor

    for role, by_year in labor.accuracy:
        counts = {year: len(names) for year, names in by_year.items()}
        # The total to 1984, then its parts; nothing on the total 1993-2007.
        assert counts == {
            **dict.fromkeys(range(1968, 1985), 1),
            **dict.fromkeys(range(1985, 1993), 3),
            **dict.fromkeys(range(2009, 2024, 2), 3),
        }, role
    head, spouse = labor.accuracy.reference_person, labor.accuracy.spouse
    assert (head[1968], spouse[1976]) == (("V48",), ("V4345",))
    assert head[1985] == ("V11141", "V11143", "V11145")
    assert spouse[2021] == ("ER81598", "ER81600", "ER81602")
    codes = {y: labor.assigned_codes(y) for y in (1968, 1969, 1992, 1993, 2007, 2009)}
    assert codes == {
        1968: (1, 2, 5),
        1969: (1, 2),
        1992: (1, 2),
        1993: (),
        2007: (),
        2009: (1, 2, 3, 4, 5),
    }


def test_accuracy_variables_are_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)

    for _, by_year in config.labor.accuracy:
        for year, variables in by_year.items():
            file = bronze[config.waves.family_file[year]]
            assert set(variables) <= set(file.variables), year


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_accuracy_variables_have_accuracy_labels():
    config = load_psid_panel(CONFIG)

    for role, by_year in config.labor.accuracy:
        for year, variables in by_year.items():
            labels = setup_labels(config.waves.family_file[year])
            for variable in variables:
                label = labels[variable]
                assert re.match(r"ACC", label), (year, variable)
                of_spouse = bool(re.search(r"WIFE|\bWF\b|SPOUSE|\bSP\b", label))
                assert of_spouse == (role == "spouse"), (year, variable)


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_annual_hours_have_the_concept_of_their_labels():
    config = load_psid_panel(CONFIG)
    hours = config.labor.annual_hours

    for year, file in config.waves.family_file.items():
        labels = setup_labels(file)
        for variable, of_spouse in (
            (hours.reference_person[year], False),
            (hours.spouse[year], True),
        ):
            label = labels[variable]
            assert re.search(r"HRS|HOURS", label), year
            assert not re.search(r"^ACC|WEEKLY|OVERTIME|EXTRA JOB", label), year
            assert bool(re.search(r"WIFE|\bWF\b|SPOUSE", label)) == of_spouse, year


# The first mention of race, where the label says which.
MENTION = r"( \(1 MEN\)| 1|-1ST MENTION|-MENTION 1)"


def family_label(name, year):
    if name == "marital":
        # A year in the label must be the wave.
        return rf"({year} )?MAR(ITAL)? STATUS(-HD|-GENERATED| +G1| {year})?"
    if name == "wife_race":
        return rf"[A-Z0-9/]+ RACE OF (WIFE|WF|SPOUSE).*{MENTION}"
    if year < 1985:
        return r"RACE( \(FROM 1972( INT| DATA)?\))?"
    return rf"[A-Z0-9/]+ RACE OF (HEAD|HD|REFERENCE PERSON).*{MENTION}"


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_family_variables_have_the_concept_of_their_labels():
    config = load_psid_panel(CONFIG)
    labels = {
        year: setup_labels(file) for year, file in config.waves.family_file.items()
    }

    for name, _, by_year in family_lists(config):
        for year, variable in by_year.items():
            expected = family_label(name, year)
            assert re.fullmatch(expected, labels[year][variable]), (name, year)


def education_variables(config):
    """Name -> wave -> variable of the family file for the education of each role."""
    education = config.education
    return {
        "head_checkpoint": education.checkpoint.reference_person,
        "wife_checkpoint": education.checkpoint.spouse,
        "head_ged": education.ged.reference_person,
        "wife_ged": education.ged.spouse,
        "wife_interview": education.wife_interview,
        "head_high_school": education.school_dates.high_school.reference_person,
        "wife_high_school": education.school_dates.high_school.spouse,
        "head_last_college": education.school_dates.last_college.reference_person,
        "wife_last_college": education.school_dates.last_college.spouse,
        "head_degree": education.school_dates.degree.reference_person,
        "wife_degree": education.school_dates.degree.spouse,
    }


def test_education_variables_are_in_the_bronze_lists():
    bronze = load_psid_variables(BRONZE)
    config = load_psid_panel(CONFIG)

    for by_year in education_variables(config).values():
        for year, variable in by_year.items():
            assert variable in bronze[config.waves.family_file[year]].variables
    module = config.education.module
    individual = {module.grade, module.ged, config.education.school_dates.module}
    assert individual <= set(bronze["IND2023ER"].variables)


def test_the_waves_of_a_ged():
    config = load_psid_panel(CONFIG)

    assert sorted(config.education.ged.reference_person) == [*range(1985, 1991)]
    assert sorted(config.education.ged.spouse) == [*range(1985, 1991)]


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_education_variables_have_the_concept_of_their_labels():
    config = load_psid_panel(CONFIG)
    concepts = {
        "head_checkpoint": r".*(NEW HEAD|NEW HD).*",
        "wife_checkpoint": r".*(NEW WIFE|WTR WIFE|NEW W/'W'|NEW WF).*",
        "head_ged": r"(G36|L34|M34) WTR GRADUATED HS( HD)?",
        "wife_ged": r"(N36|K21|L21) WTR GRADUATED HS( WF)?",
        "wife_interview": r"EDUCATION-WF A13",
        "head_high_school": r"(G37|L45) YR GRADUATED HS(-HD)?",
        "wife_high_school": r"(N37|K45) YR GRADUATED HS(-WF)?",
        "head_last_college": r"(G44|L52) YR LAST ATTEND(ED)? COLL(EGE)?(-HD)?",
        "wife_last_college": r"(N44|K52) YR LAST ATTEND(ED)? COLL(EGE)?(-WF)?",
        "head_degree": r"(G50|L58) YR RECD COLL(EGE)? DEG(REE)?(-HD)?",
        "wife_degree": r"(N50|K58) YR RECD COLL(EGE)? DEG(REE)?(-WF)?",
    }

    for name, by_year in education_variables(config).items():
        for year, variable in by_year.items():
            label = setup_labels(config.waves.family_file[year])[variable]
            label = " ".join(label.split())
            assert re.fullmatch(concepts[name], label), (name, year)
    labels = setup_labels("IND2023ER")
    module = config.education.module
    assert labels[module.grade].startswith("M10 HIGHEST GRADE")
    assert labels[module.ged].startswith("M11A RECEIVED GED")
    school = labels[config.education.school_dates.module]
    assert school.startswith("M7 YEAR LAST ATTENDED SCHOOL")


def family_of(config, who="reference_person", name="race3"):
    return config["by_wave"][who][name]


def rename_key(mapping, old, new):
    mapping[new] = mapping.pop(old)


def age_of(config):
    return config["by_wave"]["individual"]["age"]


EXTRA = "Extra inputs are not permitted"
REQUIRED_FIELD = "Field required"
EMPTY_NAME = "String should have at least 1 character"
NO_ITEM = "Tuple should have at least 1 item"


def reserved(name):
    return f"person: reserved names ['{name}']"


# The change and a part of the message of the one rule it breaks.
BROKEN = {
    "unknown top key": (lambda c: c.update(sample={}), f"sample\n  {EXTRA}"),
    "unknown name": (
        lambda c: c["waves"].update(weight={1968: "ER30019"}),
        f"waves.weight\n  {EXTRA}",
    ),
    "no ER30001": (
        lambda c: c["person"].pop("ER30001"),
        "person: missing ['ER30001']",
    ),
    "no ER30002": (
        lambda c: c["person"].pop("ER30002"),
        "person: missing ['ER30002']",
    ),
    "empty person variable": (
        lambda c: c["person"].update(sex=""),
        f"person.sex\n  {EMPTY_NAME}",
    ),
    "person variable not a string": (
        lambda c: c["person"].update(sex=1),
        "person.sex\n  Input should be a valid string",
    ),
    "name of a wave": (
        lambda c: c["person"].update(family_number="X"),
        reserved("family_number"),
    ),
    "name the panel makes": (
        lambda c: c["person"].update(role="X"),
        reserved("role"),
    ),
    "name in another case": (
        lambda c: c["person"].update(Weight_Long="X"),
        reserved("Weight_Long"),
    ),
    "unknown band key": (
        lambda c: c["roles"][0].update(head=[1]),
        f"roles.0.head\n  {EXTRA}",
    ),
    "unknown sample": (
        lambda c: rename_key(c["samples"], "seo", "seo_"),
        "samples.seo_.[key]\n  Input should be",
    ),
    "missing sample": (
        lambda c: c["samples"].pop("latino"),
        "Dictionary should have at least 5 items",
    ),
    "missing wave": (
        lambda c: c["waves"]["relation_code"].pop(1999),
        "relation_code: missing waves [1999], extra []",
    ),
    "missing 1968": (
        lambda c: c["waves"]["weight_long"].pop(1968),
        "weight_long: missing waves [1968], extra []",
    ),
    "sequence in 1968": (
        lambda c: c["waves"]["sequence_number"].update({1968: "X"}),
        "sequence_number: missing waves [], extra [1968]",
    ),
    "cross in 1996": (
        lambda c: c["waves"]["weight_cross"].update({1996: "X"}),
        "weight_cross: missing waves [], extra [1996]",
    ),
    "no cross in 1997": (
        lambda c: c["waves"]["weight_cross"].pop(1997),
        "weight_cross: missing waves [1997], extra []",
    ),
    "even year": (
        lambda c: c["waves"]["family_id"].update({1998: "X"}),
        "family_id: missing waves [], extra [1998]",
    ),
    "variable twice": (
        lambda c: c["waves"]["family_id"].update({1969: "ER30043"}),
        "duplicate names: ['ER30043']",
    ),
    "person twice": (
        lambda c: c["person"].update(cluster="ER31996"),
        "duplicate names: ['ER31996']",
    ),
    "code twice": (
        lambda c: c["roles"][3]["spouse"].append(20),
        "duplicate codes: [20]",
    ),
    "both roles": (
        lambda c: c["roles"][3]["spouse"].append(10),
        "duplicate codes: [10]",
    ),
    # An empty `spouse` breaks the subset rule too; the field rule comes first.
    "no spouse code": (
        lambda c: c["roles"][0].update(spouse=[]),
        f"roles.0.spouse\n  {NO_ITEM}",
    ),
    "samples overlap": (
        lambda c: c["samples"].update(src=[1, 3001]),
        "empty or overlapping sample range at 3001",
    ),
    "empty sample": (
        lambda c: c["samples"].update(src=[2930, 1]),
        "empty or overlapping sample range at 2930",
    ),
    "bands overlap": (
        lambda c: c["roles"][1].update(last=1983),
        "wave 1983 has 2 role bands",
    ),
    "wave without band": (
        lambda c: c["roles"][3].update(first=2019),
        "wave 2017 has 0 role bands",
    ),
    "reversed band": (
        lambda c: c["roles"].append(
            {
                "first": 1999,
                "last": 1998,
                "reference_person": [1],
                "spouse": [2],
                "spouse_record": [2],
            }
        ),
        "band ends before it starts: 1999",
    ),
    "no by_wave": (lambda c: c.pop("by_wave"), f"by_wave\n  {REQUIRED_FIELD}"),
    "unknown group": (
        lambda c: c["by_wave"].update(spouses={}),
        f"by_wave.spouses\n  {EXTRA}",
    ),
    "unknown name by wave": (
        lambda c: c["by_wave"]["individual"].update(height={}),
        f"by_wave.individual.height\n  {EXTRA}",
    ),
    "panel name by wave": (
        lambda c: c["by_wave"]["individual"].update(role={}),
        f"by_wave.individual.role\n  {EXTRA}",
    ),
    "unknown year by wave": (
        lambda c: age_of(c).update({1998: "X"}),
        "age: unknown waves [1998]",
    ),
    "empty variable by wave": (
        lambda c: age_of(c).update({1968: ""}),
        f"by_wave.individual.age.1968\n  {EMPTY_NAME}",
    ),
    "variable twice by wave": (
        lambda c: age_of(c).update({1969: "ER30004"}),
        "duplicate variables: ['ER30004']",
    ),
    "variable of a wave by wave": (
        lambda c: age_of(c).update({1969: "ER30021"}),
        "duplicate variables: ['ER30021']",
    ),
    "variable of a person by wave": (
        lambda c: age_of(c).update({1969: "ER32000"}),
        "duplicate variables: ['ER32000']",
    ),
    "name by wave as person": (
        lambda c: c["person"].update(age="X"),
        reserved("age"),
    ),
    "flag as person": (
        lambda c: c["person"].update(_prov_age_missing="X"),
        reserved("_prov_age_missing"),
    ),
    "education as person": (
        lambda c: c["person"].update(educ_years="X"),
        reserved("educ_years"),
    ),
    "no reference_person": (
        lambda c: c["by_wave"].pop("reference_person"),
        f"by_wave.reference_person\n  {REQUIRED_FIELD}",
    ),
    "no spouse": (
        lambda c: c["by_wave"].pop("spouse"),
        f"by_wave.spouse\n  {REQUIRED_FIELD}",
    ),
    "no marital list": (
        lambda c: c["by_wave"]["reference_person"].pop("marital_status"),
        f"by_wave.reference_person.marital_status\n  {REQUIRED_FIELD}",
    ),
    "unknown family name": (
        lambda c: c["by_wave"]["spouse"].update(marital_status={}),
        f"by_wave.spouse.marital_status\n  {EXTRA}",
    ),
    "unknown family year": (
        lambda c: family_of(c).update({1998: "X"}),
        "race3: unknown waves [1998]",
    ),
    "empty family variable": (
        lambda c: family_of(c).update({1968: ""}),
        f"by_wave.reference_person.race3.1968\n  {EMPTY_NAME}",
    ),
    "head race lacks a wave": (
        lambda c: family_of(c).pop(1999),
        "race3: missing waves [1999]",
    ),
    "marital lacks 1968": (
        lambda c: family_of(c, name="marital_status").pop(1968),
        "marital_status: missing waves [1968]",
    ),
    "wife race lacks 1985": (
        lambda c: family_of(c, "spouse").pop(1985),
        "race3: missing waves [1985]",
    ),
    "wife race lacks 2023": (
        lambda c: family_of(c, "spouse").pop(2023),
        "race3: missing waves [2023]",
    ),
    "family variable twice in a list": (
        lambda c: family_of(c).update({1969: "V181"}),
        "duplicate variables: ['V181']",
    ),
    "family variable in two lists": (
        lambda c: family_of(c, "spouse").update({1985: "V11938"}),
        "duplicate variables: ['V11938']",
    ),
    "no spouse_record": (
        lambda c: c["roles"][0].pop("spouse_record"),
        f"roles.0.spouse_record\n  {REQUIRED_FIELD}",
    ),
    "empty spouse_record": (
        lambda c: c["roles"][0].update(spouse_record=[]),
        f"roles.0.spouse_record\n  {NO_ITEM}",
    ),
    "record code not a spouse": (
        lambda c: c["roles"][2].update(spouse_record=[20, 9]),
        "spouse_record holds a code not in spouse: 1983",
    ),
    "first-year code not a spouse": (
        lambda c: c["roles"][2].update(spouse_first_year=[88, 9]),
        "spouse_first_year holds a code not in spouse: 1983",
    ),
    "race as person": (
        lambda c: c["person"].update(race3="X"),
        reserved("race3"),
    ),
    "marital as person": (
        lambda c: c["person"].update(marital_status="X"),
        reserved("marital_status"),
    ),
    "race flag as person": (
        lambda c: c["person"].update(_prov_race3_missing="X"),
        reserved("_prov_race3_missing"),
    ),
    "marital flag as person": (
        lambda c: c["person"].update(_prov_marital_status_missing="X"),
        reserved("_prov_marital_status_missing"),
    ),
    "reported race as person": (
        lambda c: c["person"].update(race3_reported="X"),
        reserved("race3_reported"),
    ),
    "latino mark as person": (
        lambda c: c["person"].update(_latino_answer="X"),
        reserved("_latino_answer"),
    ),
    "latino waves overlap": (
        lambda c: c["repair"]["latino_race"][1].update(first=1984),
        "latino_race: empty or overlapping waves at 1984",
    ),
    "latino code of white": (
        lambda c: c["repair"]["latino_race"][0].update(code=1),
        "repair.latino_race.0.code",
    ),
    "copy years reversed": (
        lambda c: c["repair"].update(race_copy_years=[1984, 1973]),
        "race_copy_years: ends before it starts: 1984",
    ),
    "max age above 125": (
        lambda c: c["repair"].update(max_age=126),
        "repair.max_age",
    ),
    "max age below 1": (
        lambda c: c["repair"].update(max_age=0),
        "repair.max_age",
    ),
    # An option of a research, not of the shared table (D-163).
    "option of a research": (
        lambda c: c["repair"].update(corrected_from=2),
        "repair.corrected_from",
    ),
    "education wave in no list": (
        lambda c: c["education"]["checkpoint"]["spouse"].pop(1977),
        "education spouse: not in exactly one list: [1977]",
    ),
    "education wave in two lists": (
        lambda c: c["education"]["asked_all"]["reference_person"].append(1977),
        "education reference_person: not in exactly one list: [1977]",
    ),
    "school dates of one list only": (
        lambda c: c["education"]["school_dates"]["degree"]["spouse"].pop(1985),
        "school_dates spouse: the three lists differ in waves",
    ),
    "school date variable twice": (
        lambda c: c["education"]["school_dates"].update(module="V11947"),
        "duplicate variables: ['V11947']",
    ),
    "school date codes of a wave missing": (
        lambda c: c["education"]["school_dates"]["codes"].pop(1995),
        "school_dates codes: missing or extra waves [1995]",
    ),
    "school date codes reversed": (
        lambda c: c["education"]["school_dates"]["codes"][2009].update(first=2010),
        "school date codes end before they start: 2010",
    ),
    "annual hours of a wave missing": (
        lambda c: c["labor"]["annual_hours"]["spouse"].pop(1969),
        "annual_hours spouse: missing or extra waves [1969]",
    ),
    "annual hours of no wave": (
        lambda c: c["labor"]["annual_hours"]["reference_person"].update({1998: "X"}),
        "annual_hours reference_person: missing or extra waves [1998]",
    ),
    "annual hours variable twice": (
        lambda c: c["labor"]["annual_hours"]["spouse"].update({1968: "V47"}),
        "duplicate variables: ['V47']",
    ),
    "wild code of another wave": (
        lambda c: c["labor"]["wild_codes"].update({1995: {"ER4107": 6730}}),
        "wild_codes 1995: not variables of the wave ['ER4107']",
    ),
    "status from 1980 in the family lists": (
        lambda c: c["labor"]["employment_code"]["reference_person"].update(
            {1980: "V7095"}
        ),
        "employment_code reference_person: missing or extra waves [1980]",
    ),
    "a spouse status wave missing": (
        lambda c: c["labor"]["employment_code"]["spouse"].pop(1979),
        "employment_code spouse: missing or extra waves [1979]",
    ),
    "a self employment wave missing": (
        lambda c: c["labor"]["self_employment"]["reference_person"].pop(1968),
        "self_employment reference_person: missing or extra waves [1968]",
    ),
    "a spouse self employment in 1977": (
        lambda c: c["labor"]["self_employment"]["spouse"].update({1977: "X"}),
        "self_employment spouse: missing or extra waves [1977]",
    ),
    "a main job before 2003": (
        lambda c: c["labor"]["current_main_job"]["spouse"].update({2001: "X"}),
        "current_main_job spouse: missing or extra waves [2001]",
    ),
    "a spouse checkpoint wave missing": (
        lambda c: c["labor"]["spouse_in_fu_checkpoint"].pop(1995),
        "spouse_in_fu_checkpoint: missing or extra waves [1995]",
    ),
    "a spouse checkpoint in 1997": (
        lambda c: c["labor"]["spouse_in_fu_checkpoint"].update({1997: "X"}),
        "spouse_in_fu_checkpoint: missing or extra waves [1997]",
    ),
    "a spouse checkpoint variable twice": (
        lambda c: c["labor"]["spouse_in_fu_checkpoint"].update({1994: "ER4107"}),
        "duplicate variables: ['ER4107']",
    ),
    "an individual status wave missing": (
        lambda c: c["by_wave"]["individual"]["employment_code"].pop(2023),
        "employment_code: missing or extra waves [2023]",
    ),
    "an individual status in 1979": (
        lambda c: c["by_wave"]["individual"]["employment_code"].update(
            {1979: "ER30293"}
        ),
        "employment_code: missing or extra waves [1979]",
    ),
    "a status variable twice": (
        lambda c: c["labor"]["self_employment"]["spouse"].update({1976: "V4461"}),
        "duplicate variables: ['V4461']",
    ),
    "hours column as person": (
        lambda c: c["person"].update(annual_hours="X"),
        reserved("annual_hours"),
    ),
    "hours flag as person": (
        lambda c: c["person"].update(_prov_annual_hours_missing="X"),
        reserved("_prov_annual_hours_missing"),
    ),
    "a person variable named as the status of the hours": (
        lambda c: c["person"].update(_prov_annual_hours="X"),
        reserved("_prov_annual_hours"),
    ),
    "an accuracy wave is missing": (
        lambda c: c["labor"]["accuracy"]["spouse"].pop(1985),
        "accuracy spouse: missing or extra waves [1985]",
    ),
    "accuracy variables in a wave without codes": (
        lambda c: c["labor"]["accuracy"]["reference_person"].update({1993: ["X"]}),
        "accuracy reference_person: missing or extra waves [1993]",
    ),
    "one variable as hours and as accuracy": (
        lambda c: c["labor"]["accuracy"]["spouse"].update({1968: ["V47"]}),
        "duplicate variables: ['V47']",
    ),
    "weeks of a wave missing": (
        lambda c: c["labor"]["weeks"]["spouse"].pop(1994),
        "weeks spouse: missing or extra waves [1994]",
    ),
    "weeks before 1994": (
        lambda c: c["labor"]["weeks"]["reference_person"].update({1993: "X"}),
        "weeks reference_person: missing or extra waves [1993]",
    ),
    "weekly hours of a wave missing": (
        lambda c: c["labor"]["weekly_hours"]["reference_person"].pop(2023),
        "weekly_hours reference_person: missing or extra waves [2023]",
    ),
    "weekly hours of no wave": (
        lambda c: c["labor"]["weekly_hours"]["spouse"].update({1998: "X"}),
        "weekly_hours spouse: missing or extra waves [1998]",
    ),
    "one variable as weeks and as weekly hours": (
        lambda c: c["labor"]["weekly_hours"]["spouse"].update({1994: "ER4092"}),
        "duplicate variables: ['ER4092']",
    ),
    "overtime of a wave missing": (
        lambda c: c["labor"]["overtime"]["spouse"].pop(2023),
        "overtime spouse: missing or extra waves [2023]",
    ),
    "extra hours of 2001 missing": (
        lambda c: c["labor"]["extra_hours"]["spouse"].pop(2001),
        "extra_hours spouse: missing or extra waves [2001]",
    ),
    "extra hours from 2003": (
        lambda c: c["labor"]["extra_hours"]["reference_person"].update({2003: "X"}),
        "extra_hours reference_person: missing or extra waves [2003]",
    ),
    "one variable as overtime and as extra hours": (
        lambda c: c["labor"]["extra_hours"]["spouse"].update({1994: "ER4094"}),
        "duplicate variables: ['ER4094']",
    ),
    "wild part code of another wave": (
        lambda c: c["labor"]["wild_codes"].update({2009: {"ER40875": [1339, 1428]}}),
        "wild_codes 2009: not variables of the wave ['ER40875']",
    ),
    "weeks column as person": (
        lambda c: c["person"].update(weeks_worked="X"),
        reserved("weeks_worked"),
    ),
    "education wave without a variable": (
        lambda c: c["education"]["first_or_changed"]["spouse"].append(1969),
        "education spouse: not in exactly one list: [1969]",
    ),
}


@pytest.mark.parametrize(("breaks", "message"), BROKEN.values(), ids=BROKEN)
def test_malformed_config_is_a_value_error(tmp_path, breaks, message):
    payload = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    breaks(payload)
    path = tmp_path / "panel.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")

    with pytest.raises(ValueError, match=re.escape(message)):
        load_psid_panel(path)


@pytest.mark.parametrize(
    "name",
    [
        "survey_year",
        "income_year",
        "person_id",
        "fu_status",
        "role",
        "sample",
        "family_file",
        "family_number",
        "family_id",
        "sequence_number",
        "relation_code",
        "weight_long",
        "weight_cross",
        "SAMPLE",
    ],
)
def test_a_reserved_person_name_is_a_value_error(tmp_path, name):
    payload = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    payload["person"][name] = "X"
    path = tmp_path / "panel.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="reserved names"):
        load_psid_panel(path)


def test_person_needs_only_the_two_numbers(tmp_path):
    payload = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    payload["person"] = {"ER30001": "ER30001", "ER30002": "ER30002", "sex": "X"}
    path = tmp_path / "panel.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")

    assert load_psid_panel(path).person == payload["person"]


@pytest.mark.parametrize(
    "line",
    ["    1968: V3", "  src: [1, 2930]", "  stratum: ER31996"],
)
def test_a_key_written_twice_is_a_value_error(tmp_path, line):
    text = CONFIG.read_text(encoding="utf-8")
    start = text.index(line)
    end = text.index("\n", start) + 1
    path = tmp_path / "panel.yaml"
    path.write_text(text[:end] + text[start:end] + text[end:], encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate keys"):
        load_psid_panel(path)
