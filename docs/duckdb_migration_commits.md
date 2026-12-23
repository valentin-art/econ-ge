# Commit plan: Postgres to DuckDB migration

> This file is itself an untracked doc. Exclude it from every commit below.

## Scope

Working tree of `EP-53-migrate-postgres-to-duckdb`, which is even with
`origin/main` at `0ec190b` (`git rev-list --left-right --count origin/main...HEAD`
returns `0 0`) and has zero local commits. All work is uncommitted.

Verified totals: 24 unstaged files (+393/-470) plus 3 already-staged deletions
(-163) = 27 files, +393/-633. Matches the brief.

Sync check: `git fetch` confirms local `main`, `origin/main` and the merge-base
are all `0ec190b`. Nothing in this scope has already landed elsewhere.

Base for every block below is `main` at `0ec190b`.

### Corrections to the briefing

Everything in the brief matched the tree except these, which are additions
rather than contradictions:

1. **`orchestration/uv.lock` drift is larger than described.** Besides
   `pandas 3.0.3 -> 2.3.3` and `pyarrow 25.0.0 -> 23.0.1`, it also *adds*
   `ipumspy 0.8.2`, `ruff 0.16.5`, `chardet 7.6.0`, `importlib-metadata`,
   `zipp`. Root `uv.lock` already pins pandas 2.3.3 and pyarrow 23.0.1, so
   orchestration is *converging onto* root, not diverging. The added packages
   are root direct deps (`ipumspy`, `ruff` in `pyproject.toml`) that landed in
   EP-51/EP-52 and were never re-locked downstream. Confirms "pre-existing
   drift", and makes the case for isolating it stronger.
2. **`duckdb>=1.1` in root `pyproject.toml` has zero Python consumers.**
   `grep -rn duckdb --include=*.py src/ tests/ orchestration/` returns only
   `settings.py`'s own path properties and one docstring path string. Nothing
   imports the package. `dbt/.venv` carries its own `duckdb` via `dbt-duckdb`.
   See Dependency notes.
3. **`DataPaths.warehouse` and `DataPaths.duckdb_path` also have zero
   consumers.** dbt reads `env_var('DUCKDB_PATH')` from `.envrc` directly, not
   from Python. The `profiles.yml` comment claiming Python and dbt "cannot
   drift to different warehouses" is aspirational: nothing enforces the match.
4. **`docker/docker-wait.sh` survives the teardown** (a WSL Docker-Desktop
   readiness helper, no Postgres reference). After Block 3 the `docker/`
   directory contains only that one file and nothing in the repo uses Docker.
5. **`bea_capital_services.sql` is `select *` from `stg_bea_nipa`.** So
   dropping `loaded_at` from staging propagates to the mart automatically, and
   the `_marts__models.yml` doc removal is *forced* by the staging change, not
   independent of it. This tightens Block 1's atomicity.
6. **No hunk-level staging is needed anywhere.** Every changed file belongs
   wholly to exactly one commit. Checked file by file, including
   `settings.py` (both the POSTGRES removal and the `warehouse`/`duckdb_path`
   addition land together) and `pyproject.toml` (both the `psycopg` removal and
   the `duckdb` addition land together).

## Excluded / unrelated files

Never `git add -A`. Every commit below uses explicit path-scoped adds.

| Path | Why excluded |
|---|---|
| `docs/ipums_cps_parsing.md` (modified) | Not part of this work. It *reverts* EP-52's parser-package documentation: rewrites `src/parsers/ipums/parser_ipums.py` back to `src/parsers/ipums.py` and deletes the whole "Where the code lives" section. `find src/parsers` confirms the package layout is current and this edit is factually wrong against the tree. Recommend `git checkout -- docs/ipums_cps_parsing.md` before starting, so it cannot be swept in. |
| `docs/instructions/postgres_vs_duckdb.md` (untracked) | The decision doc driving this work. Docs ship separately. |
| `docs/aa_clean_cleaning_procedures.md`, `docs/cleaning_known_issues.md`, `docs/ipums_bronze_cli.md`, `docs/ipums_cps_extraction.md` (untracked) | Unrelated docs, separate block. |
| `.codegraph/` (untracked) | Generated index, and stale: it still lists `bea_nipa_in_duckdb` at `orchestration/assets/bea.py:78`, a function that exists in no revision of this tree. Regenerate with `uv run codegraph index` after Block 2; do not commit. |
| `reviews/` (untracked) | Existing convention is untracked review output. Note `reviews/2026-08-23-input_output.md` documents `sqldb.py` at length and becomes stale after Block 2. |
| `notebooks/core/`, `notebooks/harmonization.md`, `notebooks/pipeline_get_ipums.ipynb` (untracked) | Unrelated. Checked for `duckdb` usage: none, so they do not justify the root `duckdb` dependency. |

