"""The PSID panel names, samples and roles, `config/parsing/psid/panel.yaml` (D-21, D-143, D-145)."""

from collections import Counter
from pathlib import Path
from typing import Annotated, ClassVar, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.config.psid_parsing import UniqueKeyLoader

SURVEY_YEARS = (*range(1968, 1998), *range(1999, 2024, 2))
# The columns every panel has, in output order; `person` follows them.
PANEL_COLUMNS = (
    "survey_year",
    "income_year",
    "person_id",
    "family_id",
    "fu_status",
    "sequence_number",
    "relation_code",
    "role",
    "sample",
    "weight_long",
    "weight_cross",
)
# Added after the `person` columns; `sex` is one of those, or follows them.
DEMOGRAPHIC_COLUMNS = (
    "age_reported",
    "birth_year_reported",
    "_prov_age_missing",
    "_prov_sex_missing",
    "educ_code",
    "educ_years_reported",
    "educ_scheme",
    "_prov_educ_years_missing",
    "race3_reported",
    # Not in silver: the repair drops it.
    "_latino_answer",
    "marital_status",
    "_prov_race3_missing",
    "_prov_marital_status_missing",
    # Not in silver either: the repair turns them into the education columns.
    "_educ_value",
    "_educ_asked",
    "_educ_school_year",
)
# After the demographic ones.
LABOR_COLUMNS = (
    "annual_hours",
    "_prov_annual_hours_missing",
    "_prov_annual_hours",
    "weeks_worked",
    "_prov_weeks_worked_missing",
    "usual_hours",
    "_prov_usual_hours_missing",
    "hours_scheme",
    "full_time_year",
    "full_year",
    "full_time",
    "employment_code",
    "employment_status",
    "_prov_employment_status_missing",
    "nilf",
    "self_employment",
    "_prov_self_employment_missing",
)
# Added by the repair over all waves (D-146).
REPAIRED_COLUMNS = (
    "birth_year",
    "age",
    "_prov_age",
    "race3",
    "_prov_race3",
    "educ_answer",
    "educ_school_year",
    "educ_years",
    "educ_group",
    "_prov_educ_years",
    "children_in_family",
)
# The only gaps: 1968 has no sequence number and the cross-section weight starts in 1997.
_FIRST_WAVE = {"sequence_number": 1969, "weight_cross": 1997}


def _check_unique(what: str, items: list) -> None:
    duplicates = sorted(item for item, count in Counter(items).items() if count > 1)
    if duplicates:
        raise ValueError(f"duplicate {what}: {duplicates}")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class WaveVariables(_Strict):
    """Per silver name, survey year -> variable. `family_number` is in the family file."""

    family_file: dict[int, str]
    family_number: dict[int, str]
    family_id: dict[int, str]
    sequence_number: dict[int, str]
    relation_code: dict[int, str]
    weight_long: dict[int, str]
    weight_cross: dict[int, str]

    @model_validator(mode="after")
    def check_waves(self) -> "WaveVariables":
        for name, by_year in self:
            first = _FIRST_WAVE.get(name, SURVEY_YEARS[0])
            expected = {year for year in SURVEY_YEARS if year >= first}
            missing = sorted(expected - set(by_year))
            extra = sorted(set(by_year) - expected)
            if missing or extra:
                raise ValueError(f"{name}: missing waves {missing}, extra {extra}")
        _check_unique("names", [v for _, by_year in self for v in by_year.values()])
        return self


VariableByYear = dict[int, Annotated[str, Field(min_length=1)]]


class _ListsByWave(_Strict):
    """Per silver name, survey year -> variable; every wave from `first` on is needed."""

    first: ClassVar[int | None] = None  # None: a wave may lack one

    @model_validator(mode="after")
    def check_years(self) -> "_ListsByWave":
        for name, by_year in self:
            unknown = sorted(set(by_year) - set(SURVEY_YEARS))
            if unknown:
                raise ValueError(f"{name}: unknown waves {unknown}")
            needed = {y for y in SURVEY_YEARS if self.first and y >= self.first}
            missing = sorted(needed - set(by_year))
            if missing:
                raise ValueError(f"{name}: missing waves {missing}")
        return self


