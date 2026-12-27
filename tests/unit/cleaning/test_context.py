import json
from collections.abc import Iterator
from pathlib import Path

import polars as pl
import pytest
import structlog
import yaml
from pydantic import ValidationError

from src.cleaning.context import (
    AllocationBand,
    AllocationConfig,
    CleaningContext,
    DeflatorTableConfig,
    DonorFrame,
    SourceProfile,
    TopcodeConfig,
    YearBandThreshold,
)
from src.harmonization.cps_tables import CPI_DEFLATOR

FIXTURES = Path(__file__).parent / "fixtures" / "config"
PRODUCTION_CONFIG = Path(__file__).parents[3] / "config" / "cleaning" / "cps"
CONFIG_ROOT = Path(__file__).parents[3] / "config" / "cleaning"
KNOWN_UNCOVERED_YEARS = {"error", "warning"}


def _context(**overrides: object) -> CleaningContext:
    return CleaningContext.from_config(
        config_dir=FIXTURES / "cps",
        source="ipums_cps_asec",
        crosswalks_dir=FIXTURES / "crosswalks",
        overrides=overrides or None,
    )


def test_from_config_builds_context_from_fixture_yaml() -> None:
    context = _context()

    assert context.source_profile.kind == "ipums_cps_asec"
    assert "Stage A" in context.source_profile.notes


def test_from_config_loads_crosswalk_csv_into_polars_dataframe() -> None:
    context = _context()

    assert isinstance(context.crosswalks["sample"], pl.DataFrame)
    assert context.crosswalks["sample"].columns == ["code", "label"]


def test_from_config_raises_when_source_profile_missing(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="source_profile.yaml"):
        CleaningContext.from_config(
            config_dir=tmp_path, source="ipums_cps_asec", crosswalks_dir=tmp_path
        )


def test_from_config_raises_when_source_profile_malformed(tmp_path: Path) -> None:
    (tmp_path / "source_profile.yaml").write_text(
        yaml.safe_dump({"kind": "not_a_real_source"})
    )

    with pytest.raises(ValueError):
        CleaningContext.from_config(
            config_dir=tmp_path, source="ipums_cps_asec", crosswalks_dir=tmp_path
        )


def test_from_config_raises_when_source_mismatch(tmp_path: Path) -> None:
    (tmp_path / "source_profile.yaml").write_text(yaml.safe_dump({"kind": "psid"}))

    with pytest.raises(ValueError, match="psid"):
        CleaningContext.from_config(
            config_dir=tmp_path, source="ipums_cps_asec", crosswalks_dir=tmp_path
        )


def test_context_is_frozen() -> None:
    context = CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))

    with pytest.raises(ValidationError):
        context.source_profile = SourceProfile(kind="psid")


def test_compute_hash_stable_for_identical_inputs() -> None:
    assert _context().compute_hash() == _context().compute_hash()


def test_compute_hash_changes_with_overrides() -> None:
    baseline = _context()
    overridden = _context(notes="a different note")

    assert baseline.compute_hash() != overridden.compute_hash()


def test_context_survives_pickle_deepcopy_and_json_dump() -> None:
    # Regression: freezing topcode/crosswalks into MappingProxyType at
    # construction previously broke pickle (needed by multiprocess
    # executors like Dagster's) and model_dump(mode="json").
    import copy
    import pickle

    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                uncovered_years="warning",
                thresholds=[
                    YearBandThreshold(
                        start_year=2000,
                        end_year=2000,
                        threshold=1.0,
                        match_mode="gte",
                    )
                ],
            )
        },
    )

    assert pickle.loads(pickle.dumps(context)).compute_hash() == context.compute_hash()
    assert copy.deepcopy(context).compute_hash() == context.compute_hash()
    assert context.model_dump(mode="json")["source_profile"]["kind"] == "ipums_cps_asec"


def test_json_dump_works_once_a_crosswalk_is_actually_loaded() -> None:
    # Regression: pl.DataFrame is an arbitrary type pydantic cannot serialize,
    # so model_dump(mode="json") raised PydanticSerializationError the moment
    # any crosswalk was present. The test above cannot catch this - its
    # fixture has no crosswalks, which is exactly why the bug survived it.
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        crosswalks={"occ": pl.DataFrame({"code": [1, 2], "label": ["a", "b"]})},
    )

    dumped = context.model_dump(mode="json", by_alias=True)

    assert dumped["crosswalks"] == {
        "occ": [{"code": 1, "label": "a"}, {"code": 2, "label": "b"}]
    }
    # Must be genuinely JSON-encodable, not merely dumpable.
    assert json.loads(json.dumps(dumped))["crosswalks"]["occ"][0]["label"] == "a"


