#!/usr/bin/env bash
# Objective checks of the uncommitted change, without an LLM. Exit 0: green.
# Run by the orchestrator after each developer pass, before it edits any docs.
set -u
root="$(git rev-parse --show-toplevel)"
cd "$root" || exit 1
unset VIRTUAL_ENV

if [ -z "$(git status --porcelain)" ]; then
  echo "gate: nothing to check, the working tree is clean"
  exit 1
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
failed=0

# check NAME CMD...: one line "ok"/"FAIL" (with the log tail).
check() {
  name="$1"
  shift
  if "$@" >"$tmp/log" 2>&1; then
    echo "ok    $name"
  else
    echo "FAIL  $name"
    tail -n 40 "$tmp/log"
    failed=1
  fi
}

# Changed and untracked files that still exist: pre-commit runs only on them.
mapfile -t changed < <(
  { git diff HEAD --name-only --no-renames; git ls-files -o --exclude-standard; } |
    sort -u | while read -r f; do [ -f "$f" ] && echo "$f"; done
)

# pre-commit is the lint entry point (ruff, ruff-format, mypy on src/, sqlfluff on
# dbt/models/, detect-secrets, nbstripout). Its fixers rewrite files: a second
# run shows whether anything is still wrong after them.
if [ "${#changed[@]}" -gt 0 ]; then
  uv run pre-commit run --files "${changed[@]}" >/dev/null 2>&1 || true
  check "pre-commit" uv run pre-commit run --files "${changed[@]}"
fi

# What Pylance shows in the editor; mypy above sees src/ only. Errors that HEAD
# already has do not fail the gate.
if [ "${#changed[@]}" -gt 0 ]; then
  check "pyright (new errors)" python3 "$root/.claude/scripts/type_check.py" "${changed[@]}"
fi

# tests/integration needs the live warehouse, which agents never touch. Tests
# that fail on purpose (KNOWN_FAILING in run-phase.env) are deselected.
# 4 processes, not `-n auto`: about 8 GB of RAM. 2 Polars threads, not 1: tests that
# compare two runs must still see an unstable row order.
deselect=()
known="$(sed -n 's/^KNOWN_FAILING=\([^#]*\).*/\1/p' .claude/run-phase.env)"
for id in $known; do deselect+=(--deselect "$id"); done
check "pytest (unit)" env POLARS_MAX_THREADS=2 \
  uv run pytest tests/unit -q -n 4 --dist worksteal "${deselect[@]}"

if [ -n "$(git status --porcelain -- dbt)" ]; then
  if [ -n "${DATA_ROOT:-}" ] && [ -x dbt/.venv/bin/dbt ]; then
    check "dbt parse" bash -c 'cd dbt && .venv/bin/dbt parse --quiet'
  else
    echo "skip  dbt parse (no DATA_ROOT or dbt venv)"
  fi
else
  echo "skip  dbt (unchanged)"
fi

echo "--- diff"
python3 "$root/.claude/scripts/diff_check.py" || failed=1

# The reviewer reads the graph: it must see this change. Not a check of the code.
codegraph sync -q "$root" >/dev/null 2>&1 || echo "warn  codegraph sync failed"

if [ "$failed" -eq 0 ]; then
  echo "verdict: green"
else
  echo "verdict: red"
fi
exit "$failed"
