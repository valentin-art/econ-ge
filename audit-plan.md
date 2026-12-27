# Code audit plan (phases and blocks)

A full review of the existing code base: bugs, methodology errors, duplicates,
simplifications, dead code, violations of `CLAUDE.md`, gaps in the tests. An audit adds no
features. The model is `ARCHITECTURE.md`, decisions are `DECISIONS.md`; this file holds only
the order of the audit. `/run-audit` runs it (`.claude/skills/run-audit/SKILL.md`).

Size on 2026-12-23 (lines of Python/SQL/YAML): `src/extractors` 2.2k, `src/cleaning` 1.6k,
`src/parsers` 1.3k, `src/pipelines` 1.2k, `src/transforms` 0.6k, `src/harmonization` 0.6k,
`src/config` 0.5k, `src/jobs` 0.3k, `src/schemas` 0.3k, `src/input_output` 0.2k,
`dbt/models` 0.4k, `orchestration` 0.1k; tests 9.6k.

## Principles

- **A block is the unit of work:** one reviewer run (1–2.5k source lines), one branch
  `audit/<block>`, one PR, one report. A phase only groups the blocks of one layer.
- **Finding and fixing are separate steps.** The reviewer changes nothing; `developer` fixes
  only the findings the user accepted.
- **The user decides** what to fix, whether `developer`'s work is good, and when to close a
  block. The target for closing is grade A- with no must-fix. The user reads the code,
  commits and merges the PR.
- **A refactor preserves behavior.** In a simplification, methodology YAML, schemas and
  expected test values do not change. If one does, the fix is a bug fix and the report names
  the updated tests and files.
- **Bottom up, along the data flow:** extractors → parsers and schemas → cleaning → BEA
  features → IO, pipelines and jobs → dbt and orchestration → cross-cutting checks. A block
  starts from a `main` that holds the earlier blocks, so a higher layer is reviewed against
  the already fixed lower one.
- **Cross-module duplicates are invisible inside a block.** Phase A0 finds them with tools
  and phase A7 with cross-cutting checks; A0's findings go to the blocks whose files they touch.
- The rules of `CLAUDE.md` hold as during development. A finding that needs a new
  methodological rule is decided by the user and recorded in `DECISIONS.md`.
- `aa_clean/` (legacy Stata) and `notebooks/` are not audited; `aa_clean/` is the reference
  the cleaning rules are checked against.

## Block lifecycle

1. **Review.** The orchestrator creates `audit/<block>` from `main` and runs `code-reviewer`
   on the block's files with the audit focus and the block's risk map. Report:
   `docs/audit/<block>.md` (English, committed).
2. **Triage.** For each new finding the user decides: `fix`, `defer` (to the backlog, with a
   reason), `reject` (with a reason, so it is not found again) or an answer to a `decision`.