class IndividualByWave(_ListsByWave):
    """Variables of the individual file."""

    age: VariableByYear
    birth_year: VariableByYear
    educ_code: VariableByYear
    employment_code: VariableByYear

    @model_validator(mode="after")
    def check_employment_waves(self) -> "IndividualByWave":
        # Before 1980 the status is in the family file (D-169).
        from_1980 = {y for y in SURVEY_YEARS if y >= 1980}
        odd = sorted(set(self.employment_code) ^ from_1980)
        if odd:
            raise ValueError(f"employment_code: missing or extra waves {odd}")
        return self


class ReferencePersonByWave(_ListsByWave):
    """Variables of the family file about the reference person."""

    first = SURVEY_YEARS[0]
    race3: VariableByYear
    marital_status: VariableByYear


class SpouseByWave(_ListsByWave):
    """Variables of the family file about the spouse."""

    first = 1985
    race3: VariableByYear


class ByWave(_Strict):
    individual: IndividualByWave
    reference_person: ReferencePersonByWave
    spouse: SpouseByWave

    @model_validator(mode="after")
    def check_family_variables(self) -> "ByWave":
        lists = [*self.reference_person, *self.spouse]
        _check_unique("variables", [v for _, years in lists for v in years.values()])
        return self


class RoleVariables(_Strict):
    """Per role of the family file, survey year -> variable."""

    reference_person: VariableByYear
    spouse: VariableByYear


class RoleWaves(_Strict):
    reference_person: tuple[int, ...]
    spouse: tuple[int, ...]


Accuracy = dict[int, Annotated[tuple[str, ...], Field(min_length=1)]]


class RoleAccuracy(_Strict):
    reference_person: Accuracy
    spouse: Accuracy


class AccuracyBand(_Strict):
    """The accuracy codes of an assigned value in the waves `first` to `last`."""

    first: int
    last: int
    assigned: tuple[int, ...] = Field(min_length=1)


class LaborRules(_Strict):
    """Labor supply variables of the family file; annual hours for every wave (D-165)."""

    annual_hours: RoleVariables
    weeks: RoleVariables
    weekly_hours: RoleVariables
    # Parts of the PSID total, read only to check it (D-172).
    overtime: RoleVariables
    extra_hours: RoleVariables
    employment_code: RoleVariables
    self_employment: RoleVariables
    current_main_job: RoleVariables
    # Survey year -> whether the interviewer marked the wife as in the family unit (D-175).
    spouse_in_fu_checkpoint: VariableByYear
    # Wave -> variable -> the codes the codebook calls wild.
    wild_codes: dict[int, dict[str, int | tuple[int, ...]]]
    # Wave -> the accuracy variables of annual hours; none where no band is (D-166).
    accuracy: RoleAccuracy
    accuracy_codes: tuple[AccuracyBand, ...]

    def assigned_codes(self, year: int) -> tuple[int, ...]:
        """Empty in a wave without accuracy codes."""
        bands = (b.assigned for b in self.accuracy_codes if b.first <= year <= b.last)
        return next(bands, ())

    def wild_values(self, year: int, variable: str) -> tuple[int, ...]:
        codes = self.wild_codes.get(year, {}).get(variable, ())
        return (codes,) if isinstance(codes, int) else codes

    @model_validator(mode="after")
    def check_labor(self) -> "LaborRules":
        for role, by_year in self.annual_hours:
            odd = sorted(set(by_year) ^ set(SURVEY_YEARS))
            if odd:
                raise ValueError(f"annual_hours {role}: missing or extra waves {odd}")
        covered = {y for y in SURVEY_YEARS if self.assigned_codes(y)}
        for role, by_year in self.accuracy:
            odd = sorted(set(by_year) ^ covered)
            if odd:
                raise ValueError(f"accuracy {role}: missing or extra waves {odd}")
        from_1994 = {y for y in SURVEY_YEARS if y >= 1994}
        waves = {
            "weeks": from_1994,
            "weekly_hours": from_1994,
            "overtime": from_1994,
            "extra_hours": {y for y in from_1994 if y <= 2001},
        }
        for name, needed in waves.items():
            for role, by_year in getattr(self, name):
                odd = sorted(set(by_year) ^ needed)
                if odd:
                    raise ValueError(f"{name} {role}: missing or extra waves {odd}")
        self._check_interview_waves()
        by_role = (
            self.annual_hours,
            self.weeks,
            self.weekly_hours,
            self.overtime,
            self.extra_hours,
            self.employment_code,
            self.self_employment,
            self.current_main_job,
        )
        listed = [v for lists in by_role for _, y in lists for v in y.values()]
        listed += [v for _, years in self.accuracy for vs in years.values() for v in vs]
        listed += self.spouse_in_fu_checkpoint.values()
        _check_unique("variables", listed)
        for year, codes in self.wild_codes.items():
            lists = (
                *self.annual_hours,
                *self.self_employment,
                *self.overtime,
                *self.extra_hours,
            )
            of_wave = {years.get(year) for _, years in lists}
            stray = sorted(set(codes) - of_wave)
            if stray:
                raise ValueError(
                    f"wild_codes {year}: not variables of the wave {stray}"
                )
        return self

    def _check_interview_waves(self) -> None:
        """The waves of the questions at the interview (D-169, D-170)."""
        spouse = {1976, *(y for y in SURVEY_YEARS if y >= 1979)}
        from_2003 = {y for y in SURVEY_YEARS if y >= 2003}
        expected = {
            "employment_code": (set(range(1968, 1980)), {1976, 1979}),
            "self_employment": (set(SURVEY_YEARS), spouse),
            "current_main_job": (from_2003, from_2003),
        }
        for name, waves in expected.items():
            for (role, by_year), needed in zip(getattr(self, name), waves, strict=True):
                odd = sorted(set(by_year) ^ needed)
                if odd:
                    raise ValueError(f"{name} {role}: missing or extra waves {odd}")
        odd = sorted(set(self.spouse_in_fu_checkpoint) ^ {1994, 1995, 1996})
        if odd:
            raise ValueError(f"spouse_in_fu_checkpoint: missing or extra waves {odd}")


