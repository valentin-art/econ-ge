"""PSID labor supply of reference persons and spouses, one wave at a time (D-165).

`_prov_annual_hours_missing` is true where the person has a source variable and it gives
no value; false for a person without a source.
`_prov_annual_hours` is `reported`, `assigned` or `unknown` (D-166), null without hours.
`_prov_weeks_worked_missing` and `_prov_usual_hours_missing` are read as the first one, and
are false in a wave without the variable; 0 usual hours are not missing (D-167).
`_prov_employment_status_missing` (D-169) and `_prov_self_employment_missing` (D-170)
are true where a person with the variable has a code that gives no value, 0 excepted.
0 hours or weeks of a spouse at checkpoint 5 are missing, and so flagged (D-175).
"""

from collections.abc import Sequence

import polars as pl

from src.cleaning.psid_demographics import is_head, is_spouse_with_record
from src.config.psid_panel import LaborRules, PsidPanelConfig

# From 1976 the list has eight codes; before it, the six of `employment_status` (D-169).
_STATUS_FROM_1976 = {1: 1, 2: 1, 3: 2, 4: 3, 5: 3, 6: 4, 7: 5, 8: 6}
_MAIN_JOB_CODES = (0, 1, 2, 3)


def _not_asked(spouse: pl.Expr) -> pl.Expr:
    """Spouses the checkpoint puts outside the family unit: their 0 may be unasked."""
    return spouse & pl.col("spouse_in_fu_checkpoint").eq_missing(5)


def add_annual_hours(
    people: pl.DataFrame,
    year: int,
    rules: LaborRules,
    spouse_record: Sequence[int],
    max_hours: int,
) -> pl.DataFrame:
    """`annual_hours` of 0 to `max_hours`; a wild code of the wave is missing."""
    head, spouse = is_head(), is_spouse_with_record(spouse_record)

    def hours(role: str) -> pl.Expr:
        code = pl.col(f"{role}_annual_hours")
        wild = rules.wild_values(year, getattr(rules.annual_hours, role)[year])
        return pl.when(code.is_between(0, max_hours) & ~code.is_in(wild)).then(code)

    assigned = rules.assigned_codes(year)

    def status(role: str) -> pl.Expr:
        # `_accuracy_<i>`: the i-th accuracy variable of the wave, joined by the panel.
        names = getattr(rules.accuracy, role).get(year, ())
        if not names:
            return pl.lit("unknown")
        codes = [pl.col(f"{role}_accuracy_{i}") for i in range(len(names))]
        return (
            pl.when(pl.any_horizontal([c.is_in(assigned) for c in codes]))
            .then(pl.lit("assigned"))
            .when(pl.all_horizontal([c == 0 for c in codes]))
            .then(pl.lit("reported"))
            .otherwise(pl.lit("unknown"))
        )

    value = (
        pl.when(head)
        .then(hours("reference_person"))
        .when(spouse)
        .then(hours("spouse"))
        .cast(pl.Int64)
    )
    value = pl.when(_not_asked(spouse) & (value == 0)).then(None).otherwise(value)
    how = pl.when(head).then(status("reference_person")).otherwise(status("spouse"))
    return people.with_columns(
        annual_hours=value,
        _prov_annual_hours_missing=value.is_null() & (head | spouse),
        _prov_annual_hours=pl.when(value.is_not_null()).then(how),
    )


