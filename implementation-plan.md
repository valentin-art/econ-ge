# Implementation plan

The order of work. The model is in `ARCHITECTURE.md`, decisions in `DECISIONS.md`, open
questions in `QUESTIONS.md`, ideas outside phases in `BACKLOG.md`. Tickets of open phases
are in `TICKETS.md`; a closed phase's tickets move to `docs/tickets/EP-n.md` and its report
is `docs/reports/EP-n.md`.

Each phase has a goal, scope, the decisions it rests on and a "Done when". A phase is one
branch `EP-n-<slug>` and one PR (D-10). A draft gets its EP number when it starts: the next
number after the highest `EP-` in `git log --all`.

Rules for every phase:
- one phase at a time; the next starts only when the previous one's tests are green;
- a rule goes into `src/cleaning/` (or `features/`) with its tests first, then the
  pipeline/job, then dbt;
- a methodology change (`config/cleaning/**`, `config/parsing/**`, `src/config/sources.py`)
  is named in its ticket and backed by a `DECISIONS.md` entry.

Phases before EP-73 ran without this plan; their history is in `git log` and the PRs.

---

## Phase EP-73. Agent workflow and project documents (closed, PR #20)

- **Goal:** the document structure and agent workflow of meal-planner/ha-wallet, adapted to econ-ge.
- **Scope:** `ARCHITECTURE.md`, `DECISIONS.md`, `QUESTIONS.md`, `TICKETS.md`,
  `BACKLOG.md`, `audit-plan.md`, this file; `CLAUDE.md`; `.claude/agents`, `.claude/skills`
  (`run-phase`, `run-audit`), `.claude/scripts` with tests; settings; the GitHub review prompt.
- **Decisions:** D-10 … D-13.
- **Done when:** `tests/unit/agent_tools` is green, `gate.sh` gives a correct verdict on a
  scratch change, and the user approves the setup.

## Phase EP-74. One import root after the EP-72 move (closed, PR #21)

- **Goal:** EP-72 (extractors moved to `src/extractors/{bea,cps,ipums}/`, merged with PR #20)
  imports them as `extractors.*`, which works only with `src/` on `PYTHONPATH`; make every
  import start with `src.` and tidy the leftovers.
- **Scope:** imports, monkeypatch targets, docstrings and `__init__.py` of the moved
  extractors; untrack `*.code-workspace` and `notebooks/`; close EP-73 in the documents.
- **Decisions:** D-14, D-15.
- **Done when:** `tests/unit` is green without `src/` on `PYTHONPATH` and no import of project
  code lacks the `src.` prefix.

## Phase draft: CPS cleaning, remaining steps

- **Goal:** the CPS silver pipeline covers the AKK wage sample end to end
  (`docs/instructions/cleaning_architecture.md` §8, stages C–E).
- **Scope:** allocation filter (`QINCWAGE` and friends, extract-dependent availability),
  education bridge (pre/post-1992, 4 levels), full-time full-year normalisation,
  experience, the wage-sample filter; each step with its YAML config and `_prov_` columns.
  Porting source: `aa_clean/` (`docs/aa_clean_cleaning_procedures.md`) and the methodological
  requirements in `docs/harmonization_cleaning_plan.md`.
- **Decisions:** D-2, D-5, D-6; needs Q-3, Q-6.
- **Done when:** `config/cleaning/cps/pipeline.yaml` runs every listed step on synthetic data
  in tests, and each step's rule is pinned by a test with hand-worked expected values.

## Phase draft: Occupation mapping

- **Goal:** OCC → task-quadrant mapping as a cleaning step with a crosswalk in `config/`.
- **Scope:** crosswalk loading in `CleaningContext`, an `OccMapping` step, tests.
- **Decisions:** blocked on Q-5.
- **Done when:** every sample year maps to a quadrant with documented coverage gaps.

## Phase EP-68. DuckDB warehouse over Parquet silver (closed)

- **Goal:** finish D-7: dbt builds the marts in DuckDB, reading silver Parquet in place;
  Postgres leaves the project.
- **Scope:** redone on a fresh branch from main: the adapter swap of the old
  `EP-68-dbt-duckdb-external-parquet-source` commit and the DuckDB part of its stash (dbt
  sources and models, `Settings`, the Postgres load path, docker, the Dagster translator), then
  the documents. The IPUMS edits in that stash are out of scope.
- **Decisions:** D-7.
- **Done when:** `dbt parse` and `dbt run` build the marts from Parquet with no Postgres,
  `tests/unit` is green, and no code, config or document still needs Postgres.
