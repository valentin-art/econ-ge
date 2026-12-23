import polars as pl
import pytest

from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.membership_flag import MembershipFlag

CODES = [0, 10, 13, 14, 20, 22, 24, 25, 27, 28, 29, 99, None]


def _context() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


def _run(true_values, missing_values, false_values=()):
    step = MembershipFlag(
        "flag",
        "CLASSWLY",
        true_values,
        "out",
        missing_values=missing_values,
        false_values=false_values,
    )
    df = pl.DataFrame({"CLASSWLY": CODES}, schema={"CLASSWLY": pl.Int64})
    result, report = step.apply(df, _context())
    return result, report


def test_wage_worker_flag_per_classwly_code() -> None:
    result, report = _run([20, 22, 24, 25, 27, 28], [99], [0, 10, 13, 14, 29])

    # True: 20,22,24,25,27,28; null: 99 and null; False: 0,10,13,14,29.
    assert result["out"].to_list() == [
        False, False, False, False, True, True, True, True, True, True,
        False, None, None,
    ]  # fmt: skip
    assert report.branches_taken == {
        "true": 6,
        "false": 5,
        "missing": 2,
        "unexpected": 0,
    }
    assert report.n_in == report.n_out == 13
    assert result["CLASSWLY"].to_list() == CODES


def test_self_employed_flag_per_classwly_code() -> None:
    result, report = _run([10, 13, 14], [99], [0, 20, 22, 24, 25, 27, 28, 29])

    assert result["out"].to_list() == [
        False, True, True, True, False, False, False, False, False, False,
        False, None, None,
    ]  # fmt: skip
    assert report.branches_taken == {
        "true": 3,
        "false": 8,
        "missing": 2,
        "unexpected": 0,
    }


def test_government_worker_flag_code_20_is_null() -> None:
    result, report = _run([24, 25, 27, 28], [20, 99], [0, 10, 13, 14, 22, 29])

    # 20 (sector not given) and 99 and null are null; 22 is False.
    assert result["out"].to_list() == [
        False, False, False, False, None, False, True, True, True, True,
        False, None, None,
    ]  # fmt: skip
    assert report.branches_taken == {
        "true": 4,
        "false": 6,
        "missing": 3,
        "unexpected": 0,
    }


def test_empty_true_values_raises() -> None:
    with pytest.raises(ValueError, match="true_values is empty"):
        MembershipFlag("f", "CLASSWLY", [], "out")


def test_overlap_of_true_and_missing_values_raises() -> None:
    with pytest.raises(ValueError, match="both"):
        MembershipFlag("f", "CLASSWLY", [20, 22], "out", missing_values=[20])


def test_overlap_with_false_values_raises() -> None:
    with pytest.raises(ValueError, match="false_values"):
        MembershipFlag("f", "C", [1], "o", false_values=[1])
    with pytest.raises(ValueError, match="false_values"):
        MembershipFlag("f", "C", [1], "o", missing_values=[2], false_values=[2])


def test_unlisted_codes_are_false_counted_and_warned() -> None:
    # D-44: 21 and 26 are in no list -> False, `unexpected`, warning with the codes.
    step = MembershipFlag("f", "C", [20], "o", missing_values=[99], false_values=[0])
    df = pl.DataFrame({"C": [20, 0, 21, 26, 21, 99, None]})
    result, report = step.apply(df, _context())

    assert result["o"].to_list() == [True, False, False, False, False, None, None]
    assert report.branches_taken == {
        "true": 1,
        "false": 4,
        "missing": 2,
        "unexpected": 3,
    }
    assert len(report.warnings) == 1
    assert "[21, 26]" in report.warnings[0] and "3 rows" in report.warnings[0]


def test_columns_contract() -> None:
    step = MembershipFlag("f", "CLASSWLY", [22], "out")

    assert step.required_columns == frozenset({"CLASSWLY"})
    assert step.produced_columns == frozenset({"out"})


def test_fingerprint_ignores_order_of_value_lists() -> None:
    a = MembershipFlag("f", "C", [2, 1], "o", missing_values=[9, 8])
    b = MembershipFlag("f", "C", [1, 2], "o", missing_values=[8, 9])

    assert a.fingerprint() == b.fingerprint()


def test_fingerprint_includes_sorted_false_values() -> None:
    a = MembershipFlag("f", "C", [1], "o", false_values=[3, 2])
    b = MembershipFlag("f", "C", [1], "o", false_values=[2, 3])
    c = MembershipFlag("f", "C", [1], "o", false_values=[2])

    assert a.fingerprint() == b.fingerprint()
    assert a.fingerprint()["false_values"] == [2, 3]
    assert a.fingerprint() != c.fingerprint()
