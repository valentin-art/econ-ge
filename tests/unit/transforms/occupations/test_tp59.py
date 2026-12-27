"""Technical Paper 59, ticket 91.5. All numbers are invented (D-121)."""

from xml.sax.saxutils import escape

import polars as pl
import pytest

from src.pipelines.tp59_pipeline import extract_tp59
from src.transforms.occupations.tp59 import check_table, parse_table

COUNT_EDGES = (345.0, 440.0, 535.0)
PCT_EDGES = (385.0, 481.0, 578.0)


def _text(x, text):
    return (x, x + 4.8 * len(text), text)


def _right(edge, text):
    return (edge - 4.8 * len(text), edge, text)


def _numbers(cells):
    """Cells as ("20 000", "66.67") for total, male and female."""
    words = []
    for (count, pct), count_edge, pct_edge in zip(
        cells, COUNT_EDGES, PCT_EDGES, strict=True
    ):
        groups = count.split()
        for back, group in enumerate(reversed(groups)):
            words.append(_right(count_edge - 19 * back, group))
        words.append(_right(pct_edge, pct))
    return words


def category(code, cells=(), mark=None, words="Home advisors"):
    line = [_text(37, code)] + ([_text(58, mark)] if mark else [])
    return line + [_text(71, words)] + (_numbers(cells) if cells else [])


def component(code, cells=(), words="Teachers"):
    line = [_text(79, code), _text(100, words)]
    return line + (_numbers(cells) if cells else [])


def cells(total, male, female):
    return [total, male, female]


PRINTED = cells(("30 000", "100.00"), ("20 000", "100.00"), ("10 000", "100.00"))
FIRST = cells(("20 000", "66.67"), ("15 000", "75.00"), ("5 000", "50.00"))
SECOND = cells(("10 000", "33.33"), ("5 000", "25.00"), ("5 000", "50.00"))
OTHER = cells(("400", "100.00"), ("400", "100.00"), ("0", ".00"))


def document(*pages, tilt=0.0, shift=0.0):
    """pdftotext -bbox XHTML; page n is moved right by n * shift."""
    body = []
    for number, lines in enumerate(pages):
        body.append('<page width="610.02" height="792.0">')
        for row, line in enumerate(lines):
            y = 60 + 11 * row
            for x0, x1, text in line:
                x0, x1 = x0 + number * shift, x1 + number * shift
                top = y + tilt * x0
                body.append(
                    f'<word xMin="{x0 - tilt * y:.2f}" yMin="{top - 4:.2f}" '
                    f'xMax="{x1 - tilt * y:.2f}" yMax="{top + 4:.2f}">'
                    f"{escape(text)}</word>"
                )
        body.append("</page>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml"><body><doc>'
        + "".join(body)
        + "</doc></body></html>"
    )


def run(xml, corrections=None):
    parsed, broken, unparsed = parse_table(xml)
    table, failed = check_table(parsed, broken, corrections)
    return table, failed, unparsed


def rows_of(table, sex="total"):
    return (
        table.filter(pl.col("sex") == sex)
        .select("occ1970", "occ1980", "count", "pct", "pdf_page")
        .rows()
    )


EXPECTED = [
    (26, None, 30000, 100.0, 15),
    (26, 159, 20000, 66.67, 15),
    (26, 141, 10000, 33.33, 15),
]


@pytest.mark.parametrize("tilt", [0.0, -0.022])
def test_clean_category(tilt):
    page = [
        [_text(200, "Table 1."), _text(250, "Experienced"), _text(330, "of 1970")],
        [_text(60, "PROFESSIONAL"), _text(140, "WORKERS")],
        category("026", PRINTED),
        component("159", FIRST) + [_text(250, "____")],
        component("141", SECOND, words="Aides----------") + [_text(392, ".,;'")],
        [_text(300, "37")],
    ]
    table, failed, unparsed = run(document(page, tilt=tilt))

    assert (failed, unparsed) == ([], [])
    assert rows_of(table) == EXPECTED
    assert rows_of(table, "female")[1] == (26, 159, 5000, 50.0, 15)