def add_weeks_and_usual_hours(
    people: pl.DataFrame,
    year: int,
    rules: LaborRules,
    spouse_record: Sequence[int],
    full_time_hours: int,
) -> pl.DataFrame:
    """Weeks, usual hours and the full-time flags (D-167, D-168); after `annual_hours`."""
    head, spouse = is_head(), is_spouse_with_record(spouse_record)
    # Both roles have the two variables in the same waves.
    asked = year in rules.weeks.reference_person
    source = (head | spouse) & asked

    def code(name: str) -> pl.Expr:
        return (
            pl.when(head)
            .then(pl.col(f"reference_person_{name}"))
            .when(spouse)
            .then(pl.col(f"spouse_{name}"))
            .cast(pl.Float64)
        )

    weeks, hours = code("weeks"), code("weekly_hours")
    unasked = _not_asked(spouse)
    weeks_worked = pl.when(weeks.is_between(0, 52) & ~(unasked & (weeks == 0))).then(
        weeks
    )
    # 0 is no work, and gives no usual hours, as in the CPS.
    usual_hours = pl.when(hours.is_between(1, 112)).then(hours)
    # From 2003 the PSID asks about all jobs, before about the main ones.
    scheme = "psid_all_jobs" if year >= 2003 else "psid_main_jobs"
    rows = people.with_columns(
        weeks_worked=weeks_worked,
        _prov_weeks_worked_missing=source & weeks_worked.is_null(),
        usual_hours=usual_hours,
        _prov_usual_hours_missing=source
        & usual_hours.is_null()
        & (hours.ne_missing(0) | unasked),
        hours_scheme=pl.when(source).then(pl.lit(scheme, pl.String)),
    )
    return rows.with_columns(
        full_time_year=pl.col("annual_hours") >= full_time_hours,
        full_year=pl.col("weeks_worked") >= 40,
        full_time=pl.col("usual_hours") >= 35,
    )


def add_employment_status(
    people: pl.DataFrame, year: int, rules: LaborRules, spouse_record: Sequence[int]
) -> pl.DataFrame:
    """`employment_code` as delivered, `employment_status` and `nilf` (D-169)."""
    listed = rules.employment_code
    raw: pl.Expr
    if year in listed.reference_person:
        head, spouse = is_head(), is_spouse_with_record(spouse_record)
        source = head | (spouse & (year in listed.spouse))
        raw = (
            pl.when(head)
            .then(pl.col("reference_person_employment_code"))
            .when(source)
            .then(pl.col("spouse_employment_code"))
        )
    else:
        source = pl.col("role").is_not_null()
        raw = pl.when(source).then(pl.col("employment_code"))
    if year >= 1976:
        status = raw.replace_strict(
            _STATUS_FROM_1976, default=None, return_dtype=pl.Int8
        )
    else:
        status = pl.when(raw.is_between(1, 6)).then(raw).cast(pl.Int8)
    return people.with_columns(
        employment_code=raw,
        employment_status=status,
        _prov_employment_status_missing=source & status.is_null() & raw.ne_missing(0),
        nilf=status >= 3,
    )


def add_self_employment(
    people: pl.DataFrame, year: int, rules: LaborRules, spouse_record: Sequence[int]
) -> pl.DataFrame:
    """`self_employment` 1 to 3; from 2003 of a current main job only (D-170)."""
    head, spouse = is_head(), is_spouse_with_record(spouse_record)
    listed = rules.self_employment
    source = head | (spouse & (year in listed.spouse))

    def code(name: str) -> pl.Expr:
        return (
            pl.when(head)
            .then(pl.col(f"reference_person_{name}"))
            .when(source)
            .then(pl.col(f"spouse_{name}"))
        )

    raw = code("self_employment")
    current, odd_job = pl.lit(True), pl.lit(False)
    if year in rules.current_main_job.reference_person:
        job = code("current_main_job")
        current = job.eq_missing(1)
        odd_job = ~job.is_in(_MAIN_JOB_CODES).fill_null(False)
    value = pl.when(current & raw.is_between(1, 3)).then(raw).cast(pl.Int8)
    no_value = current & value.is_null() & raw.ne_missing(0)
    return people.with_columns(
        self_employment=value,
        _prov_self_employment_missing=source & (no_value | odd_job),
    )


def unknown_codes(
    rows: pl.DataFrame,
    family: pl.DataFrame,
    family_number: str,
    holder: pl.Expr,
    variables: Sequence[str],
    allowed: Sequence[int],
) -> list[str]:
    """The `variables` with an empty or not `allowed` code on a `holder`'s record."""
    families = rows.filter(holder)["family_id"]
    records = family.filter(pl.col(family_number).is_in(families.implode()))
    return [
        name
        for name in variables
        if not records[name].is_in(allowed).fill_null(False).all()
    ]