class EducationModule(_Strict):
    """The education module of one wave, in the individual file."""

    year: int
    grade: str = Field(min_length=1)
    ged: str = Field(min_length=1)


class SchoolDateCodes(_Strict):
    """The codes `first` to `last` give the year `code + add`."""

    first: int
    last: int
    add: int = 0

    @model_validator(mode="after")
    def check_codes(self) -> "SchoolDateCodes":
        if self.first > self.last:
            raise ValueError(f"school date codes end before they start: {self.first}")
        return self


class SchoolDates(_Strict):
    """When school ended: per role in the family file, `module` in the individual one."""

    high_school: RoleVariables
    last_college: RoleVariables
    degree: RoleVariables
    module: str = Field(min_length=1)
    codes: dict[int, SchoolDateCodes]


class EducationRules(_Strict):
    """Which education records are own answers, and who has a GED (D-156)."""

    checkpoint: RoleVariables
    asked_all: RoleWaves
    first_or_changed: RoleWaves
    ged: RoleVariables
    wife_interview: VariableByYear
    module: EducationModule
    school_dates: SchoolDates

    @model_validator(mode="after")
    def check_school_dates(self) -> "EducationRules":
        dates = self.school_dates
        lists = (dates.high_school, dates.last_college, dates.degree)
        for role in RoleVariables.model_fields:
            high_school, college, degree = (set(getattr(v, role)) for v in lists)
            if not high_school == college == degree:
                raise ValueError(
                    f"school_dates {role}: the three lists differ in waves"
                )
        variables = [v for by_role in lists for _, y in by_role for v in y.values()]
        _check_unique("variables", [*variables, dates.module])
        dated = {y for by_role in lists for _, years in by_role for y in years}
        odd = sorted(set(dates.codes) ^ (dated | {self.module.year}))
        if odd:
            raise ValueError(f"school_dates codes: missing or extra waves {odd}")
        return self


class RoleBand(_Strict):
    """The relation codes of the waves `first` to `last` (D-142)."""

    first: int
    last: int
    reference_person: tuple[int, ...] = Field(min_length=1)
    spouse: tuple[int, ...] = Field(min_length=1)
    # The spouse codes that own the spouse's data in the family file (D-151).
    spouse_record: tuple[int, ...] = Field(min_length=1)
    # The spouse codes that get no marital status (D-153).
    spouse_first_year: tuple[int, ...] = ()

    @model_validator(mode="after")
    def check_band(self) -> "RoleBand":
        if self.first > self.last:
            raise ValueError(f"band ends before it starts: {self.first}")
        _check_unique("codes", [*self.reference_person, *self.spouse])
        if not set(self.spouse_record) <= set(self.spouse):
            raise ValueError(f"spouse_record holds a code not in spouse: {self.first}")
        if not set(self.spouse_first_year) <= set(self.spouse):
            raise ValueError(
                f"spouse_first_year holds a code not in spouse: {self.first}"
            )
        return self


