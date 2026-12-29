"""Fixed-width records to typed columns (D-137); all input is synthetic."""

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from src.config.psid_parsing import FileVariables
from src.parsers.psid.checks import PsidCheckError
from src.parsers.psid.records import parse_records
from src.parsers.psid.setup_file import parse_setup

MARKER = "7Q7Q7"

# (type, name, start, end)
VARIABLES = (
    ("", "V1", 1, 5),
    ("str", "V2", 6, 10),
    ("long", "V3", 11, 30),
    ("", "V4", 31, 35),
)


@pytest.fixture
def parse(setup_text, records):
    """Parse `values` with a layout of `rows` records, by default as many as given."""

    def run(values, names=("V1",), decimals=(), rows=None, variables=VARIABLES):
        rows = len(values) if rows is None else rows
        text = setup_text(variables=variables, rows=rows)
        selected = {"variables": names}
        if decimals:
            selected["decimals"] = decimals
        return parse_records(
            records(values, variables),
            parse_setup(text, "FAM1968"),
            FileVariables(**selected),
        )

    return run


def assert_fails(call, check, variable=None):
    with pytest.raises(PsidCheckError) as error:
        call()
    assert (error.value.check, error.value.variable) == (check, variable)
    parts = ["FAM1968", check, variable, "fail"]
    assert str(error.value) == " ".join(p for p in parts if p is not None)
    assert MARKER not in repr(error.value)
    assert error.value.__cause__ is None
    assert error.value.__context__ is None


def test_types_blanks_and_missing_codes(parse):
    frame = parse(
        [
            {"V1": "017", "V2": "017", "V3": "-57", "V4": " .01"},
            {"V1": "999", "V2": " a b ", "V3": "0", "V4": "99.9"},
            {},
        ],
        names=("V1", "V2", "V3", "V4"),
        decimals=("V4",),
    )

    expected = pl.DataFrame(
        {
            "V1": [17, 999, None],
            "V2": ["017", "a b", None],
            "V3": [-57, 0, None],
            "V4": [0.01, 99.9, None],
        },
        schema={"V1": pl.Int64, "V2": pl.String, "V3": pl.Int64, "V4": pl.Float64},
    )
    assert_frame_equal(frame, expected)


def test_keeps_only_listed_columns_in_listed_order(parse):
    frame = parse([{"V1": "1", "V3": "3", "V4": "x"}], names=("V3", "V1"))

    assert frame.to_dict(as_series=False) == {"V3": [3], "V1": [1]}


@pytest.mark.parametrize("ending", [b"\n", b"\r\n", b""])
def test_reads_latin_1_and_line_endings(setup_text, records, ending):
    layout = parse_setup(setup_text(variables=VARIABLES, rows=1), "FAM1968")
    lines = records([{"V2": "Peña", "V4": "4"}], VARIABLES, ending)

    frame = parse_records(lines, layout, FileVariables(variables=("V2", "V4")))

    assert frame.to_dict(as_series=False) == {"V2": ["Peña"], "V4": [4]}


def test_all_blank_decimal_passes(parse):
    frame = parse([{}, {}], names=("V4",), decimals=("V4",))

    assert frame.schema == {"V4": pl.Float64}
    assert frame["V4"].to_list() == [None, None]


def test_one_point_is_enough_for_a_decimal(parse):
    frame = parse([{"V4": "5"}, {"V4": "1.5"}], names=("V4",), decimals=("V4",))

    assert frame["V4"].to_list() == [5.0, 1.5]


@pytest.mark.parametrize(
    "text",
    [
        "12.5",
        "12.0",
        "x7",
        "nan",
        "inf",
        "1 2",
        "1e5",
        "1_000",
        "1,5",
        ".",
        "\t5",
        "99999999999999999999",
        MARKER,
    ],
)
def test_integer_rejects_other_text(parse, text):
    values = [{"V3": "1"}, {"V3": text}]

    assert_fails(lambda: parse(values, names=("V3",)), "numeric", "V3")


@pytest.mark.parametrize(
    "text", ["x7", "nan", "inf", "-inf", "1e999", "1 .5", "1_000.5", ".", MARKER]
)
def test_decimal_rejects_text_without_finite_number(parse, text):
    values = [{"V3": "1.5"}, {"V3": text}]

    assert_fails(
        lambda: parse(values, names=("V3",), decimals=("V3",)), "numeric", "V3"
    )


def test_decimals_without_a_point_fail(parse):
    # A number, since any other marker would fail `numeric` first.
    marker = "70707"
    values = [{"V4": marker}, {}, {"V4": "7"}]

    with pytest.raises(PsidCheckError) as error:
        parse(values, names=("V4",), decimals=("V4",))

    assert str(error.value) == "FAM1968 decimal_point V4 fail"
    assert marker not in repr(error.value)
    assert error.value.__cause__ is None and error.value.__context__ is None


@pytest.mark.parametrize("change", [-1, 1])
def test_line_of_another_length_fails(setup_text, records, change):
    layout = parse_setup(setup_text(variables=VARIABLES, rows=2), "FAM1968")
    lines = records([{"V2": MARKER}, {"V2": MARKER}], VARIABLES, ending=b"")
    lines[1] = lines[1][:-1] if change < 0 else lines[1] + b" "

    assert_fails(
        lambda: parse_records(lines, layout, FileVariables(variables=("V2",))),
        "record_length",
    )


@pytest.mark.parametrize("rows", [1, 3])
def test_another_row_count_fails(parse, rows):
    values = [{"V2": MARKER}, {"V2": MARKER}]

    assert_fails(lambda: parse(values, names=("V2",), rows=rows), "row_count")


def test_name_outside_the_layout_fails(parse):
    values = [{"V2": MARKER}]

    assert_fails(lambda: parse(values, names=("V1", "V99")), "listed_variables", "V99")


def test_string_marked_decimal_fails(parse):
    values = [{"V2": MARKER}]

    assert_fails(
        lambda: parse(values, names=("V2",), decimals=("V2",)), "decimal_type", "V2"
    )
