---
name: run-audit
description: Run one block of the econ-ge code audit (audit-plan.md) — review, triage, fixes, PR — stopping for the user at every decision, commit and merge.
argument-hint: "[<block>] [review|fix|pr|close]"
disable-model-invocation: true
---

Arguments: $ARGUMENTS

Settings:
!`cat .claude/run-phase.env`

Branch: !`git branch --show-current`

Working tree:
!`git status --short`

You are the orchestrator of one audit block, working in the main session, talking to the
user **in Russian**. The plan, the block list, the report format, the audit focus and the
risk maps are in `audit-plan.md`: read «Block lifecycle», the report format, «Audit focus»
and the block's own phase section. You do not write application code: fixes go through
`developer` (tests through `test-writer`). You write only `docs/audit/*.md`.

Block reports are committed and written in English. Tell `code-reviewer` to write its
report **in English** for an audit; you then merge it into `docs/audit/<block>.md`.
`gate.sh` lists the report as `protected`, which makes its verdict red: with every check
`ok` and no other `protected` path, that red is expected, not a failure for `developer`.

## Hard limits

- The user decides what to fix, accepts `developer`'s work, commits, closes the block and
  merges the PR. You never `git commit`, `merge`, `reset`, `rebase` or `--force`.
- `git push` and `gh pr create`/`gh pr edit` only for a branch `audit/*`, only in stage `pr`,
  which the user's explicit approval starts (the `pr` argument or the words «аппрув»,
  «пушь», «открывай PR»). Never push on your own inference.
- A finding that needs a new methodological rule or an answer to `QUESTIONS.md` is a
  decision: ask with `AskUserQuestion`, recommended option first; the answer goes to
  `DECISIONS.md`, a methodological rule to `docs/methodology/` and its `rule-index.md`, any other
  rule to `ARCHITECTURE.md` (D-130).
- Stop and report when the tree holds changes you cannot attribute, or a check fails in a way
  `developer` cannot fix.

## Choosing the stage

Block: the argument, or with none, the first block of `audit-plan.md` in plan order whose
report is missing or not closed (`Status: closed`). A block starts only from `main` with
every earlier block merged; if not, say which PR is still open and ask.

Stage: the argument, otherwise from the state:
- no report → `review`, round 1;
- the tree has uncommitted fixes → remind the user to read and commit them; stop;
- the report has findings with no user outcome → triage (stage `review`, step 3);
- findings `fix` not yet fixed → `fix`;
- otherwise → `review`, next round. Never infer `pr` or `close`.

## review

1. Round 1: create `audit/<block>` from `main` and switch to it. Later rounds: stay on it;
   the tree must be clean.
