"""The Katz-Murphy equation (D-85) on series and cells built by hand."""

from pathlib import Path

import numpy as np
import polars as pl
import pytest

from src.models import katz_murphy
from src.pipelines.model_pipeline import load_model_spec

CONFIG = Path(__file__).parents[3] / "config" / "models"

# t = 1..4: gap = 0.5 + 0.02 t - 0.6 s + 0.01 * (-1, 3, -3, 1); the last part is
# orthogonal to the constant, t and s, so it is the residual.
YEARS = [1963, 1964, 1965, 1966]
SUPPLY = [1.0, -1.0, -1.0, 1.0]
GAP = [-0.09, 1.17, 1.13, -0.01]


def regression(name="r", years=(1963, 1966), trend="linear", **kwargs):
    return {"name": name, "years": list(years), "trend": trend, **kwargs}


@pytest.fixture
def series(monkeypatch):
    """Replace both series with given ones; returns the params each was called with."""
    calls = {}

    def set_series(years=YEARS, gap=GAP, ln_supply=SUPPLY, share=None, supply=None):
        supply = supply or years
        ln_supply = ln_supply[: len(supply)]

        def college_gap(data, **params):
            calls["gap"] = params
            return {"college_gap": pl.DataFrame({"income_year": years, "gap": gap})}, {}

        def relative_supply(frame, **params):
            calls["supply"] = params
            return pl.DataFrame(
                {
                    "income_year": supply,
                    "ln_supply": ln_supply,
                    "hours_share_no_wage": share or [0.0] * len(supply),
                }
            )

        monkeypatch.setattr(katz_murphy, "college_gap", college_gap)
        monkeypatch.setattr(katz_murphy, "relative_supply", relative_supply)
        return calls

    return set_series


def run(*regressions, max_experience=39):
    return katz_murphy.run(
        {"supply": pl.DataFrame()},
        max_experience=max_experience,
        gap={},
        supply={},
        regressions=list(regressions),
    )


def by_term(tables, column, name="r"):
    rows = tables["katz_murphy_estimates"].filter(pl.col("regression") == name)
    return dict(zip(rows["term"], rows[column], strict=True))


def test_linear_estimates_and_errors(series):
    # rss = 0.002, n - k = 1; var(s) = 0.002 / 4, var(t) = 0.002 / 5,
    # var(const) = 0.002 * (1/4 + 2.5^2 / 5); tss = 1.444.
    series(share=[0.0, 0.3, 0.1, 0.0])

    tables, diagnostics = run(regression(published={"supply": -0.61, "time": 0.027}))

    assert by_term(tables, "estimate") == pytest.approx(
        {"constant": 0.5, "supply": -0.6, "time": 0.02}
    )
    assert by_term(tables, "std_error") == pytest.approx(
        {"constant": 0.054772, "supply": 0.022361, "time": 0.02}, abs=1e-6
    )
    assert by_term(tables, "published") == {
        "constant": None,
        "supply": -0.61,
        "time": 0.027,
    }
    row = tables["katz_murphy_estimates"].row(0, named=True)
    assert row["r_squared"] == pytest.approx(0.998615, abs=1e-6)
    assert (row["first_year"], row["last_year"], row["n_obs"]) == (1963, 1966, 4)
    assert row["trend"] == "linear"
    assert diagnostics == pytest.approx(
        {"sigma_r": 1 / 0.6, "max_hours_share_no_wage": 0.3}
    )


def test_window_is_fitted_and_projected_over_every_year(series):
    # 1961 has no supply; 1967 is outside the window: 0.5 + 0.02 * 5 - 0.6 * 2 = -0.6.
    series(
        years=[1961, *YEARS, 1967],
        gap=[9.0, *GAP, 7.0],
        supply=[*YEARS, 1967],
        ln_supply=[*SUPPLY, 2.0],
    )

    tables, _ = run(regression())

    fit = tables["katz_murphy_fit"]
    assert fit["income_year"].to_list() == [*YEARS, 1967]
    assert fit["in_window"].to_list() == [True, True, True, True, False]
    assert fit.row(4, named=True) == pytest.approx(
        {
            "regression": "r",
            "income_year": 1967,
            "gap": 7.0,
            "ln_supply": 2.0,
            "fitted": -0.6,
            "in_window": False,
        }
    )
    assert by_term(tables, "estimate")["constant"] == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("trend", "coefficients"),
    [
        ("post1992", {"time_post_1992": -0.01}),
        ("quadratic", {"time_sq_100": -0.02}),
        ("cubic", {"time_sq_100": 0.03, "time_cu_1000": -0.007}),
    ],
)
def test_trend_terms(series, trend, coefficients):
    # An exact gap: the coefficients come back only with the right scaling.
    years = list(range(1985, 2001))
    supply = [0.1 * (year % 3) for year in years]
    gap = []
    for year, s in zip(years, supply, strict=True):
        t = year - 1962
        values = {
            "time_post_1992": max(year - 1992, 0),
            "time_sq_100": t**2 / 100,
            "time_cu_1000": t**3 / 1000,
        }
        trend_part = sum(beta * values[term] for term, beta in coefficients.items())
        gap.append(0.4 - 0.5 * s + 0.02 * t + trend_part)
    series(years=years, gap=gap, ln_supply=supply)

    tables, _ = run(regression(years=(1985, 2000), trend=trend))

    assert by_term(tables, "estimate") == pytest.approx(
        {"constant": 0.4, "supply": -0.5, "time": 0.02, **coefficients}, rel=1e-6
    )


def test_post1992_starts_in_1993():
    frame = pl.DataFrame({"income_year": [1991, 1992, 1993]})
    term = katz_murphy._columns()["time_post_1992"]

    assert frame.select(term).to_series().to_list() == [0, 0, 1]


