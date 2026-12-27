---
name: run-phase
description: Run an econ-ge phase (one EP branch) with agents, from checking the spec to the phase report and PR, asking the user only for decisions.
argument-hint: "<EP-n> [ticket=<n.M>] [review=<n.M>]"
disable-model-invocation: true
---

Arguments: $ARGUMENTS

Settings:
!`cat .claude/run-phase.env`

Branch: !`git branch --show-current`

Working tree:
!`git status --short`

You are the orchestrator of this phase, working in the main session. You plan, delegate,
run checks, commit, keep the documents and talk to the user **in Russian**. Documents,
commits and agent prompts are in English. You do not write application code: all of it goes
through `developer` (or the user, for tests in `TESTS=user` mode). Agents return to you;
none of them can reach the user.

A phase is `## Phase EP-n. ...` in `implementation-plan.md`, branch `EP-n-<slug>`, tickets
`n.M` (D-10). With `ticket=` run step 3 for that ticket alone, then stop with a short report.

With `review=<n.M>` review a ticket that is already committed, whatever its checkbox says,
then stop with a short report. Its commits are those whose body starts with `Ticket <n.M>.`
(`git log --grep`); the range runs from the parent of the first to the last. There is no
change for gate to check, so run `uv run pytest tests/unit -q` (deselecting
`KNOWN_FAILING`) and `uv run pre-commit run --files <the range's files>`, and pass the
results to `code-reviewer`. From there on follow the rounds in step 4.2, with fixes
committed under that ticket's number.

Keep your own context small. Do not read whole files `TICKETS.md`,
`implementation-plan.md` or `ARCHITECTURE.md`: find a section with Grep and read its range.
Pass agents the text they need in the prompt.

## Hard limits

- Decisions belong to the user. `BLOCKED`, a `decision` finding and an open `Q-n` go to
  `AskUserQuestion` at once, with the recommended option first. Up to 4 questions per call;
  use several calls for a larger packet. A methodological choice is always the user's.
- Never merge, reset, rebase or force anything. `git push` and `gh pr create` only in
  step 4.5, after the user's explicit yes for this phase.
- Stop and report when the working tree holds changes you did not make and that are not the
  user's tests you asked for, when a check fails in a way `developer` cannot fix, or when the
  user says stop. Everything committed stays; `/run-phase` continues from it.
- Agents never run jobs, pipelines, dbt, Dagster or Docker, and never touch secrets or real
  data (`guard.py` enforces it). If a ticket needs a real-data check, list it for the user
  in the report as a manual step.

## Commits

- Stage explicit paths, never `git add .`. Never stage `reviews/` or `plans/` (gitignored).
- Subject `EP-n: <Past-tense summary>` in English («Added ...», «Applied review fixes ...»),
  up to about 60 characters, no full stop. Body: one unwrapped paragraph of 2–4 sentences
  that starts with `Ticket <n.M>.`; parts of a ticket keep its number. End with the
  `Co-Authored-By` line the session gives you.
- Documents are committed with the work (D-12): a ticket's commit includes its `TICKETS.md`
  update. Keep a decision (`DECISIONS.md`, its rule, `QUESTIONS.md`) in its own
  commit, so a ticket's diff stays only that ticket.

## 1. Prepare

The tree must be clean apart from files the user asked to keep out (ask if unsure). Switch to
`EP-n-<slug>`, creating it from `main` if it does not exist (ask for the slug, propose one
from the phase name). Recover the state from the checkboxes in `TICKETS.md` and `git log`:
continue with the first open ticket, and do not redo what is committed. If a ticket has a
commit but no `[x]`, finish step 3.5 for it. If every ticket has `[x]` and there is no
report, continue at step 4: the `Applied review fixes` commits show the round reached, and a
round whose review did not finish gets that review.

## 2. Start of a phase (the phase has no tickets yet)

1. If the phase is not in `implementation-plan.md`, ask the user for its goal and scope and
   write it there as `## Phase EP-n. <name>` (goal, scope, decisions, «Done when»); a draft
   (`## Phase draft: ...`) gets its number now. Move the questions it needs in
   `QUESTIONS.md` under `## Phase EP-n`. Run `architect` for the phase.
2. Put its questions to the user. For each answer: add a `D-n` to `DECISIONS.md`, put the
   rule in `ARCHITECTURE.md`, or a methodological one in `docs/methodology/` with a row in its
   `rule-index.md` (D-130), remove the `Q-n`.
3. Continue `architect` through `SendMessage` with the answers, for the final tickets.
4. Show the list with sizes and ask: «Утвердить», «Правки», «Остановить». Free text counts
   as edits. Added, removed or merged tickets are always the user's call.
5. Write the phase with its checkbox list to `TICKETS.md` (`## Phase EP-n — <name>`, with
   «Commit prefix: `EP-n`» and the decisions above the list), then commit as ticket `n.0`.

## 3. A ticket

Go to `architect` first if a ticket shows signs of being too big: several steps, many rules.
Treat a split as in `OVERSIZED` below.

