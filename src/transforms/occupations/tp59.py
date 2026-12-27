"""Table 1 of Census Technical Paper 59 from the words of `pdftotext -bbox`.

A row is (occ1970, occ1980, sex, count, pct, pdf_page); a null occ1980 is the printed
total of the 1970 category, kept so that a correction passes the same checks.
"""

import re
import statistics
import xml.etree.ElementTree as ET
from typing import NamedTuple

import polars as pl

FIRST_PAGE = 15  # `pdftotext -f 15`
SEXES = ("total", "male", "female")
SCHEMA = pl.Schema(
    {
        "occ1970": pl.Int64,
        "occ1980": pl.Int64,
        "sex": pl.String,
        "count": pl.Int64,
        "pct": pl.Float64,
        "pdf_page": pl.Int64,
    }
)

SLOPES = sorted((step * 0.0005 for step in range(-60, 61)), key=abs)
ROW_GAP = 4.0
EDGE_TOLERANCE = 8.0
CATEGORY_INDENT = 20.0  # component codes stand about 40 points further right
PERCENT_ZONE = 0.36  # of the column spacing, left of a percent column's right edge
SPLIT_GAP = 8.0  # between the two halves of a code broken by a space

# A footnote mark (1-3) may be glued to the code.
CODE = re.compile(r"(\d{3})[123]?")
PERCENT = re.compile(r"(?<!\d)(\d{0,3})[.,](\d{2})\D*$")
FURNITURE = (
    "table 1",
    "experienced",
    "civilian",
    "labor force",
    "of 1970",
    "category",
    "code",
    "see footnotes",
)


class Word(NamedTuple):
    x0: float
    x1: float
    y: float
    text: str


class Failure(NamedTuple):
    occ1970: int
    pdf_page: int
    reason: str


class Unparsed(NamedTuple):
    pdf_page: int
    text: str


