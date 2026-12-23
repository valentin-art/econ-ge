#!/usr/bin/env bash
# Dead code (vulture) and copy-paste clones (pylint duplicate-code) in the given
# Python files, for the phase reviewer: candidates, not a gate. Exit 0 always.
#   .claude/scripts/dup_check.sh <repo-relative .py file>...
# DUP_MIN_LINES (default 6) sets the shortest clone reported.
set -u
root="$(git rev-parse --show-toplevel)"
cd "$root" || exit 0

mapfile -t files < <(printf '%s\n' "$@" | grep '^src/.*\.py$')
if [ "${#files[@]}" -eq 0 ]; then
  echo "dup_check: no src/ .py files given"
  exit 0
fi
# pylint names modules with dots: src/a/b.py -> src.a.b
modules="$(printf '%s\n' "${files[@]}" | sed 's/\.py$//; s#/#.#g')"

echo "vulture (unused code, confidence >= 80):"
# The whole src/ is scanned (usage is cross-file), then filtered to the given files.
uvx vulture src --min-confidence 80 2>/dev/null |
  grep -F -f <(printf '%s:\n' "${files[@]}") || echo "  none"

echo "pylint duplicate-code (clones touching the given files):"
# Each clone is a block that starts at an R0801 line and lists `==module:[a:b]`.
uvx pylint --disable=all --enable=duplicate-code --min-similarity-lines="${DUP_MIN_LINES:-6}" \
  --score=n src 2>/dev/null |
  awk -v modules="$modules" '
    BEGIN { n = split(modules, m, "\n") }
    function flush() { if (keep) printf "%s", block; block = ""; keep = 0 }
    /R0801/ { flush() }
    /^==/ { for (i = 1; i <= n; i++) if (index($0, "==" m[i] ":")) keep = 1 }
    { block = block $0 "\n" }
    END { flush() }
  ' | grep . || echo "  none"
exit 0