def test_aliased_dump_round_trips_back_through_model_validate() -> None:
    # populate_by_name: without it the by_alias dump carries `topcode`/
    # `deflators`/`crosswalks` while the fields are named with a trailing
    # underscore, so a dump could never be re-validated into a context.
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        deflators={
            "cpi": DeflatorTableConfig(
                values={1980: 1.0}, base_year=1980, uncovered_years="warning"
            )
        },
    )

    restored = CleaningContext.model_validate(context.model_dump(mode="json"))

    assert restored.compute_hash() == context.compute_hash()
    assert dict(restored.deflators["cpi"].values) == {1980: 1.0}


def test_compute_hash_ignores_run_id() -> None:
    context_a = CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))
    context_b = CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))

    assert context_a.run_metadata.run_id != context_b.run_metadata.run_id
    assert context_a.compute_hash() == context_b.compute_hash()


def test_from_config_defaults_optional_subcontexts_when_yaml_absent() -> None:
    # The test fixture dir has no topcode/ directory -
    # from_config must tolerate that and return an empty dict, not raise.
    context = _context()

    assert context.topcode == {}


def test_from_config_loads_real_production_config() -> None:
    # No crosswalks_dir: there is no config/cleaning/crosswalks/ directory.
    # Passing one anyway would be silently tolerated and assert nothing.
    context = CleaningContext.from_config(
        config_dir=PRODUCTION_CONFIG, source="ipums_cps_asec"
    )

    wage = context.topcode["wage"]
    assert wage.multiplier == 1.5
    # D-59: 5 pre-1988 bands only; the 1988+ per-year block moved out.
    assert len(wage.thresholds) == 5
    assert all(b.start_year <= 1987 for b in wage.thresholds)
    band_1962 = next(b for b in wage.thresholds if b.start_year == 1962)
    assert band_1962.match_mode == "exact"

    # cpi.yaml is transcribed exactly from src.harmonization.cps_tables; the PCE
    # table has its own vintage (D-65).
    assert dict(context.deflators["cpi"].values) == CPI_DEFLATOR
    assert context.deflators["cpi"].uncovered_years == "warning"


def test_production_pce_deflator_is_the_d65_vintage() -> None:
    # D-65: DPCERG3A086NBEA index[2008] / index[year], 2008 = 89.170
    pce = CleaningContext.from_config(
        config_dir=PRODUCTION_CONFIG, source="ipums_cps_asec"
    ).deflators["gdp_pce"]

    assert sorted(pce.values) == list(range(1961, 2025))
    assert pce.base_year == 2008
    assert pce.uncovered_years == "error"
    assert pce.values[1962] == pytest.approx(89.170 / 15.886)  # 5.613118
    assert pce.values[1982] == pytest.approx(89.170 / 44.771)  # 1.991691
    assert pce.values[2008] == 1.0
    assert pce.values[2024] == pytest.approx(89.170 / 123.662)  # 0.721078


def test_from_config_loads_multiple_named_topcode_instances(tmp_path: Path) -> None:
    # Two files under topcode/ become two independently-keyed TopcodeConfig
    # instances - no new CleaningContext field needed per instance.
    (tmp_path / "source_profile.yaml").write_text(
        yaml.safe_dump({"kind": "ipums_cps_asec"})
    )
    topcode_dir = tmp_path / "topcode"
    topcode_dir.mkdir()
    (topcode_dir / "wage.yaml").write_text(
        yaml.safe_dump(
            {
                "multiplier": 1.5,
                "uncovered_years": "warning",
                "per_year": {1996: 150000},
            }
        )
    )
    (topcode_dir / "income.yaml").write_text(
        yaml.safe_dump(
            {
                "multiplier": 2.0,
                "uncovered_years": "warning",
                "per_year": {1996: 150000},
            }
        )
    )

    context = CleaningContext.from_config(
        config_dir=tmp_path, source="ipums_cps_asec", crosswalks_dir=tmp_path
    )

    assert context.topcode["wage"].multiplier == 1.5
    assert context.topcode["income"].multiplier == 2.0


