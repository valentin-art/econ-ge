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

## Phase EP-74 — One import root after the EP-72 move

Commit prefix: `EP-74`. Decisions: D-14, D-15.

- [x] **74.1** *(S)* Import the extractors from `src.`.
      Files: `src/extractors/{bea,cps,ipums}/__init__.py`, the modules, pipelines, parsers,
      `src/schemas/bronze/bea_long.py` (docstring only) and
      tests that import or name the moved extractors.
      Rules:
      - imports and monkeypatch targets use `src.extractors.<bea|cps|ipums>.<module>`;
      - docstrings and comments name the new module paths.
      Tests: `tests/unit` green with `src/` removed from `PYTHONPATH`.
      Methodology: unchanged.
      **Done (2026-12-23):** fixed the stale monkeypatch targets in
      `tests/unit/pipelines/test_cps_pipeline.py` (they still named `src.extractors.cps`).
      Hand check: with the `src.`-less imports the suite failed outside direnv
      (`ModuleNotFoundError: extractors`).
- [x] **74.2** *(S)* Untrack the workspace file and the notebooks.
      Files: `.gitignore`, `econ-ge.code-workspace`, `notebooks/`.
      Tests: none.
      Methodology: unchanged.
- [x] **74.3** *(S)* Close EP-73 in the documents.
      Files: `TICKETS.md`, `docs/tickets/EP-73.md`, `CLAUDE.md`, `implementation-plan.md`.
      Tests: none.
      Methodology: unchanged.