@pytest.mark.parametrize("code, mark", [("981", "1"), ("9812", None)])
def test_footnote_mark_is_not_part_of_the_code(code, mark):
    page = [category(code, OTHER, mark=mark), component("502", OTHER)]
    table, failed, _ = run(document(page))

    assert failed == []
    assert table["occ1970"].unique().to_list() == [981]


@pytest.mark.parametrize("repeated", [(), PRINTED])
def test_category_across_a_page_break(repeated):
    first = [category("026", PRINTED), component("159", FIRST)]
    second = [
        [_text(200, "Table 1."), _text(330, "category")],
        category("026", repeated, words="Home advisors-Con."),
        component("141", SECOND),
    ]
    table, failed, unparsed = run(document(first, second, shift=30))

    assert (failed, unparsed) == ([], [])
    assert rows_of(table) == EXPECTED[:2] + [(26, 141, 10000, 33.33, 16)]


@pytest.mark.parametrize("repeated", [False, True])
def test_wrapped_description(repeated):
    page = [
        category("026", words="Home management advisors and"),
        [_text(71, "other workers")] + _numbers(PRINTED),
        component("159", words="Teachers, except"),
        [_text(100, "college")] + _numbers(FIRST),
    ]
    if repeated:
        page += [
            category("026", words="Home management advisors and"),
            [_text(71, "other workers-Con.")] + _numbers(PRINTED),
        ]
    page.append(component("141", SECOND))
    table, failed, unparsed = run(document(page))

    assert (failed, unparsed) == ([], [])
    assert rows_of(table) == EXPECTED


def test_period_inside_a_count_is_dropped():
    printed = cells(("12 340", "100.00"), ("12 340", "100.00"), ("0", ".00"))
    noisy = cells(("12 3.40", "100.00"), ("12 340", "100.00"), ("0", ".00"))
    page = [category("001", printed), component("002", noisy)]
    table, failed, _ = run(document(page))

    assert failed == []
    assert table["count"].to_list()[:2] == [12340, 12340]


def _two_categories(first, second):
    return document(
        [
            category("026", PRINTED),
            component("159", first),
            component("141", second),
            category("981", OTHER),
            component("502", OTHER),
        ]
    )


@pytest.mark.parametrize(
    "first, reason",
    [
        # 29 000 + 10 000 against 30 000
        (
            cells(("29 000", "66.67"), ("15 000", "75.00"), ("5 000", "50.00")),
            "total counts sum to 39000, printed total 30000",
        ),
        # 68.67 + 33.33 = 102
        (
            cells(("20 000", "68.67"), ("15 000", "75.00"), ("5 000", "50.00")),
            "total percents sum to 102.00",
        ),
        # both columns still sum by sex, but 15 000 + 4 999 + ... does not match
        (
            cells(("20 002", "66.67"), ("15 000", "75.00"), ("5 000", "50.00")),
            "1980 code 159: men 15000 + women 5000 != 20002",
        ),
    ],
)
def test_failed_category_is_listed_and_left_out(first, reason):
    table, failed, _ = run(_two_categories(first, SECOND))

    assert failed == [(26, 15, reason)]
    assert table["occ1970"].unique().to_list() == [981]


def test_difference_of_one_per_component_passes():
    # 20 001 + 10 001 = 30 002 = printed + one per component
    first = cells(("20 001", "66.67"), ("15 001", "75.00"), ("5 000", "50.00"))
    second = cells(("10 001", "33.33"), ("5 001", "25.00"), ("5 000", "50.00"))
    _, failed, _ = run(_two_categories(first, second))

    assert failed == []


