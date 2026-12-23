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

## Phase EP-73 — Agent workflow and project documents

Commit prefix: `EP-73`. Decisions: D-10 … D-13.

- [x] **73.1** *(M)* Project documents.
      Files: `ARCHITECTURE.md`, `DECISIONS.md`, `QUESTIONS.md`, `implementation-plan.md`,
      `TICKETS.md`, `BACKLOG.md`, `CLAUDE.md`, `README.md`, `docs/{reports,tickets,audit}/`.
      Rules:
      - seeded from the existing topic docs; topic docs stay in place as references;
      - `CLAUDE.md` gains Workflow, Autonomous mode and Audit sections, stale claims fixed.
      Tests: none (docs).
      Methodology: unchanged.
      **Done (2026-12-23):** seeded D-1…D-13 and Q-1…Q-6; fixed the stale ruff/README claims;
      fixed the extractor paths in `docs/ipums_cps_extraction.md` after EP-72; tracked the
      seven topic docs the new documents link to.
- [x] **73.2** *(M)* Agent scripts and settings.
      Files: `.claude/scripts/{gate.sh,diff_check.py,guard.py,dup_check.sh}`,
      `.claude/run-phase.env`, `.claude/settings.json`, `.gitignore`,
      `tests/unit/agent_tools/`.
      Rules:
      - `diff_check.py` classifies protected / watched / counted files and reports size;
      - `guard.py` denies git state, dependencies, secrets, the network jobs and the
        warehouse to `developer`; only `tests/` to `test-writer`; only read-only git to the
        reviewer; a broken guard blocks.
      Tests: `tests/unit/agent_tools/test_agent_tools.py`.
      Methodology: unchanged.
      **Done (2026-12-23):** gate runs `tests/unit` without `KNOWN_FAILING` (integration
      tests need the warehouse); `.codegraph/`, `reviews/`, `plans/` gitignored and the
      shared `.claude/` setup tracked. Hand mutations: dropping the secrets rule failed
      `test_developer_bash[sops …]` and `[cat secrets.enc.env]`; dropping `src/schemas` from
      `WATCHED` failed `test_protected_and_watched_files_are_listed`. The codegraph prompt
      hook stays in the user settings (adding it here would run it twice).
- [x] **73.3** *(M)* Agents.
      Files: `.claude/agents/{architect,developer,test-writer,code-reviewer,docs-keeper,commit-block-planner}.md`,
      `.claude/review_code.prompt.md`.
      Rules: as in the plan of this phase (D-11, D-12).
      Tests: none.
      Methodology: unchanged.
- [x] **73.4** *(M)* Skills and the audit plan.
      Files: `.claude/skills/{run-phase,run-audit}/SKILL.md`, `audit-plan.md`.
      Tests: none.
      Methodology: unchanged.
- [x] **73.5** *(S)* GitHub review prompt.
      Files: `.github/workflows/claude.yml`.
      Rules: the workflow follows `.claude/review_code.prompt.md` in English; it stays inactive.
      Tests: none.
      Methodology: unchanged.