def test_topcode_config_folds_pre_and_post_1988_blocks_into_one_list() -> None:
    # Authoring shorthand: two shape-identified raw blocks (a list of bands,
    # a compact {year: value} mapping) fold into the single `thresholds`
    # field - TopcodeConfig itself exposes no separate attribute per block.
    config = TopcodeConfig.model_validate(
        {
            "uncovered_years": "warning",
            "bands": [{"start_year": 1962, "end_year": 1964, "threshold": 90000}],
            "per_year": {1988: 99999, 1989: 95000},
        }
    )

    assert not hasattr(config, "bands")
    assert not hasattr(config, "per_year")
    assert [
        (b.start_year, b.end_year, b.threshold, b.match_mode) for b in config.thresholds
    ] == [
        (1962, 1964, 90000, "exact"),
        (1988, 1988, 99999, "gte"),
        (1989, 1989, 95000, "gte"),
    ]


def test_from_config_raises_when_optional_subcontext_malformed(tmp_path: Path) -> None:
    (tmp_path / "source_profile.yaml").write_text(
        yaml.safe_dump({"kind": "ipums_cps_asec"})
    )
    topcode_dir = tmp_path / "topcode"
    topcode_dir.mkdir()
    (topcode_dir / "wage.yaml").write_text(
        yaml.safe_dump({"multiplier": "not_a_float"})
    )

    with pytest.raises(ValueError, match="wage.yaml"):
        CleaningContext.from_config(
            config_dir=tmp_path, source="ipums_cps_asec", crosswalks_dir=tmp_path
        )


def test_from_config_raises_when_deflator_malformed(tmp_path: Path) -> None:
    (tmp_path / "source_profile.yaml").write_text(
        yaml.safe_dump({"kind": "ipums_cps_asec"})
    )
    deflator_dir = tmp_path / "deflators"
    deflator_dir.mkdir()
    (deflator_dir / "cpi.yaml").write_text(
        yaml.safe_dump({"values": {}, "base_year": 1980, "uncovered_years": "error"})
    )

    with pytest.raises(ValueError, match=r"cpi\.yaml.*DeflatorTableConfig"):
        CleaningContext.from_config(config_dir=tmp_path, source="ipums_cps_asec")


def test_from_config_overrides_are_merged_into_source_profile() -> None:
    assert _context(notes="overridden").source_profile.notes == "overridden"


def test_from_config_raises_when_override_kind_mismatches_source() -> None:
    with pytest.raises(ValueError, match="psid"):
        _context(kind="psid")


def test_empty_thresholds_is_rejected() -> None:
    with pytest.raises(ValueError, match="thresholds"):
        TopcodeConfig(uncovered_years="warning", thresholds=[])


def test_inverted_single_band_is_rejected() -> None:
    # Regression: start_year > end_year must be caught even with only one
    # band - is_between(start, end) would silently match nothing.
    with pytest.raises(ValueError, match="start_year > end_year"):
        TopcodeConfig(
            uncovered_years="warning",
            thresholds=[
                YearBandThreshold(
                    start_year=1990, end_year=1980, threshold=5.0, match_mode="gte"
                )
            ],
        )


def test_inverted_last_band_among_several_is_rejected() -> None:
    with pytest.raises(ValueError, match="start_year > end_year"):
        TopcodeConfig(
            uncovered_years="warning",
            thresholds=[
                YearBandThreshold(
                    start_year=1980, end_year=1985, threshold=5.0, match_mode="gte"
                ),
                YearBandThreshold(
                    start_year=2000, end_year=1990, threshold=6.0, match_mode="gte"
                ),
            ],
        )


def test_overlapping_bands_are_rejected() -> None:
    with pytest.raises(ValueError, match="overlapping bands"):
        TopcodeConfig(
            uncovered_years="warning",
            thresholds=[
                YearBandThreshold(
                    start_year=1980, end_year=1990, threshold=5.0, match_mode="gte"
                ),
                YearBandThreshold(
                    start_year=1985, end_year=1995, threshold=6.0, match_mode="gte"
                ),
            ],
        )


def test_thresholds_cannot_be_mutated_after_construction() -> None:
    config = TopcodeConfig(
        uncovered_years="warning",
        thresholds=[
            YearBandThreshold(
                start_year=1980, end_year=1990, threshold=5.0, match_mode="gte"
            )
        ],
    )

    assert isinstance(config.thresholds, tuple)
    with pytest.raises(AttributeError):
        config.thresholds.append(  # type: ignore[attr-defined]
            YearBandThreshold(
                start_year=2000, end_year=2000, threshold=6.0, match_mode="gte"
            )
        )


