# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

A macroeconomic general-equilibrium model of occupational choice under technological
progress, calibrated from microdata (CPS ASEC, IPUMS, US Census) and macro series (BEA,
CPI). Data flows one direction: raw -> bronze (parsed, schema-validated) -> silver
(cleaned/harmonized) -> gold (DuckDB, dbt reads silver Parquet in place; staging -> intermediate -> marts) ->
model input (`data/model_input/`), with model outputs stored back for analysis. `src/` subpackages map onto those stages.
Each research has its own folder `config/cleaning/<name>/` and builds `silver/<name>/` (D-92); `cps` is Katz-Murphy,
`inequality` is `cps` with other top values (D-107). `crosswalks/` (shared tables) and `occupations/`
(settings of the code-table and task-table jobs) there are not researches. A folder `psid*/`
is a PSID research (D-163); its silver is under `PSID_ROOT`, not `DATA_ROOT`.

## Setup

**IMPORTANT: set the environment first.** No credentials are in git (D-111). `.env.example`
names the variables: `BEA_API_KEY` and `IPUMS_API_KEY` (only the downloads need them),
`DATA_ROOT` and `PSID_ROOT` (only the PSID jobs, run by the user). Copy it to `.env`, which is gitignored; `load_dotenv()` in `src/config/settings.py`
reads it and never overrides a variable that is already set.

The author's machine keeps `.env` empty and the keys in a local, gitignored `secrets.enc.env`,
which the root `.envrc` decrypts with `sops` and an age key:

```bash
export SOPS_AGE_KEY_FILE="$HOME/.config/sops/age/keys.txt"
eval "$(sops -d --output-type dotenv secrets.enc.env | sed 's/^/export /')"
```

`.envrc` also exports `DATA_ROOT="${PWD}/data"`, read by `Settings.paths` and by dbt (the
`read_parquet` source and the warehouse file `$DATA_ROOT/warehouse/econ_ge.duckdb` in
`profiles.yml`, the same path as `Settings.paths.duckdb_path`), and creates
`$DATA_ROOT/warehouse`, since DuckDB will not.

Skip this and the failures are indirect, not obvious: dbt fails on `env_var(...)`, and the
BEA/IPUMS extractors get empty-string API keys because `Settings` defaults them to `""` rather
than raising.
DuckDB takes one writer at a time: do not run `dbt run` while another process holds the
warehouse file open.

The `.envrc` files (root, `dbt/`, `orchestration/` — the latter two use `source_up`)
are all gitignored, so this is the only durable record of the setup.

## Environments

Three independent Python environments — not interchangeable:

| | Python | Purpose |
|---|---|---|
| root `.venv` | 3.14 | all `src/` code and tests; package name is `econ-model`, import root is `src` |
| `orchestration/` | 3.14 | Dagster; imports root code via an editable path dep on `..` |
| `dbt/` | 3.10 | dbt only — pinned back because dbt-core's mashumaro pin won't import on 3.14 |

Root `pyproject.toml` says `requires-python = ">=3.12"` but the venv is actually 3.14;
don't assume 3.12 semantics. Run root commands with `uv run ...` from the repo root;
run the other two from their own directories via their `.venv/bin/`.

## Commands