def test_max_experience_reaches_both_series(series):
    calls = series()

    run(regression(), max_experience=48)

    assert calls == {"gap": {"max_experience": 48}, "supply": {"max_experience": 48}}


@pytest.mark.parametrize(
    ("regressions", "message"),
    [
        ([regression(years=(1962, 1966))], "1962"),
        ([regression(), regression()], "repeat"),
        ([regression(trend="spline")], "unknown trend"),
        ([regression(published={"time_sq_100": 1.0})], "published terms"),
        # Three years, three coefficients.
        ([regression(years=(1963, 1965))], "cannot estimate"),
        # post1992 is zero throughout.
        ([regression(trend="post1992")], "cannot estimate"),
    ],
)
def test_bad_regression(series, regressions, message):
    series()

    with pytest.raises(ValueError, match=message):
        run(*regressions)


def test_year_missing_from_the_supply(series):
    series(supply=[1963, 1964, 1966])

    with pytest.raises(ValueError, match="1965"):
        run(regression())


def cells():
    """Wage cells and hours, 1963-2024, both sexes, five codes, ages of all bins."""
    grid = pl.DataFrame({"income_year": range(1963, 2025)})
    for name, values in [
        ("sex", [1, 2]),
        ("educ_group", [1, 2, 3, 4, 5]),
        ("pexp_year", range(49)),
    ]:
        grid = grid.join(pl.DataFrame({name: values}), how="cross")
    # The marts' keys are DuckDB `integer`.
    grid = grid.cast(pl.Int32)
    rng = np.random.default_rng(0)
    noise = pl.Series(rng.uniform(0, 0.2, grid.height))
    wages = grid.with_columns(
        race3=pl.lit(1),
        educ_scheme=pl.lit("cps_educ_educ5"),
        ln_wage_real_wk_mean=6 + pl.col("educ_group") * 0.1 + noise,
        weight_sum_wk=pl.lit(1.0),
    )
    supply = grid.with_columns(
        hours_total=pl.Series(rng.uniform(1, 2, grid.height)),
        wage_real_wk_mean=100.0 + pl.col("educ_group") * 10,
    )
    return {"wages": wages, "supply": supply}


@pytest.mark.parametrize("name", ["katz_murphy_aa", "katz_murphy_akk"])
def test_yaml_runs_end_to_end(name):
    spec = load_model_spec(CONFIG / f"{name}.yaml")

    tables, diagnostics = spec.fn(cells(), **spec.params)

    assert tables["katz_murphy_fit"]["income_year"].n_unique() == 62
    assert set(diagnostics) == {
        "max_hours_share_no_wage",
        *(f"sigma_{r['name']}" for r in spec.params["regressions"]),
    }


AA = {
    "max_experience": 48,
    "weight_years": [1963, 2008],
    "wage_years": [1963, 2008],
    "quartic_groups": [[1], [2], [3], [4], [5]],
    # years, trend, published: supply, time, further trend terms, constant.
    "regressions": [
        (1963, 1987, "linear", [-0.61153, 0.02676, -0.21661]),
        (1963, 2008, "linear", [-0.33902, 0.01645, 0.05936]),
        (1963, 2008, "post1992", [-0.64425, 0.02848, -0.01014, -0.25435]),
        (1963, 2008, "quadratic", [-0.56227, 0.02908, -0.01278, -0.18890]),
        (1963, 2008, "cubic", [-0.55643, 0.01957, 0.03595, -0.00687, -0.14460]),
        (1963, 2024, "linear", None),
        (1963, 2024, "post1992", None),
    ],
}
AKK = {
    "max_experience": 39,
    "weight_years": [1967, 2002],
    "wage_years": [1963, 2003],
    "quartic_groups": [[1], [2], [3], [4, 5]],
    "regressions": [
        (1963, 1987, "linear", [-0.638, 0.026, -0.165]),
        (1963, 2003, "linear", [-0.462, 0.020, -0.004]),
        (1963, 2003, "post1992", [-0.612, 0.025, -0.007, -0.142]),
        (1963, 2024, "linear", None),
        (1963, 2024, "post1992", None),
    ],
}


@pytest.mark.parametrize(
    ("name", "pinned"), [("katz_murphy_aa", AA), ("katz_murphy_akk", AKK)]
)
def test_yaml_settings_and_published_numbers(name, pinned):
    spec = load_model_spec(CONFIG / f"{name}.yaml")
    params = spec.params

    assert spec.inputs == {"wages": "cps_wage_cells", "supply": "cps_labor_supply"}
    assert spec.schemes == {"educ_scheme": "cps_educ_educ5"}
    assert params["max_experience"] == pinned["max_experience"]
    assert params["gap"] == {
        "ln_column": "ln_wage_real_wk_mean",
        "college": [4, 5],
        "high_school": 2,
        "wage_method": "predicted",
        "weight_column": "weight_sum_wk",
        "quartic_groups": pinned["quartic_groups"],
        "weights": "hours",
        "weight_years": pinned["weight_years"],
        "cell_shares": "own",
    }
    assert params["supply"] == {
        "wage_column": "wage_real_wk_mean",
        "efficiency": "average",
        "college_share": {1: 0, 2: 0, 3: 0.5, 4: 1, 5: 1},
        "wage_years": pinned["wage_years"],
    }

    found = []
    for spec_of in params["regressions"]:
        published = spec_of.get("published")
        if published:
            terms = katz_murphy._TRENDS[spec_of["trend"]]
            assert set(published) == {"supply", "constant", *terms}
            published = [published[t] for t in ("supply", *terms, "constant")]
        found.append((*spec_of["years"], spec_of["trend"], published))
    assert found == pinned["regressions"]