### Pending doc edits — separate, user-driven block (Block 4)

Not planned into any code commit, listed so nothing is lost:
`CLAUDE.md` (lines 10, 25, 27, 67-68, 101, 114), `README.md` (lines 30, 41),
`docs/instructions/cleaning_architecture.md` (line 17),
`.github/workflows/claude.yml` (line 82).

`.github/workflows/claude.yml` is a workflow file, not a `docs/*.md`, so it is
a judgment call. Its line 82 is pure descriptive prose inside a review prompt
("Bronze -> Silver -> Postgres"), so it is grouped with the docs by default.
Move it into Block 3 if you would rather keep workflow files out of doc PRs.

### Manual, uncommittable steps

- **`.envrc` (gitignored)** must gain `DATA_ROOT`, `DUCKDB_PATH`, and
  `mkdir -p "$(dirname "$DUCKDB_PATH")"` **before Block 1 is tested or
  merged**. Both are read at dbt parse time via `env_var(...)`, which raises
  hard when unset, and DuckDB will not create its parent directory. Since
  `.envrc` cannot be committed, `CLAUDE.md` (Block 4) is the only durable
  record. This creates a real gap: between Block 1 merging and Block 4
  merging, a fresh clone has no instructions for making dbt run. Consider
  landing the `CLAUDE.md` setup section early, out of order, or accept the gap.
- **`secrets.enc.env`** still holds four `POSTGRES_*` vars and needs the age
  key to edit. Correct ordering: **after Block 3 merges.** The last consumer is
  `docker-compose.yaml`, which interpolates `${POSTGRES_USER}` etc. and is
  deleted in Block 3. dbt stops needing them at Block 1 and Python at Block 2,
  but removing them before Block 3 would leave the compose file interpolating
  empties.
- **Old Postgres data volume (`econ_ge_pgdata`) no longer exists**, so a
  value-level diff of marts output between the two engines is impossible. See
  Caveats.

## Dependency notes

Mapping built by grepping the whole repo, not just the diff.

### Who consumed what (state on `main`)

- `psycopg` imported by: `src/input_output/sqldb.py`,
  `src/jobs/load_bea_to_db.py`, `tests/integration/test_db_connection.py`,
  `orchestration/assets/bea.py`. All four are deleted or edited here.
- `sqldb.load_to_db` -> single caller, `src/pipelines/bea_load_to_db.py`.
- `sqldb.query_db` -> **zero callers anywhere**, already dead on `main`.
- `run_bea_load_to_db_pipeline` -> `src/jobs/load_bea_to_db.py` and
  `orchestration/assets/bea.py`.
- `settings.postgres_connection_params` -> `src/jobs/load_bea_to_db.py` and
  `orchestration/assets/bea.py`. No test references it
  (`grep -rn "POSTGRES_\|postgres_connection_params" src/ tests/ orchestration/`
  is empty after the change).

So the whole Python load layer is a closed subgraph: its only external entry
points are the CLI job and the one Dagster asset. Deleting it is safe the
moment those two are gone. That is why Block 2 orders the Dagster edit
*before* the module deletions rather than the other way round.

### Cross-file string couplings (must be atomic)

1. **`orchestration/jobs.py:5` selects asset groups by bare string.**
   `AssetSelection.groups("external", "bronze_bea", "silver_bea",
   "postgres_load")`. The only asset carrying `group_name="postgres_load"` is
   `bea_nipa_in_postgres` in `orchestration/assets/bea.py`. Both files are
   loaded by `orchestration/definitions.py`. Deleting the asset without
   editing `jobs.py` leaves a selection term that matches nothing; at best the
   job silently under-selects, at worst `Definitions(...)` raises at code
   location load. **Same commit, non-negotiable.**