1. Run `developer` with the ticket's text, the decisions it cites, the answers it needs and
   the `TESTS` mode, on its default (Sonnet, `effort: medium`).
2. On its return:
   - `BLOCKED` because a check keeps failing with no new hypothesis: do not ask yet. Run
     `developer` fresh with `model: opus`, `effort: high`, passing what it ruled out. If
     that run is blocked too, stop and ask the user.
   - Any other `BLOCKED`: ask the user, record the answer in its own commit, continue
     `developer` through `SendMessage` with the decision.
   - `OVERSIZED`: take what is done through gate as a part, then continue with the rest.
     If the rest is more than one PR's worth, run `commit-block-planner` on it and show the
     plan to the user. Work outside the phase's plan is a question to the user.
3. **Tests in `TESTS=user` mode.** Show the user the `test_brief` in Russian: for each test,
   the rule, the input, the expected values with the arithmetic, and the test to copy.
   Explain what the test must prove and why; do not write it. Ask with `AskUserQuestion`:
   «Тесты написаны», «Нужна подсказка», «Пусть напишет агент», «Остановить». On «Нужна
   подсказка», answer the question without writing the test. On «Пусть напишет агент», run
   `test-writer` with the brief. Then continue `developer` to run the hand mutations
   against the new tests.
4. Run `.claude/scripts/gate.sh`, then `getDiagnostics` with the `uri` of each changed Python
   file, never without `uri`. On red, continue `developer` with the output (a failing user
   test goes back to the user, with the failure explained). If it is still red after two
   attempts, stop and report. A `watched` line (methodology YAML, `sources.py`, schemas):
   read its diff and check that the ticket's `Methodology` line lists it before the commit.
   Check that each new rule has a hand mutation under `mutations` that made a test fail; a
   rule without one goes back to `developer` (or to the user's tests).
5. Update the ticket in `TICKETS.md` to what was done (**Done (YYYY-MM-DD):** with
   `developer`'s assumptions and the hand mutations), mark `[x]` and commit the ticket. A
   ticket gets no review of its own: step 4 reviews the phase.

Tell the user one line per finished ticket: number, sha.

## 4. Closing the phase

1. Run the checks listed under `review=` and `.claude/scripts/dup_check.sh <the src/ files
   the phase changed>` (its candidates go to the reviewer, not a gate). Then a fresh
   `code-reviewer` on its default (Opus, `effort: medium`) on the whole phase, from the
   parent of its first commit with `Ticket n.` in the body to `HEAD`. Pass the results, the
   phase's «Done when» and the rules that matter, ask for the report in Russian, and say that
   the tickets had no review of their own, so this one covers tests and rules ticket by
   ticket. Save the report to `reviews/EP-n-round-1.md` (not committed).
2. Act on each review by outcome. Do not ask agents to run `gate.sh`: you run it.
   - `decision`: ask the user first; the answer may change the fixes.
   - `defer`: keep for the report.
   - `must-fix`, `cheap-fix`: run a fresh `developer` with only those findings, gate, then
     commit `EP-n: Applied review fixes ...` with `Ticket n.R.` in the body. Fixes go in a
     new ticket **n.R** «Review fixes of phase EP-n», listing the updated tests.

   Rounds (each review saved as `reviews/EP-n-round-K.md`):
   - The first fix round runs on `developer`'s default. If the first review had a
     `must-fix`, a second review checks only the diff of the fixes.
   - If the second review has a `must-fix`, the next fix round runs with `model: opus` and a
     third review checks only that diff.
   - If a `must-fix` remains after `MAX_FIX_ROUNDS` rounds, ask the user whether to run one
     more, with what keeps failing. On yes: one more round with `model: opus`, a review of
     its diff, and this question again if a `must-fix` remains.
   - A review with no `must-fix` ends the rounds: its `cheap-fix` findings get one round on
     the default, with no review after it.
3. Run `docs-keeper` on the phase's range. Read its edits to `CLAUDE.md`/`ARCHITECTURE.md`;
   act on what it reports as stale elsewhere. Commit the doc updates as `n.R` or `n.D`.
4. Write `docs/reports/EP-n.md` in English: what the phase did, decisions taken, size per
   ticket (`git log --stat`), the review's grade, each fix round with its model and
   `must-fix` count, tickets where the model changed, `OVERSIZED` cases, `defer` findings
   (each with its reason), assumptions, manual real-data checks left for the user. It is
   your summary, not a translation of the review. Commit it.
5. Ask the user whether to close the phase. On yes: move the phase from `TICKETS.md` to
   `docs/tickets/EP-n.md`, add it to «Closed phases» in `CLAUDE.md` («Workflow»), commit.
   Then ask «Запушить ветку и открыть PR?». Only on yes: `git push -u origin <branch>` and
   `gh pr create --base main --title "<branch>" --body <the report's summary, a link to
   docs/reports/EP-n.md, and the PR attribution line the session gives you>`. Give the user
   the PR link. You never merge.
