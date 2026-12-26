# IPUMS CPS extraction: structure and logic

How raw IPUMS CPS microdata gets from the IPUMS API onto disk. Covers
`src/extractors/ipums/ipums_api.py`, `src/extractors/ipums/ipums_coverage.py`,
`src/extractors/ipums/ipums_request.py`, `src/pipelines/ipums_extract_pipeline.py`,
`src/jobs/extract_ipums.py`, and the relevant bits of `src/config/sources.py`.

## Why this isn't a simple "download and save"

Every `submit_extract` call against the IPUMS API counts against the user's
account extract-request history/quota, and a submitted extract is a fixed,
immutable snapshot of exactly the samples + variables you asked for. BEA's
extractor (the pattern this one nominally mirrors) always re-downloads on
every call, because BEA revises published tables between vintages. IPUMS is
the opposite: re-submitting an extract you've already got is pure waste.

The problem this creates: research needs grow incrementally. You start with
2006 and `AGE`/`SEX`; later you want 1962-2025; later still you realize you
also need `STATEFIP`. Naively, that's three full extract submissions. What
this extractor actually does is track *what's already been pulled* and, on
each new request, submit only what's missing - split into up to two API
calls if both new years and new variables are needed at once.

## On-disk layout

```
data/raw/ipums/{collection}/
├── _MANIFEST.yaml                    ← append-only log, one entry per extract() call
├── _COVERAGE.yaml                    ← derived summary, rebuilt every extract_incremental() run
├── {collection}_{extract_id:05d}.dat.gz   ← raw fixed-width microdata
└── {collection}_{extract_id:05d}.xml      ← DDI 2.5 codebook for that extract
```

For the real `cps` collection in this repo, that currently looks like:

```
data/raw/ipums/cps/
├── _MANIFEST.yaml
├── _COVERAGE.yaml
├── cps_00030.dat.gz   (64 samples, 1962-2025 "_03s", 28 variables)
├── cps_00030.xml
├── cps_00033.dat.gz   (1 sample, 6 new variables)
├── cps_00033.xml
├── cps_00034.dat.gz   (63 samples, same 6 new variables)
└── cps_00034.xml
```

Entry paths (`file_path`, `metadata.ddi_path`) are written relative to the directory that
holds `_MANIFEST.yaml`, and readers resolve them against it through
`src.extractors.manifest.resolve_manifest_path` (D-29), so the collection directory can move.
Older entries with an absolute path that no longer exists are found by file name in that
directory.

`_MANIFEST.yaml` is the source of truth. `_COVERAGE.yaml` is a disposable,
read-optimized *derived* index - never hand-edited, fully overwritten on
every `extract_incremental()` call (atomically: written to a `.tmp` file
and renamed into place), never itself consulted for correctness.

## Usage example

The request of a research is `config/cleaning/<name>/extract.yaml` (D-96). The job prints what is
still missing on disk, without network, and downloads it only with `--submit`:

```bash
uv run python -m src.jobs.extract_ipums --config cps            # the plan
uv run python -m src.jobs.extract_ipums --config cps --submit   # spends the extract quota
uv run python -m src.jobs.ipums_bronze parse                    # raw -> bronze
```

A new sample is refused when its year is already held from another sample, because bronze is one
file per year. From Python, the pipeline function loops `IPUMSExtractor.extract_incremental` over a
list of requests, without that check:

```python
from src.config.settings import settings
from src.config.sources import IPUMSExtractRequest
from src.pipelines.ipums_extract_pipeline import extract_ipums_extracts

request = IPUMSExtractRequest(
    collection="cps",
    samples=("cps2006_03s",),
    variables=("AGE", "SEX"),
    description="econ-ge CPS extract",
)

records = extract_ipums_extracts(
    api_key=settings.ipums_api_key,
    extracts=[request],
)
# records: list[ExtractionRecord], one per extract actually submitted -
# empty if this exact request was already fully covered on disk.
```

For a single request outside that pipeline (e.g. ad hoc
in a notebook), call the extractor directly - this is what
`extract_ipums_extracts` does under the hood, one request at a time:

```python
from src.extractors.ipums.ipums_api import IPUMSExtractor

extractor = IPUMSExtractor(api_key=settings.ipums_api_key)
records = extractor.extract_incremental(
    collection="cps",
    samples=("cps2006_09s",),
    variables=("AGE", "SEX"),
)
```

## Two layers: a primitive, and a planner on top of it