def test_deflator_table_config_empty_values_is_rejected() -> None:
    with pytest.raises(ValueError, match="values"):
        DeflatorTableConfig(values={}, base_year=1980, uncovered_years="warning")


def test_deflator_table_config_requires_base_year() -> None:
    with pytest.raises(ValidationError, match="base_year"):
        DeflatorTableConfig(values={1980: 1.0}, uncovered_years="warning")


def test_deflator_table_config_rejects_base_value_not_one() -> None:
    with pytest.raises(ValueError, match=r"values\[1980\] must be 1\.0"):
        DeflatorTableConfig(
            values={1980: 1.5, 1981: 1.0}, base_year=1980, uncovered_years="warning"
        )


def test_deflator_table_config_rejects_base_year_missing_from_values() -> None:
    with pytest.raises(ValueError, match=r"values\[1990\] must be 1\.0"):
        DeflatorTableConfig(
            values={1980: 1.0}, base_year=1990, uncovered_years="warning"
        )


def test_production_deflators_use_base_year_2008_and_expose_1982_pce() -> None:
    context = CleaningContext.from_config(
        config_dir=PRODUCTION_CONFIG, source="ipums_cps_asec"
    )

    for name in ("cpi", "gdp_pce"):
        assert context.deflators[name].base_year == 2008
        assert context.deflators[name].values[2008] == 1.0
    # 83.7 reads this value as the 1982-dollar anchor of the wage floors.
    assert context.deflators["gdp_pce"].values[1982] == pytest.approx(89.170 / 44.771)


def test_deflator_table_config_values_view_cannot_be_mutated() -> None:
    config = DeflatorTableConfig(
        values={1980: 1.0}, base_year=1980, uncovered_years="warning"
    )

    assert dict(config.values) == {1980: 1.0}
    with pytest.raises(TypeError):
        config.values[1990] = 2.0  # type: ignore[index]


def test_deflator_table_config_survives_pickle_and_json_dump() -> None:
    import pickle

    config = DeflatorTableConfig(
        values={1980: 1.0, 1981: 1.6}, base_year=1980, uncovered_years="error"
    )

    assert pickle.loads(pickle.dumps(config)).values == config.values
    dumped = config.model_dump(mode="json", by_alias=True)
    assert dumped["values"] == {"1980": 1.0, "1981": 1.6}
    assert dumped["base_year"] == 1980
    assert dumped["uncovered_years"] == "error"