2. **`dbt/dagster_defs.py` translator heals a lineage break caused by
   `bea.py`.** On `main` the load asset explicitly sets
   `key=["silver", "bea_nipa"]`, which is exactly the key `dagster-dbt` derives
   for the `silver.bea_nipa` source. That coincidence is the only thing joining
   the two code locations. The moment that asset is deleted, the graph splits
   in two unless `EconGeDbtTranslator` remaps the source key to `bea_silver`.
   **Same commit as the asset deletion.**
3. **`sources.yml` `loaded_at` -> `stg_bea_nipa.sql` -> `_marts__models.yml`.**
   `loaded_at` was a Postgres `DEFAULT now()` column
   (`docker/postgres/init/01-init.sql`); the parquet has no such column. Once
   the source is `read_parquet(...)`, any surviving `loaded_at` reference is a
   binder error. And because the mart is `select *`, the mart's column docs
   break too (`+persist_docs: columns: true` will try to `COMMENT ON` a column
   that no longer exists). **All five dbt model files in one commit.**
4. **`profiles.yml` type <-> `dbt/pyproject.toml` adapter.** `type: duckdb`
   without `dbt-duckdb` installed fails at connection-profile load
   ("Could not find adapter type duckdb"); removing `dbt-postgres` while the
   profile still says `postgres` fails the same way. **Same commit.**
5. **`meta.external_location` is dbt-duckdb-specific syntax.** It is inert
   under `dbt-postgres`, so it cannot land before the adapter swap.

### Orphaning risks found

- **`duckdb>=1.1` in root `pyproject.toml`, `DataPaths.warehouse`,
  `DataPaths.duckdb_path`** — these three are one orphan. No Python code
  imports `duckdb` or calls either property. Their only "consumer" is the
  convention that `.envrc` exports a `DUCKDB_PATH` matching what
  `duckdb_path` would compute, which nothing verifies. A reviewer will
  reasonably read all three as dead code.

  There is no first caller anywhere in this diff to pair them with, so pairing
  is not an option. Two honest choices, both handled in commit 2.3:
  - **Recommended:** keep `warehouse`/`duckdb_path` (they sit next to the
    other seven path properties, cost nothing, and single-source the
    convention), and **drop `duckdb>=1.1` from root `pyproject.toml`** since
    `dbt/.venv` already carries its own copy and no root code imports it. Add
    it back with its first real caller.
  - Keep all three, and say in the commit body that they exist so notebook and
    analysis code can open the warehouse without hardcoding the path.

  Either way, state the choice in the commit body. Do not let it land silently.
- Nothing else in the diff is orphaned: every deletion removes a symbol whose
  callers are removed in the same or an earlier commit.

### Why the block boundaries are where they are

The migration is an expand/contract, and the ordering follows from one
observation: **`main` must never be in a state where the marts read a data
source nothing produces.**

- Land the Python side first (delete the writer, keep dbt on Postgres) and
  `main` ships marts built from a frozen `silver.bea_nipa` snapshot that
  nothing can refresh. Every test still passes and `dbt build` is still green,
  so CI would not catch it. That is the dangerous ordering, precisely because
  it is invisible.
- Land the dbt side first (cut the reader over to parquet, keep the writer) and
  the load layer becomes redundant-but-harmless: it writes to a Postgres table
  nothing reads. Everything green, the intermediate state is obviously
  transitional, and lineage stays connected (the load asset's
  `["silver","bea_nipa"]` key still matches the source key, since the
  translator has not landed yet).

Hence: **Block 1 = new read path, Block 2 = remove old write path, Block 3 =
remove the infrastructure.** Block 3 is deliberately last and separate: as long
as `docker-compose.yaml` is on `main`, reverting Blocks 1-2 restores a working
Postgres path. Block 3 is the point of no return and deserves to be visible as
such.

Three venvs, one ordering consequence: the root dependency change
(`pyproject.toml`) is what forces `orchestration/uv.lock` to be regenerated, so
that lock must move in Block 2, not Block 1. `dbt/.venv` is fully independent
(no path dep on root), so Block 1 touches no root lock at all. No intermediate
commit leaves any of the three venvs unresolvable.

---

## Block 1 — `EP-68-dbt-duckdb-external-parquet-source`

**Purpose:** Point dbt at DuckDB and read the silver panel as external parquet
in place, with no load step.