```
                    ┌───────────────────────────────────┐
                    │   extract_incremental()            │  <- what pipelines call
                    │   "get me these samples/variables,  │
                    │    submit only what's missing"      │
                    └──────────────┬──────────────────────┘
                                   │ plans 0, 1, or 2 calls to:
                                   ▼
                    ┌───────────────────────────────────┐
                    │   extract()                        │  <- the primitive
                    │   "submit-or-reuse this EXACT       │
                    │    (samples, variables, structure,  │
                    │    quality-flags) request"          │
                    └──────────────┬──────────────────────┘
                                   │ on a cache miss:
                                   ▼
                    ┌───────────────────────────────────┐
                    │   ipumspy.IpumsApiClient            │
                    │   submit_extract → wait_for_extract │
                    │   → download_extract                │
                    └───────────────────────────────────┘
```

### `extract()` - the primitive

`IPUMSExtractor.extract(collection, samples, variables, ...)` handles one
concrete request:

1. **Check for a match.** `find_matching_extract(collection_dir, samples,
   variables, data_structure, data_quality_flags)` scans `_MANIFEST.yaml`
   for an entry whose `samples` set is *exactly* equal to what's requested,
   whose `variables` are a *superset* of what's requested, and whose
   `data_structure`/`data_quality_flags` match exactly too (a rectangular
   pull and a hierarchical pull of the same samples/variables are not
   interchangeable) - with both its `.dat.gz` and `.xml` still present on
   disk. If found, and `force=False`, reuse it - no API call.
2. **Otherwise, submit.** Build an `ipumspy.MicrodataExtract`, then
   `submit_extract` → `wait_for_extract` (blocks with its own backoff until
   IPUMS reports `"completed"`) → `download_extract`. Files land as
   `{collection}_{extract_id:05d}.dat.gz` / `.xml`. If either expected file
   is missing right after download, `extract()` raises `FileNotFoundError`
   immediately (listing what actually landed on disk) rather than silently
   recording a manifest entry that points at nothing.
3. **Record it.** Build an `ExtractionRecord` (source, extraction_id,
   checksum, metadata - including `samples`, `variables`, `data_structure`,
   `data_quality_flags`, `request_kind`, `cached`, and `force`) and append it
   to `_MANIFEST.yaml` - **on every call, including cache hits**, so the
   manifest is a full audit trail of every request made, not just the ones
   that hit the network.

```
extract(collection, samples, variables, data_structure, data_quality_flags,
        request_kind="new_samples", force=False)
│
├─ force=True? ──────────────────────────────────────────► skip to submit
│
├─ find_matching_extract() finds an exact-samples + variables-subset +
│  matching-structure/quality-flags entry, files still on disk?
│     │
│     ├─ yes ──► reuse (data_path, ddi_path, extract_id); log "ipums_extract_cached"
│     │
│     └─ no ───► MicrodataExtract(...) → submit_extract → wait_for_extract
│                → download_extract → verify both files landed
│                → log "ipums_extract_complete"
│
└─ append_to_manifest(record with metadata incl. request_kind, force, cached: bool)
```

Why *exact* sample-set match and not "samples ⊆ covered"? Because `extract()`
is a low-level primitive that's only ever called with a precise
(samples, variables) pair already computed by the planner below - it doesn't
need to be clever, just correct and idempotent for repeat calls with the
identical arguments.

Constructing an `IPUMSExtractor` without either a real `api_key` or an
explicit `client` (e.g. a test double) raises `ValueError` immediately - a
silently empty API key used to only fail later, deep inside `ipumspy`.

### `extract_incremental()` - the planner

`IPUMSExtractor.extract_incremental(collection, samples, variables, ...)` is
what `pipelines.ipums_extract_pipeline.extract_ipums_extracts` actually
calls. It:

1. Builds a `CollectionCoverage` from the manifest
   (`extractors.ipums.ipums_coverage.build_coverage`).
2. Diffs the request against it (`plan_delta_requests`).
3. Calls `extract()` once per planned delta (0, 1, or 2 times).
4. Rebuilds and saves `_COVERAGE.yaml`.

#### The coverage model

```python
SampleCoverage(variables: frozenset[str], extraction_ids: tuple[str, ...])
CollectionCoverage(collection: str, samples: dict[sample_id, SampleCoverage])
```

