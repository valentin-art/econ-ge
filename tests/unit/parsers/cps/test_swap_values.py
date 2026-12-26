import numpy as np
import pandas as pd
import pytest

from src.parsers.cps.swap_values import tidy_swap_values


def _raw(**columns: list) -> pd.DataFrame:
    """Two persons of the 1994 file, typed as in the SAS table."""
    base = {
        "h_seq": [7.0, 7.0],
        "pppos": ["41", "42"],
        "asecyr": ["1994", "1994"],
        "incsrc": ["WSAL ", " semp"],
        "origin": ["a", "b"],
        "incval": [150000.0, 900.5],
    }
    return pd.DataFrame(base | columns)


def test_tidy_types_columns_and_normalizes_source():
    tidy = tidy_swap_values(_raw(), 1994)

    expected = pd.DataFrame(
        {
            "survey_year": pd.array([1994, 1994], dtype="Int64"),
            "h_seq": pd.array([7, 7], dtype="Int64"),
            "pppos": pd.array([41, 42], dtype="Int64"),
            "source": pd.array(["wsal", "semp"], dtype="string"),
            "value": pd.array([150000.0, 900.5], dtype="Float64"),
        }
    )
    pd.testing.assert_frame_equal(tidy, expected)


def test_tidy_keeps_one_person_with_two_sources():
    tidy = tidy_swap_values(_raw(pppos=["41", "41"]), 1994)

    assert tidy["source"].tolist() == ["wsal", "semp"]


@pytest.mark.parametrize(
    ("column", "values"),
    [
        ("h_seq", [7.0, 7.5]),
        ("pppos", ["41", "42.5"]),
        ("pppos", ["41", "4x"]),
        ("asecyr", ["1994", "1994.5"]),
        ("asecyr", ["1994", "94a"]),
    ],
)
def test_tidy_rejects_a_value_that_is_not_a_whole_number(column, values):
    with pytest.raises(ValueError, match=f"{column}: not whole numbers"):
        tidy_swap_values(_raw(**{column: values}), 1994)


@pytest.mark.parametrize("other", ["1995", np.nan])
def test_tidy_rejects_asecyr_other_than_the_file_year(other):
    with pytest.raises(ValueError, match="asecyr differs"):
        tidy_swap_values(_raw(asecyr=["1994", other]), 1994)


@pytest.mark.parametrize(
    ("column", "values"),
    [
        ("h_seq", [7.0, np.nan]),
        ("pppos", ["41", np.nan]),
        ("incsrc", ["wsal", np.nan]),
        ("incsrc", ["wsal", "  "]),
    ],
)
def test_tidy_rejects_a_null_key(column, values):
    with pytest.raises(ValueError, match="null in"):
        tidy_swap_values(_raw(**{column: values}), 1994)


def test_tidy_rejects_a_repeated_key_after_normalizing_source():
    raw = _raw(pppos=["41", "41"], incsrc=["WSAL", "wsal "])

    with pytest.raises(ValueError, match="repeats"):
        tidy_swap_values(raw, 1994)
