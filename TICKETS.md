# TICKETS.md

Tickets of the open phases of `implementation-plan.md`. A closed phase moves to
`docs/tickets/EP-n.md`. Mark the checkboxes as work lands; the file is committed with the
phase (D-12).

Ticket format:

```markdown
- [ ] **n.M** *(S | M | L)* Title.
      Files: ...
      Rules:
      - ...
      Tests: ...
      Methodology: unchanged | updated: <config/... files, with the D-n that allows it>
```

After the work: **Done (YYYY-MM-DD):** what was done, assumptions, the hand mutations.

---

## Phase EP-68 — DuckDB warehouse over Parquet silver

Commit prefix: `EP-68`. Decisions: D-7. Source: commit 3222d60 and `stash@{0}` (DuckDB files
only).

- [x] **68.1** *(S)* Swap the dbt adapter to DuckDB.
      Files: `dbt/pyproject.toml`, `dbt/uv.lock`, `dbt/profiles.yml`, `.pre-commit-config.yaml`.
      Rules:
      - `profiles.yml` points at `DUCKDB_PATH`, schema `main`;
      - sqlfluff lints with the `duckdb` dialect.
      Tests: `dbt parse`.
      Methodology: unchanged.
      **Done (2026-12-23):** commit 3222d60 of the old branch applied unchanged (no conflicts);
      `dbt/uv.lock` passes `uv lock --check`; `dbt parse` and sqlfluff (duckdb) on all models green.
      No new rule in code, so no hand mutation.
- [x] **68.2** *(M)* Read silver Parquet in place from dbt.
      Files: `dbt/models/sources.yml`, `dbt/models/staging/*`, `dbt/models/marts/*`,
      `dbt/macros/_generate_schema_name.sql`.
      Rules:
      - `silver.bea_nipa` is `read_parquet` on `DATA_ROOT/silver/bea/bea_silver.parquet`;
      - `loaded_at` and its freshness check go; no Postgres-only config (indexes).
      Tests: `dbt parse`; `dbt run` and `dbt test` by the user.
      Methodology: unchanged.
      **Done (2026-12-23):** the six dbt files taken from `stash@{0}` as they were (none changed
      on main since); no `loaded_at` left; gate green incl. `dbt parse`. Left for the user:
      `dbt run` and `dbt test` against real silver Parquet. No hand mutation: config only.
- [x] **68.3** *(M)* Remove the Postgres load path.
      Files: `src/config/settings.py`, `src/input_output/sqldb.py`,
      `src/pipelines/bea_load_to_db.py`, `src/jobs/load_bea_to_db.py`,
      `tests/integration/test_db_connection.py`, `docker-compose.yaml`, `docker/postgres/`,
      `pyproject.toml`, `uv.lock`.
      Rules:
      - `Settings.paths` gains `warehouse` and `duckdb_path`; the `postgres_*` fields go;
      - `psycopg` is replaced by `duckdb`.
      Tests: `tests/unit` green; nothing imports `psycopg` or `sqldb`.
      Methodology: unchanged.
      **Done (2026-12-23):** `settings.py`, `pyproject.toml` and `uv.lock` taken from `stash@{0}`
      (no drift on main); the load path, docker files and the integration test deleted. Gate
      green apart from the protected dependency files. The only remaining Postgres reference,
      `orchestration/assets/bea.py`, goes in 68.4. No hand mutation: removal only.
- [x] **68.4** *(S)* Keep one Dagster lineage graph without the load asset.
      Files: `dbt/dagster_defs.py`, `orchestration/assets/bea.py`, `orchestration/jobs.py`,
      `orchestration/uv.lock`, `workspace.yaml`.
      Rules:
      - the `silver.bea_nipa` source maps onto the `bea_silver` asset key;
      - the BEA job ends at silver Parquet.
      Tests: definitions load (`dagster definitions validate`) by the user.
      Methodology: unchanged.
      **Done (2026-12-23):** files taken from `stash@{0}` (no drift on main); both Dagster code
      locations import, gate green (size 400 counts `orchestration/uv.lock`). Left for the
      user: `dagster definitions validate` and one look at the lineage graph. No hand
      mutation: the translator has no unit test; a test for it is a candidate for review.
- [x] **68.5** *(S)* Bring the documents to DuckDB.
      Files: `DECISIONS.md` (D-7 status), `ARCHITECTURE.md`, `CLAUDE.md`, `README.md`,
      `docs/instructions/postgres_vs_duckdb.md` if needed.
      Tests: none.
      Methodology: unchanged.
      **Done (2026-12-23):** CLAUDE.md (data flow, `DATA_ROOT`/`DUCKDB_PATH` in Setup, one-writer
      note, docker command removed), ARCHITECTURE.md (diagram, warehouse row), README.md,
      D-7 status. `postgres_vs_duckdb.md` kept as the decision's background.
- [x] **68.R** *(S)* Review fixes of phase EP-68 (round 1, `reviews/EP-68-round-1.md`, local).
      Files: `dbt/profiles.yml`, `dbt/dagster_defs.py`, `dbt/models/sources.yml`,
      `orchestration/assets/bea.py`, `.claude/scripts/gate.sh`, `CLAUDE.md`, `ARCHITECTURE.md`,
      `docs/duckdb_migration_commits.md` (deleted), `tests/unit/config/test_settings.py` (new).
      Tests: `test_duckdb_path_matches_dbt_profile`.
      Methodology: unchanged.
      **Done (2026-12-23):** the warehouse path comes from `DATA_ROOT` only (S1; `DUCKDB_PATH`
      gone from profiles.yml); the translator subclass replaced by `meta.dagster.asset_key` on
      the source (S2; the manifest gives `bea_silver`); docs lose DB connection, SQL and
      `tests/integration`; gate.sh runs `dbt parse` on `DATA_ROOT` instead of `POSTGRES_USER`.
      Test written by `test-writer` at the user's request; hand mutation: `econ_ge.duckdb` ->
      `x.duckdb` in settings.py failed it.
      Round 2 (`reviews/EP-68-round-2.md`, cheap-fix only): the test also checks the path
      string in `dbt/profiles.yml` (hand mutation: `econ_ge.duckdb` -> `other.duckdb` in the
      profile failed it); the `bea_silver` docstring names the sources.yml meta; gate.sh says
      why it skips `dbt parse`. The user removed `POSTGRES_*` from `secrets.enc.env`.