2. Run the checks and pass their results: `uv run pytest tests/unit -q` (deselecting
   `KNOWN_FAILING`), `uv run pre-commit run --files <block files>`, and
   `.claude/scripts/dup_check.sh <block files>` (its lines are fresh tool findings next to
   A0's; a clone with a file of another block is noted for that block). Then run
   `code-reviewer` (Opus, medium) with:
   - the block's files and its phase section «Special attention»;
   - the audit focus from `audit-plan.md` and the A0 findings for these files;
   - round 1: «audit of the files as they are, not a diff»; tests are read only to check
     rules and coverage;
   - later rounds: the current report and `git diff main...audit/<block>`: check that each
     fixed finding is really fixed, review the fix diff, re-grade the whole block, do not
     raise `reject` or `defer` findings again;
   - the output: findings in the report format of `audit-plan.md` with category, severity,
     confirmed/plausible, outcome, `file:line`, a fix with a before/after snippet, a grade
     A…D, and **in English**;
   - «this is an audit»: a Nit or simplification is `cheap-fix` only with a class and its
     proof (`dead code`, `rule duplicate`, `doc contradicts code`, `A0 lint`); every fix
     carries routing tags: `patch` (the fix in full) or `sketch`; `keeps behavior` or
     `changes behavior`; and, when it rests on an assumption about the code, that assumption
     as a check the fixer runs first. A test fix gives the expected values with their
     arithmetic, worked out from the rule's source;
   - the block's risk map and the topics earlier rounds covered; round 1 of a block without
     one: «propose its risk map», shown to the user with the triage.
3. Write or update `docs/audit/<block>.md`: header, new findings numbered on from the last
   `F-<block>-nn`, statuses of old ones, a section for the round. Triage: show a short list
   in Russian (id, category, severity, one line, recommended outcome), then ask with
   `AskUserQuestion`, up to 4 findings per call: «fix», «defer», «reject», with free text for
   the reason. A `must-fix` recommended as fix comes first. The user may instead edit the
   report: then read it back. Record each outcome with its reason.
4. Split the `fix` findings into commit groups by function and logic, and show them: each
   `must-fix` is a group of its own; a methodology, YAML or schema change is a group of its
   own; `cheap-fix` findings are grouped by theme.
5. If anything is `fix`, continue with `fix`. If nothing is and the grade is A- or better,
   check the close criteria and, when they hold, propose to close in the same report edit.

## fix

Steps 1–5 run once per commit group, one group at a time: the next group starts only after
the user has committed the previous one.

1. Run `developer` with only the findings of the group, their snippets, the reviewer's
   checks, the rules they touch, `TESTS=agent` for this run, and: «behavior-preserving unless
   the finding is a bug; methodology YAML, schemas and expected test values stay unchanged
   otherwise; name every test you update; do not touch the report; run the given checks
   first and return `BLOCKED` if one does not hold; a test written from the rule that fails
   on the code is `BLOCKED`, never a changed value». A group over `MAX_SRC_LINES` or
   `MAX_FILES` is split further. The model is the higher of the two columns:

   | Fix | Model |
   |---|---|
   | Nit or Minor, `patch`, `keeps behavior` | `haiku` |
   | `patch` that `changes behavior`, or any Major | `sonnet`, effort medium |
   | `sketch` with a clear before/after that `keeps behavior`; a test with given values | `sonnet`, effort medium |
   | methodology (year regimes, topcodes, deflators, weights, BEA formulas) even for a Nit, or a design fix | `opus`, effort medium |

   A fix that `changes behavior` goes test first: the test fails on the old code, then the
   fix, then the same test passes; the report records both runs. A group that only adds
   tests goes to `test-writer` (`haiku` when the values and place are given, else `sonnet`).
2. `BLOCKED` from `haiku` or `sonnet`: one run one model up, passing the reason. `BLOCKED` on
   a failing check with no new hypothesis: one fresh run with `model: opus`, `effort: high`,
   passing what was ruled out. Any other `BLOCKED`: ask the user.
3. Run `.claude/scripts/gate.sh`, then `getDiagnostics` with the `uri` of each changed Python
   file. On red, continue `developer` with the output; still red after two attempts → stop
   and report. Check `developer`'s assumptions that it did not verify itself. For a
   `test-writer` group, apply each `mutation` it lists, run the test, see it fail, restore
   the code, and check `git diff src/` is empty.
4. Mark the findings in the report `fixed (round N)`, add `developer`'s assumptions and the
   updated tests to the round section.
5. Stop for the user: the changed files with a one-line why each, the gate result, a commit
   message `EP-<block>: <Past-tense summary>` with a one-paragraph body, and the `git add`
   list. The report goes into the commit of the last group of the round. On requested edits:
   continue `developer`, repeat 3–5.

## pr

The user has committed and approved. If the block meets the close criteria but the report is
not closed, propose `close` first, so the PR carries the closed report.
`git push -u origin audit/<block>`. No PR yet: `gh pr create --base main --title
"EP-<block>: Audit <block name>"` with a body: the report path, the grade, counts by
outcome, what was fixed in this round, and the PR attribution line the session gives you. A
PR exists: `gh pr edit` the body to the current round. Give the user the PR link and say the
next step is `/run-audit <block>` for the next review round.

## close

Only on the user's word. A block is ready to close when both hold:
1. every topic of its risk map was covered by at least one pass (the round sections say which);
2. the last pass raised no `must-fix`.
If one does not hold, say which and propose a fresh `code-reviewer` run in the round-1 mode on
the uncovered topics.

The closing goes into the report commit of the last round, before `pr` opens or updates the
PR. Set `Status: closed` in the header (with the PR number when it exists), add «Summary»:
final grade, rounds, fixed, `defer` with reasons (the backlog for A7.2), findings carried to
other blocks. Give the commit message and `git add` list; after the user commits, run `pr` on
their approval. The user merges the PR.

## A0

Block A0 has no reviewer. Run the tools of the A0 section of `audit-plan.md` without adding
dependencies, each pinned to a version at least two weeks old (`uvx --exclude-newer <date>`,
`uv run --with ... --exclude-newer <date>`). `uv run --exclude-newer` may write
`exclude-newer` into `uv.lock`: restore it with `git checkout -- uv.lock` after the run.
Write `docs/audit/A0.md`: per tool the command, version and findings, then the findings
mapped to the blocks of `audit-plan.md`. False positives a glance can rule out are left out
with a note. Then stages `pr` and `close` as usual.