```bash
# Tests (root env)
uv run pytest                                   # full suite
POLARS_MAX_THREADS=2 uv run pytest tests/unit -q -n 4 --dist worksteal   # unit tests in 4 processes, as in gate.sh
uv run pytest tests/unit/<module> -q            # one module
uv run pytest path/to/test.py::test_name        # single test

# Lint / format / type-check — via pre-commit, which supplies its own isolated
# ruff/mypy/sqlfluff. `uv run ruff` works (ruff is a main dependency); `uv run mypy`
# FAILS: the `dev` extra that declares mypy is not installed in .venv.
uv run pre-commit run --all-files
uv run pre-commit run --files <paths>       # only the changed files
uv run pre-commit run ruff --all-files      # a single hook

# Objective checks of the uncommitted change (pre-commit and Pyright on changed files + pytest + size)
.claude/scripts/gate.sh

# CPS for one research: config/cleaning/<name>/
uv run python -m src.jobs.extract_ipums --config <name>   # what is missing; --submit downloads (spends IPUMS quota)
uv run python -m src.jobs.ipums_bronze parse              # raw -> bronze
uv run python -m src.jobs.parse_cps_swap                 # Census swap zip -> bronze; `inequality` needs it
# Occupation tables: gitignored, silver of `cps` and `inequality` needs them; config/cleaning/crosswalks/README.md
uv run python -m src.jobs.extract_tp59                  # needs the `pdftotext -bbox` output of tp59.pdf
uv run python -m src.jobs.build_occupation_crosswalk
uv run python -m src.jobs.clean_cps_silver --config <name>   # silver/<name>/; default cps
uv run python -m src.jobs.report_occupations --config <name>  # after silver; default cps
# Occupation task tables -> silver/occupations/; inputs: config/cleaning/occupations/README.md
uv run python -m src.jobs.build_occupation_tasks           # after the silver of `cps`, 1968-2025
uv run python -m src.jobs.report_occupation_tasks          # after it; outputs/occupations/tasks/

# PSID bronze and silver: only the user runs them (D-134), with the container open and no agent session
uv run python -m src.jobs.parse_psid_bronze              # PSID_ROOT/raw -> PSID_ROOT/bronze; --file, --force
uv run python -m src.jobs.build_psid_panel --config <name>  # PSID_ROOT/bronze -> silver/<name>, reports/<name>; default psid

# Gold tables: config/gold/<name>.yaml -> committed dbt models and tests in generated/ (D-103)
uv run python -m src.jobs.build_gold_models

# Model: export its marts, run config/models/<run>.yaml
uv run python -m src.jobs.run_model <run>   # --no-export reuses the snapshot

# dbt / Dagster (their own venvs)
cd dbt && .venv/bin/dbt build               # run + tests; leaves out the model output views and `inequality`
cd dbt && .venv/bin/dbt build --select +inequality_wage_cells +inequality_labor_supply
cd dbt && .venv/bin/dbt build --select tag:model_outputs   # those views, after a model run
# from the repo root: workspace.yaml joins the orchestration/ and dbt/ code locations
DAGSTER_HOME="$PWD/.dagster_home" orchestration/.venv/bin/dagster dev

# Dependency graph update
uv run codegraph index
```

The only tool configuration in `pyproject.toml` is `[tool.ruff.lint]` (adds the mccabe
rule `C901`, max complexity 10). pytest and mypy run on defaults: there is no
`[tool.pytest.ini_options]`, `[tool.mypy]`, `pytest.ini` or `mypy.ini`.
`.pre-commit-config.yaml` narrows scope (mypy to `^src/`, sqlfluff to `^dbt/models/`,
nbstripout to `^notebooks/`), so it is effectively the lint configuration. No pytest
markers are registered or used, so `-m <marker>` selects nothing.

No need to run full suite of tests and restrict to tests which are **necessary** to test
code changes.

Dependency graph is consumed by `mcp__codegraph__codegraph_explore`. Use codegraph_explore
whenever it is necessary to explore or find relationships between different code chunks,
or to find regression side effects of code changes.

## Configuration — keep these separate

- **`Settings`** (`src/config/settings.py`, pydantic-settings, env-driven): infrastructure
  — paths, API keys. Changes freely, never affects scientific results.
- **`CleaningContext`** (`src/cleaning/context.py`, immutable by convention, D-16): methodology —
  per-year tables, crosswalks, source profile, from versioned YAML under
  `config/cleaning/<name>/`, one folder per research (D-92). Every change is a methodological decision.
- **`src/config/sources.py`**: plain constants (table names, sample window, reference
  year) — fixed source parameters, neither env-driven nor per-run methodology.