@pytest.mark.parametrize(
    "total, pct, reason",
    [
        ("20 001", "66.67", None),  # men + women differ by one
        ("20 000", "66.77", None),  # 100.10 = 100 + 0.05 * 2
        ("20 000", "66.78", "total percents sum to 100.11"),
        ("20 003", "66.67", "total counts sum to 30003, printed total 30000"),
    ],
)
def test_tolerances_of_the_sums(total, pct, reason):
    first = cells((total, pct), ("15 000", "75.00"), ("5 000", "50.00"))
    _, failed, _ = run(_two_categories(first, SECOND))

    assert failed == ([(26, 15, reason)] if reason else [])


def _correction(first_total):
    totals = {None: (30000, 20000, 10000), 159: (first_total, 15000, 5000)}
    totals[141] = (10000, 5000, 5000)
    pcts = {None: (100, 100, 100), 159: (66.67, 75, 50), 141: (33.33, 25, 50)}
    return pl.DataFrame(
        [
            (26, code, sex, count, float(pct), 15)
            for code, counts in totals.items()
            for sex, count, pct in zip(
                ("total", "male", "female"), counts, pcts[code], strict=True
            )
        ],
        schema=["occ1970", "occ1980", "sex", "count", "pct", "pdf_page"],
        orient="row",
    )


NOISY = cells(("29 000", "66.67"), ("15 000", "75.00"), ("5 000", "50.00"))


def test_correction_replaces_the_category():
    table, failed, _ = run(_two_categories(NOISY, SECOND), _correction(20000))

    assert failed == []
    assert rows_of(table.filter(pl.col("occ1970") == 26)) == EXPECTED


def test_wrong_correction_still_fails():
    table, failed, _ = run(_two_categories(FIRST, SECOND), _correction(25000))

    assert failed == [(26, 15, "total counts sum to 35000, printed total 30000")]
    assert table["occ1970"].unique().to_list() == [981]


def test_unparsed_component_fails_its_category():
    # A zero component whose percents were lost: the sums alone would pass it.
    lost = [_text(79, "777"), _text(100, "Clerks"), _right(345.0, "0")]
    page = [
        category("026", PRINTED),
        component("159", FIRST),
        lost,
        component("141", SECOND),
    ]
    page[2] += [_right(385.0, "OO")]
    table, failed, unparsed = run(document(page))

    assert [line.pdf_page for line in unparsed] == [15]
    assert "777" in unparsed[0].text
    assert failed == [(26, 15, "unparsed line on page 15")]
    assert table.is_empty()


def test_numbers_without_a_code_are_not_attached():
    page = [
        category("026", PRINTED),
        component("159", FIRST),
        component("141", SECOND),
        [_text(100, "Clerks")] + _numbers(OTHER),
    ]
    _, failed, unparsed = run(document(page))

    assert len(unparsed) == 1
    assert [f.occ1970 for f in failed] == [26]


def test_footnote_is_reported_without_failing_a_category():
    page = [
        category("981", OTHER),
        component("502", OTHER),
        [_text(40, "Revised"), _right(345.0, "1980")],
    ]
    _, failed, unparsed = run(document(page))

    assert failed == []
    assert [line.text for line in unparsed] == ["Revised 1980"]


def _with_female_percent(*tokens):
    """One category; `tokens` stand where the component prints its female percent."""
    line = component("002", cells(("400", "100.00"), ("400", "100.00"), ("0", "x")))
    line.pop()
    right = PCT_EDGES[2]
    for token in reversed(tokens):
        line.append(_right(right, token))
        right -= 4.8 * len(token) + 2
    printed = cells(("400", "100.00"), ("400", "100.00"), ("0", ".00"))
    return document([category("001", printed), line])