def _alnum(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", text)


def read_pages(xml: str) -> list[list[Word]]:
    pages = []
    for page in ET.fromstring(xml).iter():
        if not page.tag.endswith("page"):
            continue
        pages.append(
            [
                Word(
                    float(word.get("xMin", "")),
                    float(word.get("xMax", "")),
                    (float(word.get("yMin", "")) + float(word.get("yMax", ""))) / 2,
                    word.text or "",
                )
                for word in page
            ]
        )
    return pages


def estimate_slope(words: list[Word]) -> float:
    """The slope at which the numbers fall into the fewest, fullest rows."""
    numbers = [word for word in words if any(char.isdigit() for char in word.text)]

    def sharpness(slope: float) -> int:
        bins: dict[int, int] = {}
        for word in numbers:
            key = int((word.y - slope * word.x0) // 1.5)
            bins[key] = bins.get(key, 0) + 1
        return sum(count * count for count in bins.values())

    return max(SLOPES, key=sharpness)


def group_rows(words: list[Word]) -> list[list[Word]]:
    """Rows of a page from top to bottom, with the tilt removed from x and y."""
    slope = estimate_slope(words)
    level = sorted(
        (
            Word(
                word.x0 + slope * word.y,
                word.x1 + slope * word.y,
                word.y - slope * word.x0,
                word.text,
            )
            for word in words
        ),
        key=lambda word: word.y,
    )
    rows: list[list[Word]] = []
    for word in level:
        if rows and word.y - statistics.fmean(w.y for w in rows[-1]) <= ROW_GAP:
            rows[-1].append(word)
        else:
            rows.append([word])
    return [sorted(row) for row in rows]


def column_edges(rows: list[list[Word]]) -> list[float] | None:
    """Right edges of the page's three percent columns."""
    rights = sorted(w.x1 for row in rows for w in row if PERCENT.search(w.text))
    clusters: list[list[float]] = []
    for right in rights:
        if clusters and right - clusters[-1][-1] <= EDGE_TOLERANCE:
            clusters[-1].append(right)
        else:
            clusters.append([right])
    if len(clusters) < 3:
        return None
    largest = sorted(clusters, key=len, reverse=True)[:3]
    return sorted(statistics.median(cluster) for cluster in largest)


class Line(NamedTuple):
    page: int
    text: str
    code: int | None
    x: float
    values: dict[str, tuple[int, float | None]]  # sexes with a count and a percent
    has_pct: bool
    has_count: bool


def _is_stray(text: str) -> bool:
    return len(_alnum(text)) <= 2 and not any(char.isdigit() for char in text)


def _read_code(words: list[Word], lower: float) -> tuple[int, float] | None:
    """The leading code and its x, past a stray mark and across a split."""
    if len(words) > 1 and _is_stray(words[0].text):
        words = words[1:]
    if not words or words[0].x0 >= lower:
        return None
    digits, last = _alnum(words[0].text), words[0]
    for word in words[1:]:
        piece = _alnum(word.text)
        joined = digits + piece
        if not (digits.isdigit() and piece.isdigit() and len(joined) <= 3):
            break
        if word.x0 - last.x1 > SPLIT_GAP:
            break
        digits, last = joined, word
    match = CODE.fullmatch(digits)
    return (int(match[1]), words[0].x0) if match else None


def _read_percent(zone: list[Word]) -> float | None:
    """Undo scan noise; None if what is left is not a number with two decimals."""
    text = "".join(word.text for word in zone)
    text = text.translate(str.maketrans("oO:,", "00..", "'\"`\u2019\u2018"))
    text = re.sub(r"\.{2,}", ".", text)
    text = re.sub(r"^[^0-9.]+|[^0-9]+$", "", text)
    # A third decimal is a stray mark read as a digit.
    match = re.fullmatch(r"(\d{0,3})\.(\d{2})\d?", text)
    return float(f"{match[1] or 0}.{match[2]}") if match else None


def read_line(row: list[Word], edges: list[float], page: int) -> Line:
    width = edges[1] - edges[0]
    lower = edges[0] - width
    words = [word for word in row if _alnum(word.text)]
    code = _read_code(words, lower)

    values, has_pct, has_count = {}, False, False
    for sex, edge in zip(SEXES, edges, strict=True):
        zone = [
            w
            for w in row
            if w.x1 <= edge + EDGE_TOLERANCE
            and (w.x0 >= edge - PERCENT_ZONE * width or w.x1 >= edge - EDGE_TOLERANCE)
            and (_alnum(w.text) or set(w.text) <= set(".:,"))
        ]
        printed = any(_alnum(w.text) for w in zone)
        pct = _read_percent(zone) if printed else None
        right = min(w.x0 for w in zone) if printed else edge
        digits = "".join(
            _alnum(w.text)
            for w in words
            if lower < w.x1 <= right + 1 and w not in zone and _alnum(w.text).isdigit()
        )
        has_pct = has_pct or pct is not None
        has_count = has_count or bool(digits)
        # An unreadable percent is kept as null; a missing one leaves the row unread.
        if printed and digits:
            values[sex] = (int(digits), pct)
        lower = edge + EDGE_TOLERANCE

    return Line(
        page=page,
        text=" ".join(word.text for word in row),
        code=code[0] if code else None,
        x=code[1] if code else 0.0,
        values=values,
        has_pct=has_pct,
        has_count=has_count,
    )


class _Table:
    """Assigns the lines, in reading order, to 1970 categories."""

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.pages: dict[int, int] = {}  # category -> page of its first line
        self.problems: dict[int, str] = {}
        self.unparsed: list[Unparsed] = []
        self.current: int | None = None
        self.pending: tuple[Line, bool] | None = None  # a wrapped row's first line

    def report(self, page: int, text: str, taints: bool = True) -> None:
        self.unparsed.append(Unparsed(page, text))
        if taints and self.current is not None:
            self.problems.setdefault(self.current, f"unparsed line on page {page}")

    def _open(self, code: int, page: int) -> None:
        if code in self.pages:
            self.problems[code] = f"1970 code printed again on page {page}"
        self.pages.setdefault(code, page)
        self.current = code

    def _is_repeat(self, line: Line, is_category: bool) -> bool:
        # A "-Con." heading is recognised even if the scan moved it off the margin.
        return line.code == self.current and (is_category or "Con." in line.text)

    def _totals(self) -> dict[str, tuple[int, float | None]]:
        return {
            row["sex"]: (row["count"], row["pct"])
            for row in self.rows
            if row["occ1970"] == self.current and row["occ1980"] is None
        }

    def flush(self) -> None:
        """A code whose numbers never came; a bare "-Con." heading is expected."""
        if self.pending is None:
            return
        line, is_category = self.pending
        self.pending = None
        if self._is_repeat(line, is_category):
            return
        if is_category:
            assert line.code is not None
            self._open(line.code, line.page)
        self.report(line.page, line.text)

    def read(self, line: Line, is_category: bool) -> None:
        if not (line.has_pct or line.has_count):
            if line.code is not None:
                self.flush()
                self.pending = (line, is_category)
            return
        if line.code is None and self.pending:
            self._complete(line)
            return
        self.flush()
        if line.code is None:
            # Without a percent it is more likely a footnote than a data row.
            self.report(line.page, line.text, taints=line.has_pct)
        elif not self._is_repeat(line, is_category):
            self._add(line.code, is_category, line.page, line)

    def _complete(self, line: Line) -> None:
        assert self.pending
        first, is_category = self.pending
        self.pending = None
        assert first.code is not None
        if not self._is_repeat(first, is_category):
            self._add(first.code, is_category, first.page, line)
        elif line.values != self._totals():
            self.report(line.page, line.text)

    def _add(self, code: int, is_category: bool, page: int, line: Line) -> None:
        if is_category:
            self._open(code, page)
        if len(line.values) < len(SEXES) or self.current is None:
            self.report(line.page, line.text)
            return
        for sex, (count, pct) in line.values.items():
            self.rows.append(
                {
                    "occ1970": self.current,
                    "occ1980": None if is_category else code,
                    "sex": sex,
                    "count": count,
                    "pct": pct,
                    "pdf_page": page,
                }
            )


def _is_noise(line: Line, row: list[Word]) -> bool:
    words = [word for word in row if _alnum(word.text)]
    if len(words) < 2:  # stray marks and page numbers
        return True
    if line.code is not None or line.has_pct:
        return False
    return any(marker in line.text.lower() for marker in FURNITURE)


def _read_page(table: _Table, words: list[Word], page: int) -> None:
    rows = group_rows(words)
    edges = column_edges(rows)
    if edges is None:
        table.report(page, "three percent columns not found on the page")
        return
    lines = []
    for row in rows:
        line = read_line(row, edges, page)
        if not _is_noise(line, row):
            lines.append(line)
    margin = min((line.x for line in lines if line.code is not None), default=0.0)
    for line in lines:
        table.read(line, is_category=line.x < margin + CATEGORY_INDENT)


def parse_table(
    xml: str,
) -> tuple[pl.DataFrame, dict[int, Failure], list[Unparsed]]:
    """Rows as read, the categories already known to be broken, and unread lines."""
    table = _Table()
    for page, words in enumerate(read_pages(xml), start=FIRST_PAGE):
        _read_page(table, words, page)
    table.flush()
    broken = {
        code: Failure(code, table.pages[code], reason)
        for code, reason in table.problems.items()
    }
    # A category without a single row must still be listed by `check_table`.
    seen = {row["occ1970"] for row in table.rows}
    for code, page in table.pages.items():
        if code not in seen:
            broken.setdefault(code, Failure(code, page, "no readable rows"))
    return pl.DataFrame(table.rows, schema=SCHEMA), broken, table.unparsed


def _check_shape(rows: list[dict]) -> str | None:
    if any(row["count"] is None for row in rows):
        return "missing count"
    keys = [(row["occ1980"], row["sex"]) for row in rows]
    if len(keys) != len(set(keys)):
        return "a 1980 code appears twice"
    codes = {code for code, _ in keys}
    if None not in codes:
        return "no printed total"
    if len(codes) == 1:
        return "no components"
    if set(keys) != {(code, sex) for code in codes for sex in SEXES}:
        return "a row for total, male or female is missing"
    return None


def _check_sums(rows: list[dict]) -> str | None:
    cells = {(row["occ1980"], row["sex"]): row for row in rows}
    codes = {code for code, _ in cells if code is not None}
    for sex in SEXES:
        printed = cells[None, sex]["count"]
        count = sum(cells[code, sex]["count"] for code in codes)
        if abs(count - printed) > len(codes):
            return f"{sex} counts sum to {count}, printed total {printed}"
        pcts = [cells[code, sex]["pct"] for code in codes]
        if None in pcts:  # unreadable: the counts alone decide
            continue
        expected = 100 if printed else 0  # a category may have no men or no women
        if abs(sum(pcts) - expected) > 0.05 * len(codes) + 1e-9:
            return f"{sex} percents sum to {sum(pcts):.2f}"
    for code in [None, *sorted(codes)]:
        total, male, female = (cells[code, sex]["count"] for sex in SEXES)
        if abs(male + female - total) > 1:
            row = "printed total" if code is None else f"1980 code {code:03d}"
            return f"{row}: men {male} + women {female} != {total}"
    return None


def check_table(
    parsed: pl.DataFrame,
    broken: dict[int, Failure],
    corrections: pl.DataFrame | None,
) -> tuple[pl.DataFrame, list[Failure]]:
    """Put the corrected categories in place, then keep those that pass every check."""
    if corrections is not None:
        replaced = corrections["occ1970"].unique()
        kept = parsed.filter(~pl.col("occ1970").is_in(replaced.implode()))
        parsed = pl.concat([kept, corrections.select(list(SCHEMA)).cast(SCHEMA)])
        broken = {k: v for k, v in broken.items() if k not in replaced}

    failed = dict(broken)
    for (code,), category in parsed.group_by("occ1970", maintain_order=True):
        rows = category.to_dicts()
        reason = _check_shape(rows) or _check_sums(rows)
        if reason and code not in failed:
            page = min(row["pdf_page"] or 0 for row in rows)
            failed[code] = Failure(code, page, reason)
    passed = parsed.filter(~pl.col("occ1970").is_in(list(failed)))
    return passed, sorted(failed.values())