`Settings` and `CleaningContext` must never import or reference each other. They meet
only in a `pipelines/`/`jobs/` caller or a Dagster asset, which reads paths from
`Settings` and passes them explicitly into `CleaningContext.from_config(...)`. Keep
`cleaning/` and `harmonization/` free of paths, the warehouse, Dagster, and `Settings`
entirely, so the same code runs unchanged in notebooks, tests, CLI jobs, and assets.

## Conventions

- **Polars for new cleaning-layer code; the existing BEA/parser/schema code is pandas**
  and stays that way. Do not rewrite working pandas to Polars as a drive-by — it's the
  larger half of the codebase.
- `structlog` for logging (`structlog.get_logger(__name__)`), not stdlib `logging`
  (which appears only in `src/utils/logging.py`, the configuration entry point).
- Resolve all filesystem paths via `Settings.paths` (PSID paths via `Settings.psid`), never hardcoded. `data/` is
  gitignored at every depth — never commit anything under it, and note that a doc placed
  under a nested `data/` directory would be silently ignored too.
- `src/input_output/` is the IO boundary (csv/parquet); `src/jobs/` are thin
  `click` CLI wrappers (`uv run python -m src.jobs.<name>`) over `src/pipelines/`.
- Solutions/suggestions should be reasonably simple, try to not over-engineer when possible.

## Naming — deliberately inconsistent, do not "fix"

The installed distribution is **`econ-model`** (`pyproject.toml`), the import root is
**`src`**, the directory is **`econ-ge`**, and the dbt project *and* profile are both
**`econ_ge`**. These are load-bearing: `dbt_project.yml`'s `profile:` key must keep
matching `profiles.yml`, so renaming toward consistency breaks dbt silently. Use
`econ-model` for any `uv`/packaging operation.

## Workflow

Documents, each with one job:

| File | Holds |
|---|---|
| `ARCHITECTURE.md` | how the system is built, and its engineering rules |
| `docs/methodology/` | how the data are cleaned: every methodological rule, once, with an index (`rule-index.md`) (D-130) |
| `DECISIONS.md` | why (`D-n`, append-only) |
| `QUESTIONS.md` | open questions for the user (`Q-n`) |
| `implementation-plan.md` | phases: goal, scope, "Done when" |
| `TICKETS.md` | tickets of open phases; closed ones in `docs/tickets/EP-n.md` |
| `BACKLOG.md` | ideas outside phases |
| `audit-plan.md` | audit blocks; reports in `docs/audit/` |
| `docs/reports/EP-n.md` | phase reports |
| `docs/*.md` | topic docs (extraction, parsing, `aa_clean/`, models), linked from `ARCHITECTURE.md` |

- **Decisions belong to the user.** Do not pick an option silently: ask, with a
  recommendation. An answer becomes a `D-n` entry, its rule goes into `docs/methodology/`
  with a row in `rule-index.md` if it is methodological, else into `ARCHITECTURE.md`, and the `Q-n`
  is removed.
- **A phase is one EP branch** (D-10): `## Phase EP-n` in `implementation-plan.md`, branch
  `EP-n-<slug>`, tickets `n.M`, one PR. The next EP number follows the highest `EP-` in
  `git log --all`.
- **Commits:** subject `EP-n: <Past-tense summary>`, up to about 60 characters, no full stop;
  body one unwrapped paragraph that starts with `Ticket n.M.` (outside phases, a short
  description). Docs are committed with the work they describe (D-12).
- Outside the autonomous mode the user commits: at the end of a task, suggest the message
  and the files to `git add`.
- Review reports go to `reviews/` (gitignored), in Russian; they are not committed.

Closed phases with this workflow: EP-68, EP-73, EP-74, EP-75, EP-76, EP-77, EP-78, EP-79, EP-80, EP-81, EP-82, EP-83, EP-84, EP-85, EP-86, EP-87, EP-88, EP-89, EP-90, EP-91, EP-92, EP-93, EP-94, EP-95, EP-96, EP-97, EP-98, EP-99, EP-100 (`docs/tickets/EP-n.md`).

