import polars as pl

from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.derived_weights import DerivedWeightsStep


def _context() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


def test_derives_all_three_weighted_products() -> None:
    df = pl.DataFrame({"weight": [100.0], "WKSWORK1": [50.0], "UHRSWORKLY": [40.0]})

    result, report = DerivedWeightsStep(
        "derived_weights", weeks_column="WKSWORK1", hours_column="UHRSWORKLY"
    ).apply(df, _context())

    assert result["wgt_wks"].to_list() == [5000.0]
    assert result["wgt_hrs"].to_list() == [200000.0]
    assert result["wgt_hrs_ft"].to_list() == [4000.0]
    assert report.n_in == 1
    assert report.n_out == 1


def test_default_weeks_column_reads_the_bridged_column_not_wkswork1() -> None:
    # Default weeks_column is weeks_worked (the output of
    # bridge_weeks_aa_cell_means), not the raw WKSWORK1 - a pre-1976 row has
    # WKSWORK1 null but a bridged, non-null weeks_worked.
    df = pl.DataFrame(
        {
            "weight": [100.0],
            "WKSWORK1": [None],
            "weeks_worked": [45.0],
            "usual_hours": [40.0],
        }
    )

    result, _ = DerivedWeightsStep("derived_weights").apply(df, _context())

    assert result["wgt_wks"].to_list() == [4500.0]
    assert result["wgt_hrs"].to_list() == [180000.0]


def test_hours_column_replaces_uhrsworkly() -> None:
    df = pl.DataFrame(
        {
            "weight": [100.0, 100.0],
            "weeks_worked": [50.0, 50.0],
            "usual_hours": [40.0, None],
            "UHRSWORKLY": [999.0, 999.0],
        }
    )

    result, report = DerivedWeightsStep(
        "labor_supply_weights", hours_column="usual_hours"
    ).apply(df, _context())

    assert result["wgt_wks"].to_list() == [5000.0, 5000.0]
    assert result["wgt_hrs"].to_list() == [200000.0, None]
    assert result["wgt_hrs_ft"].to_list() == [4000.0, None]
    assert report.warnings == [
        "1 rows have null wgt_hrs",
        "1 rows have null wgt_hrs_ft",
    ]


def test_default_hours_column_is_usual_hours() -> None:
    step = DerivedWeightsStep("derived_weights")

    assert step.hours_column == "usual_hours"
    assert step.required_columns == frozenset({"weight", "weeks_worked", "usual_hours"})


def test_weights_follow_weight_not_the_source_asecwt() -> None:
    # D-71: the 2014 scaling lives in `weight` only.
    df = pl.DataFrame(
        {"ASECWT": [800.0], "weight": [500.0], "weeks": [10], "hours": [40]}
    )

    result, _ = DerivedWeightsStep(
        "derived_weights", weeks_column="weeks", hours_column="hours"
    ).apply(df, _context())

    assert result.select("ASECWT", "wgt_wks", "wgt_hrs", "wgt_hrs_ft").row(0) == (
        800.0,
        5000.0,
        200000.0,
        20000.0,
    )