def _iter_uncovered_years(node: object) -> Iterator[object]:
    """Every `uncovered_years` value anywhere in a parsed YAML tree."""
    if isinstance(node, dict):
        if "uncovered_years" in node:
            yield node["uncovered_years"]
        for value in node.values():
            yield from _iter_uncovered_years(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_uncovered_years(item)


def test_config_root_is_discoverable() -> None:
    # Without this, the parametrised test below would silently collect zero
    # cases (and pass) if CONFIG_ROOT ever moved.
    assert sorted(CONFIG_ROOT.rglob("*.yaml"))


@pytest.mark.parametrize(
    "config_path", sorted(CONFIG_ROOT.rglob("*.yaml")), ids=lambda p: str(p.name)
)
def test_every_config_declares_a_known_uncovered_years_policy(
    config_path: Path,
) -> None:
    # The model coerces an unrecognised policy to "error", so a stale ("skip")
    # or typo'd value would NOT fail to load - it would silently become strict.
    # Read the raw YAML, before any coercion.
    raw = yaml.safe_load(config_path.read_text()) or {}
    for value in _iter_uncovered_years(raw):
        assert value in KNOWN_UNCOVERED_YEARS, (
            f"{config_path} declares uncovered_years={value!r}; "
            f"allowed: {sorted(KNOWN_UNCOVERED_YEARS)}"
        )


@pytest.mark.parametrize(
    "given", ["skpi", "WARNING", " warning ", "", None, True, 123, [], {}]
)
def test_unknown_uncovered_years_falls_back_to_error_and_logs(given: object) -> None:
    # Fail closed: a policy that cannot be read must never become the
    # permissive one. The log line is the only trace, hence the assertion.
    with structlog.testing.capture_logs() as logs:
        config = DeflatorTableConfig(
            values={1980: 1.0}, base_year=1980, uncovered_years=given
        )

    assert config.uncovered_years == "error"
    assert [entry["event"] for entry in logs] == ["uncovered_years_coerced"]


def test_renamed_skip_policy_is_rejected_not_coerced() -> None:
    # A stale `skip` must fail loudly: coercing it to "error" would turn a
    # tolerant production config strict with nothing in the diff to show it.
    with pytest.raises(ValidationError, match="renamed to 'warning'"):
        DeflatorTableConfig(values={1980: 1.0}, base_year=1980, uncovered_years="skip")


def test_uncovered_years_stays_required() -> None:
    # Missing is not the same as unreadable: declaring the policy is a
    # methodology decision, so it is never inferred.
    with pytest.raises(ValidationError, match="uncovered_years"):
        DeflatorTableConfig(values={1980: 1.0}, base_year=1980)


def test_production_config_needs_no_uncovered_years_coercion() -> None:
    with structlog.testing.capture_logs() as logs:
        CleaningContext.from_config(
            config_dir=PRODUCTION_CONFIG, source="ipums_cps_asec"
        )

    assert [e for e in logs if e["event"] == "uncovered_years_coerced"] == []


def test_stale_skip_in_a_config_file_names_the_file(tmp_path: Path) -> None:
    # from_config wraps ValidationError as ValueError - the file path is what
    # makes the rename actionable.
    (tmp_path / "source_profile.yaml").write_text(
        yaml.safe_dump({"kind": "ipums_cps_asec"})
    )
    deflators_dir = tmp_path / "deflators"
    deflators_dir.mkdir()
    (deflators_dir / "cpi.yaml").write_text(
        yaml.safe_dump(
            {"values": {1980: 1.0}, "base_year": 1980, "uncovered_years": "skip"}
        )
    )

    with pytest.raises(ValueError) as excinfo:
        CleaningContext.from_config(config_dir=tmp_path, source="ipums_cps_asec")

    message = str(excinfo.value)
    assert "cpi.yaml" in message
    assert "renamed to 'warning'" in message


def test_wage_topcode_covers_1962_to_1987_only() -> None:
    # D-59: INCWAGE bands stop at survey year 1987; the 1988+ MAXWG block (with
    # its unexplained 1996-2002 collapse) moved to the component configs.
    context = CleaningContext.from_config(
        config_dir=PRODUCTION_CONFIG, source="ipums_cps_asec"
    )
    thresholds = context.topcode["wage"].thresholds

    assert min(t.start_year for t in thresholds) == 1962
    assert max(t.end_year for t in thresholds) == 1987
    assert {t.match_mode for t in thresholds} == {"exact"}


def _band(start: int, end: int, codes: tuple[int, ...] = (1,)) -> AllocationBand:
    return AllocationBand(start_year=start, end_year=end, allocated_codes=codes)


def _allocation_config(
    bands: tuple[AllocationBand, ...], not_allocated: tuple[int, ...] = (0,)
) -> AllocationConfig:
    return AllocationConfig(
        not_allocated_codes=not_allocated, bands=bands, uncovered_years="error"
    )


def test_from_config_exposes_wage_allocation() -> None:
    context = CleaningContext.from_config(
        config_dir=PRODUCTION_CONFIG, source="ipums_cps_asec"
    )

    wage = context.allocation["wage"]
    assert wage.not_allocated_codes == (0,)
    assert len(wage.bands) == 1
    assert (wage.bands[0].start_year, wage.bands[0].end_year) == (1962, 2025)
    assert wage.bands[0].allocated_codes == (1, 2, 3)
    assert wage.uncovered_years == "error"


def test_allocation_empty_without_directory(tmp_path: Path) -> None:
    (tmp_path / "source_profile.yaml").write_text(
        yaml.safe_dump({"kind": "ipums_cps_asec"})
    )

    context = CleaningContext.from_config(config_dir=tmp_path, source="ipums_cps_asec")

    assert dict(context.allocation) == {}


@pytest.mark.parametrize(
    ("bands", "not_allocated", "message"),
    [
        ((), (0,), "empty"),
        ((_band(2000, 1999),), (0,), "start_year > end_year"),
        ((_band(1962, 1990), _band(1990, 2025)), (0,), "overlapping"),
        ((_band(1962, 2025, ()),), (0,), "no allocated_codes"),
        ((_band(1962, 2025, (0, 1)),), (0,), "intersect"),
    ],
)
def test_allocation_config_rejects_bad_bands(
    bands: tuple[AllocationBand, ...], not_allocated: tuple[int, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _allocation_config(bands, not_allocated)


def test_allocation_file_error_names_path(tmp_path: Path) -> None:
    (tmp_path / "source_profile.yaml").write_text(
        yaml.safe_dump({"kind": "ipums_cps_asec"})
    )
    allocation_dir = tmp_path / "allocation"
    allocation_dir.mkdir()
    (allocation_dir / "bad.yaml").write_text(
        yaml.safe_dump(
            {"not_allocated_codes": [0], "bands": [], "uncovered_years": "error"}
        )
    )

    with pytest.raises(ValueError, match="bad.yaml"):
        CleaningContext.from_config(config_dir=tmp_path, source="ipums_cps_asec")


def test_allocation_enters_hash() -> None:
    profile = SourceProfile(kind="ipums_cps_asec")

    def build(end: int, codes: tuple[int, ...] = (1, 2, 3)) -> CleaningContext:
        return CleaningContext(
            source_profile=profile,
            allocation={"wage": _allocation_config((_band(1962, end, codes),))},
        )

    assert build(2025).compute_hash() == build(2025).compute_hash()
    assert build(2025).compute_hash() != build(2024).compute_hash()
    assert build(2025).compute_hash() != build(2025, (1, 2)).compute_hash()


def _donor_context(sha: dict[int, str] | None) -> CleaningContext:
    donors = (
        None
        if sha is None
        else {"cps_1976_78": DonorFrame(frame=pl.DataFrame({"a": [1, 2]}), sha256=sha)}
    )
    return CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        donors=donors or {},
    )


def test_context_without_donors_hashes_as_before_donors_existed() -> None:
    assert (
        _donor_context(None).compute_hash()
        == "07b35f92d2a73183770f32334d1f2590105fc45b158dad9f956e5e508e4a2368"  # pragma: allowlist secret
    )


def test_donor_sha256_enters_hash() -> None:
    base = {1976: "a", 1977: "b"}
    assert _donor_context(base).compute_hash() != _donor_context(None).compute_hash()
    assert (
        _donor_context(base).compute_hash()
        == _donor_context({1977: "b", 1976: "a"}).compute_hash()
    )
    assert (
        _donor_context(base).compute_hash()
        != _donor_context({1976: "a", 1977: "c"}).compute_hash()
    )


def test_donor_rows_do_not_enter_hash() -> None:
    other = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        donors={
            "cps_1976_78": DonorFrame(
                frame=pl.DataFrame({"a": [9]}), sha256={1976: "a", 1977: "b"}
            )
        },
    )
    assert other.compute_hash() == _donor_context({1976: "a", 1977: "b"}).compute_hash()


def test_donors_dump_as_sha256_and_height_and_view_is_read_only() -> None:
    ctx = _donor_context({1976: "a"})
    dumped = ctx.model_dump(mode="json", by_alias=True)
    assert dumped["donors"] == {"cps_1976_78": {"sha256": {"1976": "a"}, "height": 2}}
    with pytest.raises(TypeError):
        ctx.donors["x"] = ctx.donors["cps_1976_78"]  # type: ignore[index]


def test_from_config_passes_donors_through() -> None:
    donor = DonorFrame(frame=pl.DataFrame({"a": [1]}), sha256={1976: "a"})
    ctx = CleaningContext.from_config(
        config_dir=FIXTURES / "cps", source="ipums_cps_asec", donors={"d": donor}
    )
    assert ctx.donors["d"] is donor


def test_crosswalk_column_that_starts_empty_keeps_its_dtype(tmp_path: Path) -> None:
    # 200 empty cells before the first value: the dtype comes from every row.
    rows = "".join(f"{code},\n" for code in range(200)) + "200,true\n"
    (tmp_path / "xw.csv").write_text("code,flag\n" + rows)

    context = CleaningContext.from_config(
        config_dir=FIXTURES / "cps",
        source="ipums_cps_asec",
        crosswalks_dir=tmp_path,
    )

    assert context.crosswalks["xw"]["flag"].dtype == pl.Boolean
    assert context.crosswalks["xw"]["flag"].to_list() == [None] * 200 + [True]