## PSID data: no access for agents (D-134, D-135)

Applies to the main session and every subagent. Never open, list, query or run a job on PSID data or
anything derived from them (bronze, silver, gold, warehouse, reports, logs), raw or aggregated, wherever
they are kept. Do not ask the user for values, counts or shares. Work from variable names, layouts, code
labels, published papers and synthetic data; from the user's runs, take only the check name, wave,
variable, pass or fail, and the class and code line of an unexpected error (D-138). Official PSID documentation that opens without a login may be read whole, but
its frequencies are never copied into code, tests or documents. Setup files are in `docs/psid/setup/`,
codebooks in `docs/psid/codebooks/`, both gitignored. PSID checks and errors in the code must print no values. The user runs
the jobs and reviews all PSID code before merge.

## Autonomous mode

- `/run-phase <EP-n> [ticket=n.M] [review=n.M]` (`.claude/skills/run-phase/SKILL.md`) runs
  a phase with agents. The orchestrator is the main session; it talks to the user in
  Russian, commits to the phase branch with the `Co-Authored-By` line, and never merges.
  It pushes and opens the PR only after the user's explicit yes.
- Roles (`.claude/agents/`): `architect` (checks the spec, slices tickets, read-only),
  `developer` (the only one writing application code), `test-writer` (only `tests/`),
  `code-reviewer`, `docs-keeper` (keeps `CLAUDE.md`/`ARCHITECTURE.md` true at phase close),
  `commit-block-planner` (splits a large diff into PR-sized blocks). Agents get no `Agent`
  tool; they search with `codegraph_explore` themselves.
- `TESTS=user|agent` in `.claude/run-phase.env` (D-11). With `user`, `developer` returns a
  test brief and the orchestrator waits for the user's tests.
- `.claude/scripts/gate.sh` — checks without an LLM: pre-commit on the changed files (its
  fixers run first, then a checking run), Pyright on the changed files in `src/` and `tests/`
  (`type_check.py`; only errors that `HEAD` lacks fail), `pytest tests/unit` without the deliberate
  failures in `KNOWN_FAILING`, `dbt parse` when `dbt/` changed, and `diff_check.py`. Protected files (docs,
  `.claude/`, dependencies, secrets, dbt project config, `aa_clean/`) make it red for an agent
  change; methodology and schema files (`config/**`, `src/config/sources.py`,
  `src/schemas/**`) are listed as `watched`: their diff is read and must be named by the ticket.
- `.claude/scripts/guard.py` — a PreToolUse hook per role: `developer` cannot touch git state,
  dependencies, secrets (`sops`), `docker`, `dbt run|build|seed`, `dagster` or the network
  jobs (`src.jobs.*`); neither it nor `test-writer` may name `/mnt/p` (the PSID container) in a command. A broken guard blocks the call.
- Scripts in `.claude/scripts/` run on the system `python3`, not the project venv; their
  tests are `tests/unit/agent_tools/`.
- No mutation testing yet (D-13): `developer` breaks each new rule by hand and reports it.
- A change to `.claude/agents/` or `.claude/skills/` is checked with
  `anthropic-skills:skill-creator`: one task before and after, comparing tokens, time and result.

## Audit

- `/run-audit [<block>] [review|fix|pr|close]` (`.claude/skills/run-audit/SKILL.md`) runs one
  block of `audit-plan.md`: branch `audit/<block>`, one PR, one report in `docs/audit/`
  (English, committed). The user decides what to fix and approves push and PR; the
  orchestrator never merges.

## Further reading

- `.claude/review_code.prompt.md` — the single review rubric, used by
  `.claude/agents/code-reviewer.md` and by the (inactive) `claude-pr-review` job in
  `.github/workflows/claude.yml`.
- `docs/instructions/cleaning_architecture.md` — the full cleaning-layer spec.