`build_coverage()` reads every `_MANIFEST.yaml` entry, **drops any entry
whose `.dat.gz` or `.xml` no longer exists on disk** (a manifest entry
doesn't mean the data is still there - files can be deleted independently),
and unions each surviving entry's `variables` into every sample it covers.
Repeat manifest entries pointing at the same `extraction_id` (e.g. from
cache-hit calls) are de-duplicated.

#### The four-way decision

`plan_delta_requests(coverage, samples, variables)`:

```
for each requested sample:
    not in coverage at all?          → "new"   (needs every requested variable)
    in coverage, missing a variable? → "stale" (needs just the missing ones)
    in coverage, has everything?     → nothing to do for this sample

┌──────────────────┬──────────────────┬────────────────────────────────────┐
│  new samples?     │  stale samples?  │  result                            │
├──────────────────┼──────────────────┼────────────────────────────────────┤
│  no               │  no              │  [] - nothing to submit            │
│  yes              │  no              │  1 extract: new samples,           │
│                   │                  │    request_kind="new_samples",     │
│                   │                  │    full requested variable list    │
│  no               │  yes             │  1 extract: stale samples,         │
│                   │                  │    request_kind="variable_delta",  │
│                   │                  │    union of missing variables only │
│  yes              │  yes             │  both of the above, in that order  │
└──────────────────┴──────────────────┴────────────────────────────────────┘
```

One MicrodataExtract applies a single variable list across every sample in
it, so a "variable_delta" extract pulls the *union* of missing variables
across all its stale samples - which may fetch a variable a particular
sample already had. Harmless; the parsing side dedupes on merge (see the
parsing doc).

`request_kind` is written into the manifest entry's `metadata` at submit
time specifically so the *parsing* side never has to re-derive "was this a
fresh pull or a top-up?" - it just reads the tag.

### `force=True` isn't just "resubmit everything the same way"

Both `extract()` and `extract_incremental()` accept `force`. On `extract()`
it's simple: bypass `find_matching_extract` and submit fresh, exactly as
asked, without touching any previously-downloaded files.

On `extract_incremental()` it's smarter than "one big forced pull," because
a forced pull covering samples that were *already known* has to come back
through parsing as a `variable_delta` (so parsing merges it in-place,
correcting just the requested variables) rather than a `new_samples` pull
(which parsing would treat as a full-file rewrite, silently dropping every
other column already sitting in that year's bronze file). So `force=True`
still splits the request by sample-membership in current coverage:

```
force=True path:
  known_samples = [s in samples if s already in coverage]
  new_samples   = [s in samples if s not yet in coverage]

  groups = [(new_samples, "new_samples")]   if new_samples else []
         + [(known_samples, "variable_delta")] if known_samples else []

  one extract() call per group present, each force=True
```

This is why the docstring says "with force=True, two extracts may be
submitted" - forcing a refresh across a mix of brand-new and already-known
samples produces exactly the same two-extract split as the non-forced path,
just without the missing-variable diffing that decides *whether* to act.

## Worked example (this repo's real `cps` collection)

```
Request:  samples=[cps1962_03s ... cps2025_03s] (64), 34 variables

Step 1 (already happened, weeks ago):
  coverage is empty → plan = [new_samples: all 64 samples, all 34 vars]
  → submitted as cps_00030 ... except IPUMS's extract only ended up with
    28 of the 34 requested variables actually resolvable at the time
    (STATEFIP, FULLPART, AHRSWORKT, WHYNWLY, POPSTAT, SRCEARN were added
    to the request later)

Step 2 (later, same 64 samples + all 34 variables requested again):
  coverage: all 64 samples covered, but each is missing 6 variables
  → plan = [variable_delta: those samples, variables=[the 6 missing ones]]
  → submitted as cps_00033 (partial run) / cps_00034 (the rest)

Step 3 (re-running the identical request today):
  coverage: all 64 samples now have all 34 variables
  → plan = [] → "ipums_extract_already_covered" logged, no API call
```

This is exactly what `data/raw/ipums/cps/_MANIFEST.yaml` shows today:
`cps_00030` with `request_kind: None` (written before this logic existed -
treated as `"new_samples"`), `cps_00033`/`cps_00034` tagged
`"variable_delta"`.

## Where sample IDs and variable lists come from

Extraction never turns a bare year into a sample ID automatically - IPUMS
has no clean API for that (`IpumsApiClient.get_all_sample_info(collection)`
returns free-text descriptions, not a structured year field, and CPS alone
has multiple sample "flavors" per year - monthly `_MMs` vs ASEC `_03s`).
Requests are defined explicitly as exact sample ID strings:

- `sources.IPUMSExtractRequest(collection, samples, variables, description)`
  - a plain `NamedTuple` of tuples, not tied to the API in any way.
- `config/cleaning/<name>/extract.yaml` - the samples and variables of one research, read by
  `ipums_request.load_extract_request`. The Katz-Murphy list is in `config/cleaning/cps/`.

"Years" only ever show up as a *derived label*
(`extractors.ipums.ipums_coverage.parse_sample_year`, a best-effort first-4-digits
regex over a sample id, e.g. `"cps2006_09s" → 2006`) used for
`_COVERAGE.yaml`'s human-readable summary and for the parsing side's skip
check - never for the match/diff logic itself, which always compares exact
sample-id strings.