**Depends on:** base branch only.

**Prerequisite (user, before testing):** `.envrc` must export `DATA_ROOT` and
`DUCKDB_PATH` and `mkdir -p` the warehouse directory.

### Commits

**1.1 — `EP-68: Swap dbt adapter and warehouse to DuckDB`**

**DONE**

Files: `dbt/pyproject.toml`, `dbt/uv.lock`, `dbt/profiles.yml`,
`.pre-commit-config.yaml`

Replaces `dbt-postgres` with `dbt-duckdb`, re-points the `dev` target at a
DuckDB file from `env_var('DUCKDB_PATH')` with `schema: main`, and switches
both sqlfluff hooks from the `postgres` dialect to `duckdb`. The four pieces
are one unit: adapter package, profile type, and linter dialect all name the
engine, and any two of them disagreeing breaks dbt or the pre-commit hook.

Size: ~125 lines, ~104 of them `dbt/uv.lock`
(`dbt-postgres`/`psycopg2-binary` out, `dbt-duckdb`/`duckdb` in).

Body should note that the dropped `keepalives_idle`/`connect_timeout` are
Postgres connection settings with no DuckDB equivalent.

**1.2 — `EP-68: Read silver panel as external parquet`**

Files: `dbt/models/sources.yml`, `dbt/models/staging/stg_bea_nipa.sql`,
`dbt/models/staging/_stg__models.yml`, `dbt/models/marts/_marts__models.yml`,
`dbt/models/marts/economy/bea_capital_services.sql`,
`dbt/macros/_generate_schema_name.sql`

Adds `meta.external_location: read_parquet('{{ env_var('DATA_ROOT') }}/...')`
to the `silver.bea_nipa` source, and removes everything that only made sense
when a Postgres table backed it: the `loaded_at_field` + `freshness` block, the
`loaded_at` column and its `not_null` test, the `loaded_at` passthrough in the
staging view, its docs in both staging and marts yml, and the Postgres-only
`indexes=[{'columns': ['year'], 'unique': true}]` mart config. The macro
comment is rewritten because the schema it referenced
(`docker/postgres/init/01-init.sql`) is going away and `silver` is no longer a
schema at all.

This is the commit where `dbt build` becomes green again. It cannot be split
further: the parquet has no `loaded_at` column, so the moment
`external_location` lands, every surviving `loaded_at` reference is a binder
error, and because the mart is `select *` the mart's column docs fail too.

Size: ~41 lines.

**Ordering note within the block:** commit 1.1 alone leaves `dbt build`
failing (a DuckDB file with no `silver.bea_nipa` table). That is intentional
and confined inside the block; the block tip is green. If you would rather have
no red intermediate commit at all, squash 1.1 and 1.2 into one ~166-line
commit — the split is by concern (tooling vs. model semantics), not by
necessity.

### Independently reviewable because

It touches nothing outside `dbt/` and `.pre-commit-config.yaml`. No Python
imports change, no root or orchestration lock moves, no asset definitions
change. A reviewer reads it as "the warehouse engine changed and the silver
source became external" without needing any context about the load layer.

### Self-sufficiency

Root and orchestration venvs untouched, so the root test suite is unaffected by
construction. `dbt/.venv` has no path dependency on the root project, so its
re-lock is self-contained. The load asset and pipeline still exist and still
work; they now write to a table nothing reads, which is harmless. Dagster
lineage stays intact because the source key is still `["silver","bea_nipa"]`
and the load asset still declares that key.

### How a reviewer verifies this block alone

```bash
cd /home/valentin/projects/econ-ge/dbt && uv sync
rm -f "$DUCKDB_PATH"                 # prove nothing depends on prior state
.venv/bin/dbt build                  # expect 60/60 pass, schemas auto-created
cd /home/valentin/projects/econ-ge
uv run pre-commit run sqlfluff-lint --all-files
uv run pytest                        # unchanged; see Caveats for the 1 known failure
```

`dbt build` creating `staging` and `marts` itself from a deleted warehouse file
is the load-bearing check: it proves the removed `01-init.sql` schema
pre-creation is genuinely unnecessary.

---

## Block 2 — `EP-69-remove-postgres-load-layer`

**Purpose:** Delete the now-unused Python load path into Postgres and the
settings and dependencies that only existed to serve it.