Sample = Literal["src", "seo", "immigrant_1997", "immigrant_2017", "latino"]


class LatinoRace(_Strict):
    """The race code of a Latino answer in the waves `first` to `last` (D-155)."""

    first: int
    last: int
    # The codes that give `race3` 3; 1 and 2 are white and black.
    code: int = Field(ge=3, le=7)


class RepairRules(_Strict):
    """The rules of the repair between waves (D-148, D-151, D-154, D-155)."""

    max_age: int = Field(ge=1, le=125)
    race_copy_years: tuple[int, int]
    latino_race: tuple[LatinoRace, ...]

    @model_validator(mode="after")
    def check_race_years(self) -> "RepairRules":
        previous = 0
        bands = sorted((band.first, band.last) for band in self.latino_race)
        for first, last in bands:
            if not previous < first <= last:
                raise ValueError(f"latino_race: empty or overlapping waves at {first}")
            previous = last
        first, last = self.race_copy_years
        if first > last:
            raise ValueError(f"race_copy_years: ends before it starts: {first}")
        return self

    def latino_code(self, year: int) -> int | None:
        """None where the list of races of the wave has no Latino answer."""
        codes = (b.code for b in self.latino_race if b.first <= year <= b.last)
        return next(codes, None)


class PsidPanelConfig(_Strict):
    """The whole table; `samples` holds the first and last `ER30001` of each (D-139)."""

    waves: WaveVariables
    by_wave: ByWave
    # Silver name -> individual file variable that does not change between waves.
    person: dict[str, Annotated[str, Field(min_length=1)]]
    education: EducationRules
    repair: RepairRules
    labor: LaborRules
    samples: dict[Sample, tuple[int, int]] = Field(min_length=5)
    roles: tuple[RoleBand, ...]

    @field_validator("person")
    @classmethod
    def check_person(cls, person: dict[str, str]) -> dict[str, str]:
        missing = sorted({"ER30001", "ER30002"} - set(person))
        if missing:
            raise ValueError(f"person: missing {missing}")
        # Such a name would silently overwrite a column of the panel (D-145).
        own = {*PANEL_COLUMNS, *WaveVariables.model_fields}
        own |= {*DEMOGRAPHIC_COLUMNS, *LABOR_COLUMNS, *REPAIRED_COLUMNS}
        reserved = sorted(name for name in person if name.lower() in own)
        if reserved:
            raise ValueError(f"person: reserved names {reserved}")
        _check_unique("names", list(person.values()))
        return person

    @model_validator(mode="after")
    def check_individual_variables(self) -> "PsidPanelConfig":
        family = ("family_file", "family_number")
        listed = {
            v for n, years in self.waves if n not in family for v in years.values()
        }
        # A set: ER30001 is both a wave and a person variable.
        listed |= set(self.person.values())
        by_wave = [v for _, years in self.by_wave.individual for v in years.values()]
        _check_unique("variables", [*listed, *by_wave])
        return self

    @model_validator(mode="after")
    def check_education_waves(self) -> "PsidPanelConfig":
        rules = self.education
        waves = sorted(self.by_wave.individual.educ_code)
        for role in RoleWaves.model_fields:
            listed = [
                *getattr(rules.checkpoint, role),
                *getattr(rules.asked_all, role),
                *getattr(rules.first_or_changed, role),
            ]
            if sorted(listed) != waves:
                odd = sorted(set(listed) ^ set(waves))
                odd += sorted(y for y, count in Counter(listed).items() if count > 1)
                raise ValueError(f"education {role}: not in exactly one list: {odd}")
        return self

    @model_validator(mode="after")
    def check_ranges(self) -> "PsidPanelConfig":
        previous = 0
        for low, high in sorted(self.samples.values()):
            if not previous < low <= high:
                raise ValueError(f"empty or overlapping sample range at {low}")
            previous = high
        for year in SURVEY_YEARS:
            bands = sum(band.first <= year <= band.last for band in self.roles)
            if bands != 1:
                raise ValueError(f"wave {year} has {bands} role bands")
        return self

    def role_band(self, year: int) -> RoleBand:
        return next(band for band in self.roles if band.first <= year <= band.last)


def load_psid_panel(path: Path) -> PsidPanelConfig:
    """Read the panel table.

    Raises:
        ValueError: an unknown key, a duplicate, a gap or overlapping ranges.
    """
    payload = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
    return PsidPanelConfig.model_validate(payload)