3. **Fixes.** `developer` fixes the `fix` findings (model by the skill's table); groups of
   only tests go to `test-writer`. The orchestrator runs `gate.sh` and stops: it shows the
   changed files and proposes a commit message and the `git add` list. The user reads the
   code, accepts it or asks for edits, and commits.
4. **PR.** After the commit and the user's approval the orchestrator pushes the branch; in
   the first round it opens the PR (`gh pr create`), whose body links the report. Only the
   user merges.
5. **Re-review.** `code-reviewer` checks `main...audit/<block>` and re-grades the block,
   updating the same report. Then step 2 again.
6. **Close.** The user closes the block when every topic of the risk map was covered by at
   least one pass and the last pass found no must-fix. The orchestrator writes the summary.

Push and PR only for `audit/*` branches and only after approval. No `merge`, `reset` or
`--force`.

### Block report `docs/audit/<block>.md`

```
# A3.1 Cleaning core
Files: src/cleaning/base.py, ... · Branch: audit/A3.1 · PR: #25
Status: open | closed · Grade: B+ (round 2)

## Findings
### F-A3.1-07 · methodology · Major · confirmed · must-fix · outcome: fix · fixed (round 1)
`src/cleaning/steps/deflator_merge.py:88` — deflator joined on survey year, income is last year's.
Fix: join on `YEAR - 1`. Tests: `test_deflator_merge.py::test_income_year_shift`.

## Rounds
- Round 1 (2027-01-10): grade B-, 12 findings (must-fix 2). Fixed 9, defer 2, reject 1.

## Summary
(at close: final grade, rounds, fixed, defer with reasons, carried findings)
```

- A finding id is `F-<block>-<nn>` and is never reused. A fixed or rejected finding stays in
  the report with its status.
- Categories: `bug`, `methodology` (a result that disagrees with the rule's source),
  `provenance`, `rule` (a `CLAUDE.md`/`ARCHITECTURE.md` violation), `duplicate`,
  `simplification`, `dead code`, `test` (a rule without a test, or a test fitted to the
  output), `performance`, `documentation` (a doc contradicts the code).
- A Nit or a simplification is `cheap-fix` only with a class and its proof: `dead code` (why
  it is unreachable), `rule duplicate` (both `file:line`), `doc contradicts code` (both
  quotes), `A0 lint` (a hit an A0 decision assigns to this block). Without a class: `defer`.
- Grades: A, A-, B+, B, B-, C, D. A- means no must-fix, only small things left.
- Commits: `EP-<block>: <Past-tense summary>`, e.g. `EP-A3.1: Merged the year-band lookups`.
  The letter `A` never clashes with phase numbers. Fixes are committed in groups: each
  must-fix and each methodology or schema change on its own, cheap-fixes by theme.

### Audit focus (passed to the reviewer)

The reviewer works by its rubric (`.claude/review_code.prompt.md`). In an audit, also:
- duplicates inside the block and with the modules in A0's findings; existing shared
  helpers that are not used;
- dead code: functions, schema fields, branches, parameters without callers (checked with
  `codegraph_explore`, not one grep); leftovers of the pandas → Polars move;
- parallel structures that must stay in sync (the YAML tables and `cps_tables.py`, column
  lists in schemas and pipelines);
- defensive branches that cannot fire under the invariants of the constructors and of
  `CleaningContext.from_config` validation;
- pass-through layers: a function that only forwards its arguments;
- methodology against its source: each cleaning rule against `aa_clean/` (via
  `docs/aa_clean_cleaning_procedures.md`) or the `D-n` that replaced it;
- comments and docstrings that contradict the code.

### Block risk map

Topics at least one reviewer pass checks explicitly; each round section of the report
records which it covered. The reviewer proposes the map in round 1, the user approves it, and
it is written into the phase section below («Risk map A3.1: …»). Typical topics: survey year
vs income year; the year regimes (pre-1976 weeks, 1992 education, topcode changes);
missing/NIU codes; weights; deflator base year; join coverage and row loss; null vs NaN;
manifest/cache integrity; bronze column contract across years; idempotent re-runs.

---

## Phase A0. Baseline metrics

- **Block A0:** a map of hot spots before reading code, no LLM review.
- **Scope** (no new project dependencies; tool versions at least two weeks old):
  - duplicates: `pylint --enable=duplicate-code` (`.claude/scripts/dup_check.sh`);
  - dead code: `vulture` on `src/`;
  - test coverage per module (`pytest-cov` through a one-off `uv run --with`);
  - a trial ruff run with stricter sets (`B`, `SIM`, `PL`, `RET`, `PIE`, `ARG`, `ERA`,
    `PERF`, `PD`) — report only, the config does not change;
  - the largest functions and files;
  - mypy findings on `src/` (pre-commit's mypy hook).
- **Result:** `docs/audit/A0.md` — findings mapped to blocks A1–A6. Whether to adopt new
  ruff rules is the user's call.

## Phase A1. Extraction

- **A1.1 IPUMS extraction:** `src/extractors/ipums/`, `src/extractors/manifest.py`,
  `src/extractors/base.py` (≈1.7k).
- **A1.2 BEA and CPS extraction:** `src/extractors/bea/`, `src/extractors/cps/` (≈0.5k).

Special attention: manifest and cache integrity (checksums, truncated files), coverage
planning, API error handling and retries, nothing written outside `Settings.paths`.

## Phase A2. Parsing and schemas

- **A2.1 Parsers and bronze schemas:** `src/parsers/`, `src/schemas/`, `src/config/parsing.py`
  (≈1.7k).

Special attention: the bronze column contract across years, year repair, dictionary
merge-on-write and drift detection, dtypes.

## Phase A3. Cleaning

- **A3.1 Cleaning core:** `src/cleaning/base.py`, `context.py`, `custom_functions.py`,
  `steps/registry.py`, `steps/function_step.py`, `config/cleaning/` (≈1k).
- **A3.2 Cleaning steps and harmonization:** the other `src/cleaning/steps/`,
  `src/harmonization/` (≈1.2k).

Special attention: the methodology against `aa_clean/`; provenance and `compute_hash`
coverage (Q-1, Q-2); the year regimes; the `uncovered_years` policy (Q-3); the dead pandas
layer (Q-4).

## Phase A4. BEA features

- **A4.1 BEA features:** `src/transforms/bea/`, `src/schemas/silver/` (≈0.8k).

Special attention: chain indices and reference year, Tornqvist weights, depreciation and
rental price formulas against `docs/methodology/bea-capital.md`, edge years of the window.

## Phase A5. IO, pipelines, jobs

- **A5.1 Pipelines and jobs:** `src/pipelines/`, `src/jobs/`, `src/input_output/`,
  `src/config/settings.py`, `src/config/sources.py` (≈1.9k).

Special attention: the `Settings`/`CleaningContext` meeting point (D-3), idempotent re-runs,
SQL built from strings, connections without context managers.

## Phase A6. dbt and orchestration

- **A6.1 dbt and Dagster:** `dbt/models/`, `dbt/macros/`, `orchestration/` (≈0.5k).

Special attention: business logic in assets or SQL that belongs in `src/`; source and model
tests in dbt; the DuckDB migration state (D-7).

## Phase A7. Cross-cutting checks and summary

- **A7.1 Tests:** `tests/unit/` as a whole — rules without tests, tests fitted to output,
  duplicated fixtures, slow tests.
- **A7.2 Summary:** cross-module duplicates, the `defer` backlog of all blocks, a short
  report `docs/audit/summary.md`.