**Depends on:** Block 1 merged. Landing this first would leave the marts
reading a Postgres table with no producer — green in CI, silently broken in
substance.

### Commits

**2.1 — `EP-69: Drop the Postgres load asset from Dagster`**

Files: `orchestration/assets/bea.py`, `orchestration/jobs.py`,
`dbt/dagster_defs.py`, `workspace.yaml`

Removes the `bea_nipa_in_postgres` asset and its `psycopg` import, drops
`"postgres_load"` from the `bea_full_refresh` group selection, and adds
`EconGeDbtTranslator` so the `silver.bea_nipa` dbt source maps onto the
`bea_silver` asset key.

**Atomic for three separate reasons**, all verified in the tree:
- `jobs.py:5` names the group by bare string; deleting the asset without it
  leaves a selection term matching nothing.
- Deleting the asset removes the `["silver","bea_nipa"]` key that was the only
  join between the two code locations; without the translator in the same
  commit the lineage graph splits in two.
- `bea.py` drops `import psycopg`, which must precede the dependency removal in
  2.3.

`src/pipelines/bea_load_to_db.py` still exists at this commit (deleted in 2.2),
now unimported. That is fine — unused, still importable.

Size: ~78 lines.

**Flag:** the expanded `bea_silver` docstring references
`docs/instructions/postgres_vs_duckdb.md`, which is untracked and ships in
Block 4. Same for the comment added to `sources.yml` in commit 1.2. Two
dangling doc paths. Either land that one doc first, or trim both references to
prose. Do not leave the repo pointing at a file that is not in it.

**2.2 — `EP-69: Delete the BEA Postgres load layer`**

Files (all deletions): `src/input_output/sqldb.py`,
`src/pipelines/bea_load_to_db.py`, `src/jobs/load_bea_to_db.py`,
`tests/integration/test_db_connection.py`

Safe only after 2.1: repo-wide grep confirms no remaining importer outside
`reviews/`. Worth noting in the body that `sqldb.query_db` had zero callers
before this change too — it was already dead on `main`.

`tests/integration/` becomes empty (only `__pycache__`) and disappears from
git, since git does not track empty directories.

Size: ~220 lines deleted.

**2.3 — `EP-69: Drop psycopg and POSTGRES_* settings`**

Files: `pyproject.toml`, `uv.lock`, `src/config/settings.py`

Removes `psycopg` from root dependencies, and the four `POSTGRES_*` fields plus
`postgres_connection_params` from `Settings`. Adds `DataPaths.warehouse` and
`DataPaths.duckdb_path`.

Both `settings.py` hunks belong here — the removal is only safe after 2.2, and
the addition is the same conceptual change ("where the warehouse lives now"),
so no interactive staging is needed.

**Decide before committing** (see Orphaning risks): the added `duckdb>=1.1`
root dependency has no Python importer anywhere, and `warehouse`/`duckdb_path`
have no callers. Recommended: drop `duckdb>=1.1` from root `pyproject.toml`
(and re-run `uv lock`), keep the two path properties, and say in the body that
they single-source the path that `.envrc` exports as `DUCKDB_PATH`. If you keep
the dependency, justify it in the body.

Size: ~95 lines as-is (~46 of them `uv.lock`); smaller if `duckdb` is dropped.

**2.4 — `EP-69: Re-lock orchestration against root project`**

Files: `orchestration/uv.lock`

Isolated deliberately, because most of this diff is not this migration. The
migration part is `psycopg` out / `duckdb` in, following the root
`pyproject.toml` change through the editable path dep. The rest is a stale lock
catching up: `pandas 3.0.3 -> 2.3.3`, `pyarrow 25.0.0 -> 23.0.1`, plus
`ipumspy`, `ruff`, `chardet`, `importlib-metadata`, `zipp` appearing — all of
which move orchestration *onto* the versions root `uv.lock` already pins, from
root deps that landed in EP-51/EP-52 and were never re-locked here.

Say that in the commit body so the pandas major-version move is not read as a
migration side effect.

Size: ~322 lines, near-entirely mechanical.