def _share_matched(
    records: pl.DataFrame, parts: Sequence[str], wild: dict[str, tuple[int, ...]]
) -> float:
    """Share of records whose parts give the total, 1 without such records (D-172).

    `parts`: total, weeks, weekly hours, then the hours a year to add.
    """
    total, weeks, weekly, *added = (pl.col(name) for name in parts)
    # 99.9, 999 and 9999 are missing codes.
    complete = pl.all_horizontal(
        total.is_between(1, 5839),
        weeks.is_between(0, 52),
        weekly.is_between(0, 112),
        *(hours != 9999 for hours in added),
        *(~pl.col(name).is_in(wild[name]) for name in parts),
    )
    gap = (weeks * weekly + pl.sum_horizontal(added) - total).abs()
    # The rounding of weeks: half a week where bronze has them whole (2019).
    weeks_rounding = 0.5 if records.schema[parts[1]] == pl.Int64 else 0.05
    within = gap <= 0.5 * weeks + weeks_rounding * weekly + 1
    checked = records.filter(complete).select(within).to_series()
    return int(checked.sum()) / checked.len() if checked.len() else 1.0


def unmatched_hours_totals(
    rows: pl.DataFrame,
    family: pl.DataFrame,
    year: int,
    config: PsidPanelConfig,
    min_share: float,
) -> list[str]:
    """The PSID annual totals of the wave that their parts do not give (D-172)."""
    labor = config.labor
    if year not in labor.overtime.reference_person:
        return []
    record = config.role_band(year).spouse_record
    holders = {"reference_person": is_head(), "spouse": is_spouse_with_record(record)}
    number = config.waves.family_number[year]
    found = []
    for role, holder in holders.items():
        lists = (labor.annual_hours, labor.weeks, labor.weekly_hours, labor.overtime)
        parts = [getattr(by_role, role)[year] for by_role in lists]
        extra = getattr(labor.extra_hours, role)
        if year in extra:
            parts.append(extra[year])
        families = rows.filter(holder)["family_id"]
        records = family.filter(pl.col(number).is_in(families.implode()))
        wild = {name: labor.wild_values(year, name) for name in parts}
        if _share_matched(records, parts, wild) < min_share:
            found.append(parts[0])
    return found


def hours_without_spouse(
    rows: pl.DataFrame,
    family: pl.DataFrame,
    year: int,
    config: PsidPanelConfig,
    max_hours: int,
) -> list[str]:
    """The spouse's annual hours, if a family without such a spouse has them (D-151)."""
    variable = config.labor.annual_hours.spouse[year]
    record = config.role_band(year).spouse_record
    owned = rows.filter(is_spouse_with_record(record))["family_id"]
    hours = pl.col(variable)
    left = family.filter(
        ~pl.col(config.waves.family_number[year]).is_in(owned.implode()),
        hours.is_between(1, max_hours),
        ~hours.is_in(config.labor.wild_values(year, variable)),
    )
    return [variable] if left.height else []


def unknown_labor_codes(
    rows: pl.DataFrame, family: pl.DataFrame, year: int, config: PsidPanelConfig
) -> list[str]:
    """The labor variables of the wave to warn of."""
    record = config.role_band(year).spouse_record
    holders = {"reference_person": is_head(), "spouse": is_spouse_with_record(record)}
    number = config.waves.family_number[year]
    labor = config.labor
    found = []

    def check(role: str, variables: Sequence[str], allowed: Sequence[int]) -> None:
        found.extend(
            unknown_codes(rows, family, number, holders[role], variables, allowed)
        )

    def of_wave(by_year: dict[int, str]) -> list[str]:
        return [by_year[year]] if year in by_year else []

    for role, by_year in labor.accuracy:
        check(role, by_year.get(year, ()), (0, *labor.assigned_codes(year)))
    # 9 is no answer; before 1976 the list ends at 6 (D-169).
    statuses = range(10) if year >= 1976 else (*range(7), 9)
    for role, by_year in labor.employment_code:
        check(role, of_wave(by_year), statuses)
    for role, by_year in labor.self_employment:
        for variable in of_wave(by_year):
            # 8 and 9 give no value in any wave; a wild code is known (D-170).
            wild = labor.wild_values(year, variable)
            check(role, [variable], (0, 1, 2, 3, 8, 9, *wild))
    for role, by_year in labor.current_main_job:
        check(role, of_wave(by_year), _MAIN_JOB_CODES)
    individual = config.by_wave.individual.employment_code
    if year in individual:
        codes = rows.filter(pl.col("role").is_not_null())["employment_code"]
        if not codes.is_in(range(10)).fill_null(False).all():
            found.append(individual[year])
    return found