@pytest.mark.parametrize(
    "tokens, pct",
    [
        (("0:00",), 0.0),
        ((":oo",), 0.0),
        (("..", "00"), 0.0),
        ((".'00",), 0.0),
        (("0.", "00"), 0.0),
        ((".0'0",), 0.0),
        ((".001",), 0.0),
        ((".0!",), None),
        ((".0(",), None),
        ((".6c",), None),
        (("00",), None),
    ],
)
def test_percent_noise(tokens, pct):
    table, failed, unparsed = run(_with_female_percent(*tokens))

    assert (failed, unparsed) == ([], [])
    assert rows_of(table, "female")[1] == (1, 2, 0, pct, 15)


def test_percent_split_by_a_space_is_read_whole():
    line = component("002", cells(("400", "x"), ("400", "100.00"), ("0", ".00")))
    line = [word for word in line if word[2] != "x"]
    line += [_right(365.0, "1"), _right(PCT_EDGES[0], "oo.oo")]
    table, failed, _ = run(document([category("001", OTHER), line]))

    assert failed == []
    assert rows_of(table)[1] == (1, 2, 400, 100.0, 15)


@pytest.mark.parametrize(
    "first, reason",
    [
        # the unreadable percent does not excuse the counts: 29 000 + 10 000
        (
            cells(("29 000", "66.6c"), ("15 000", "75.00"), ("5 000", "50.00")),
            "total counts sum to 39000, printed total 30000",
        ),
        # nor the other sexes' percents: 77 + 25
        (
            cells(("20 000", "66.6c"), ("15 000", "77.00"), ("5 000", "50.00")),
            "male percents sum to 102.00",
        ),
    ],
)
def test_unreadable_percent_skips_only_its_own_sum(first, reason):
    _, failed, _ = run(_two_categories(first, SECOND))

    assert failed == [(26, 15, reason)]


@pytest.mark.parametrize(
    "lead",
    [
        [_text(79, "15"), _text(91, "9")],
        [_text(79, "1"), _text(86, "59")],
        [_text(68, "I"), _text(79, "159")],
        [_text(62, "ll'"), _text(79, "159")],
    ],
)
def test_noisy_code(lead):
    page = [
        category("026", PRINTED),
        lead + [_text(100, "Teachers")] + _numbers(FIRST),
        component("141", SECOND),
    ]
    table, failed, unparsed = run(document(page))

    assert (failed, unparsed) == ([], [])
    assert rows_of(table) == EXPECTED


@pytest.mark.parametrize("code", ["06P", "95"])
def test_broken_code_stays_unparsed(code):
    page = [category("026", PRINTED), component(code, FIRST)]
    _, failed, unparsed = run(document(page))

    assert len(unparsed) == 1
    assert [f.occ1970 for f in failed] == [26]


def test_bare_repeat_off_the_margin():
    page = [
        category("026", PRINTED),
        component("159", FIRST),
        [_text(79, "0262"), _text(100, "Advisors-Con.")],
        component("141", SECOND),
    ]
    table, failed, unparsed = run(document(page))

    assert (failed, unparsed) == ([], [])
    assert rows_of(table) == EXPECTED


def test_pipeline_applies_the_corrections_file(tmp_path):
    bbox = tmp_path / "tp59.bbox.html"
    bbox.write_text(_two_categories(NOISY, SECOND), encoding="utf-8")

    before = extract_tp59(bbox, tmp_path)
    assert (before.passed, [f.occ1970 for f in before.failed]) == (1, [26])

    _correction(20000).write_csv(tmp_path / "tp59_corrections.csv")
    after = extract_tp59(bbox, tmp_path)
    assert (after.passed, after.failed) == (2, [])
    assert pl.read_csv(after.path).columns == [
        "occ1970",
        "occ1980",
        "sex",
        "count",
        "pct",
        "pdf_page",
    ]


def test_pipeline_names_the_command_when_the_input_is_missing(tmp_path):
    with pytest.raises(FileNotFoundError, match="pdftotext -bbox -f 15 -l 45"):
        extract_tp59(tmp_path / "absent.bbox.html", tmp_path)