**Optional Block 0:** if you want the drift fully isolated from this branch,
open a one-commit PR *before* Block 1 that runs `uv lock` in `orchestration/`
on top of unmodified `main`. Block 2.4's diff then shrinks to just
psycopg/duckdb. This cannot be done by staging alone — the tree's lock already
contains both changes mixed, so it needs two separate `uv lock` runs. Probably
not worth it for a solo project, but the option is real.

### Independently reviewable because

It is a pure deletion PR with one addition (the Dagster translator). Every
removed symbol's callers are removed in the same PR, and Block 1 already
established why the load path is unnecessary. A reviewer checks one thing: does
anything still reference what was deleted.

### Self-sufficiency

After 2.1 nothing imports the load modules; after 2.2 nothing imports
`psycopg`; only then does 2.3 remove it from the dependency set. Each step's
consumers are gone before the thing they consume is. `uv sync` resolves at
every commit in both root and orchestration — 2.4 lags 2.3 by one commit, so
`orchestration/.venv` still has a stale-but-valid lock in between, never an
unresolvable one.

### How a reviewer verifies this block alone

```bash
cd /home/valentin/projects/econ-ge
grep -rn "psycopg\|sqldb\|bea_load_to_db\|POSTGRES_" src/ tests/ orchestration/ dbt/*.py
# expect: no hits (docs/ and reviews/ hits are fine)
uv sync && uv run pytest
cd orchestration && uv sync && .venv/bin/dagster dev
```

In the Dagster UI, confirm both code locations load and the lineage is one
graph: `bea_silver` -> `staging/stg_bea_nipa` -> `marts/bea_capital_services`.
That single check is what proves the translator in 2.1 did its job; without it
the two halves render as disconnected subgraphs and it is easy to miss.

Also confirm `bea_full_refresh` still resolves to the three remaining groups.

---

## Block 3 — `EP-70-remove-postgres-infrastructure`

**Purpose:** Remove the Docker Postgres stack and the editor connections that
nothing needs any more.

**Depends on:** Blocks 1 and 2 merged. Deleting `docker-compose.yaml` while dbt
still connects to Postgres would break `dbt build` outright.

### Commits

**3.1 — `EP-70: Remove the Postgres docker stack`**

Files (all deletions): `docker-compose.yaml`,
`docker/postgres/init/01-init.sql`,
`docker/postgres/init/docker-compose-wrapped.sh`

This is the point of no return: it takes with it the sops-wrapped compose shim
and the fixed-schema DDL. Body should note that Block 1 proved dbt creates
`staging` and `marts` on demand, which is what makes the DDL removable.

Size: ~98 lines deleted.

**3.2 — `EP-70: Drop sqltools Postgres connections`**

Files: `econ-ge.code-workspace`

Editor config only, zero runtime coupling. Separate purely so 3.1 reads as a
clean infra deletion. Folding it into 3.1 is fine.

Size: 22 lines deleted.

### Independently reviewable because

Deletions only, no code. The reviewer's question is just "is anything still
starting this container", and Blocks 1 and 2 already answered it.

### Self-sufficiency

Nothing in the repo references `docker-compose.yaml` after Block 2 — dbt
connects to a file, and no Python opens a socket. `docker/docker-wait.sh`
survives and is unrelated to Postgres, though after this block the `docker/`
directory holds only that one file and nothing in the repo uses Docker; worth
deciding whether it stays.

### How a reviewer verifies this block alone

```bash
docker compose down -v            # BEFORE merging: tear the container down
cd /home/valentin/projects/econ-ge/dbt && .venv/bin/dbt build   # still 60/60
cd /home/valentin/projects/econ-ge && uv run pytest
grep -rn "docker compose\|docker-compose" . --include=*.py --include=*.yml \
  --include=*.yaml --include=*.sh | grep -v .venv
```

Remaining hits should be in `README.md`/`CLAUDE.md` only, which Block 4 fixes.

**After this block merges**, do the manual `secrets.enc.env` edit removing the
four `POSTGRES_*` vars. Not before: `docker-compose.yaml` interpolates them
until this block lands.

---

## Block 4 — Docs (user-driven, not planned here)

Listed for completeness, deliberately not broken into commits.

`CLAUDE.md`, `README.md`, `docs/instructions/cleaning_architecture.md`,
`.github/workflows/claude.yml`, plus the untracked
`docs/instructions/postgres_vs_duckdb.md` and the four unrelated untracked
docs.

Two items here are load-bearing rather than cosmetic:
- `CLAUDE.md` is the only durable record of the `.envrc` requirements
  (`DATA_ROOT`, `DUCKDB_PATH`, `mkdir -p`). Without it a fresh clone cannot run
  dbt at all after Block 1.
- `README.md:41` already claims `docker compose up -d` runs "postgres, dbt,
  dagster and R server", which was wrong before this work started (`CLAUDE.md`
  line 67 says so explicitly) and becomes doubly wrong after Block 3.

Consider landing the `CLAUDE.md` setup section out of order, before or
alongside Block 1, to close the setup gap.

---

## Caveats

### Pre-existing issues — do not attribute to any block

- `tests/unit/cleaning/test_context.py::test_wage_topcode_has_no_unexplained_threshold_collapse`
  fails on `main` and continues to fail. Unrelated.
- ruff `C901` (too complex) at `src/cleaning/context.py:293` and
  `src/pipelines/ipums_parse_pipeline.py:219`, surfaced by EP-52 enabling
  mccabe. Unrelated.
- `orchestration/uv.lock` drift, corrected in commit 2.4 — pre-existing, called
  out there.
- `docs/ipums_cps_parsing.md` reverts EP-52 documentation and matches no
  commit. Exclude and revert.
- `pyproject.toml` has `[tool.uv.workspace] members = ["econ-ge"]` pointing at a
  directory that does not exist at the repo root. Noticed in passing, untouched
  by this work.
- `reviews/2026-08-23-input_output.md` reviews `sqldb.py` in detail and becomes
  stale after commit 2.2. Untracked, so no action needed.
- `.codegraph/` is stale (lists a `bea_nipa_in_duckdb` symbol that exists in no
  revision). Re-index after Block 2.

### Verification gaps

- **No old-vs-new value diff of the marts is possible.** The `econ_ge_pgdata`
  volume is gone, so there is no way to compare `marts.bea_capital_services`
  before and after. Accepted and unrecoverable.
- **The migration silently changes numeric precision.**
  `docker/postgres/init/01-init.sql` declared every numeric column `REAL`
  (float4), while `BeaSilverRow` types them as Python `float` (float64 in the
  parquet) and DuckDB reads them at full width. Every derived value in staging
  and marts will differ from the old engine in the low-order digits even for
  identical inputs. This is an improvement, but it means no downstream saved
  output will byte-match, and combined with the missing volume it cannot be
  measured. State it in Block 1's PR description.
- **Nothing enforces that `DUCKDB_PATH` matches `settings.paths.duckdb_path`.**
  The `profiles.yml` comment asserts Python and dbt "cannot drift to different
  warehouses"; in reality they read the same variable only by convention, and
  `DataPaths.root` has a hardcoded default (`~/projects/econ-ge/data`) that
  applies when `DATA_ROOT` is unset — whereas dbt's `env_var('DATA_ROOT')`
  raises. So Python silently falls back and dbt hard-fails on the same missing
  variable. Consider softening the comment, or add an assertion once something
  in Python actually opens the warehouse.
- Every self-sufficiency claim here is static analysis from the dependency map,
  not execution. Apply each block in sequence on a scratch branch and run the
  listed checks before pushing it.

### Staging notes

- **No hunk-level / `git add -p` staging is required.** Checked file by file:
  every changed file belongs wholly to exactly one commit.
- **Reset the index first.** Three deletions (`src/input_output/sqldb.py`,
  `src/jobs/load_bea_to_db.py`, `src/pipelines/bea_load_to_db.py`) are already
  staged. Run `git reset` to clear the index, then build each commit with
  explicit path-scoped `git add`.
- **Never `git add -A` or `git add .`** — it would sweep in
  `docs/ipums_cps_parsing.md`, `.codegraph/`, `reviews/`, `notebooks/`, and the
  untracked docs.
- Deletions need `git rm` or `git add -A <specific-path>`; plain
  `git add <path>` does not stage a deletion.

### Branch numbering

This plan assumes the current branch number `EP-53` is the starting point, so
blocks run `EP-53`, `EP-54`, `EP-55`, and Block 4 would be `EP-56`. Confirm
that start number before creating branches; if the tracker has already
allocated 54 and 55, shift all three.

Work each block on its own branch off `main`, merging in order. PR titles match
the branch names.
