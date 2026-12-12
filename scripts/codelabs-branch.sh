#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Build the qnx/codelabs contribution branch from the English codelabs and check it there.
#
#   scripts/codelabs-branch.sh --clone <qnx/codelabs checkout> --claat <claat binary> --published YYYY-MM-DD
#
# In the checkout: fetch origin, (re)create branch openplc-qnx-codelabs from origin/main, write every page of the
# "upstream" block of codelab/site/site.json (scripts/codelab-upstream.py), render each with claat into docs/,
# run that repository's own generate-codelabs.js and node tests, put docs/ back, and commit one codelab per commit
# (markdown/<id>/ only, as the qnx/codelabs guide asks). Host only: no QNX target is involved. Nothing is pushed.
# The report goes to stdout; the caller keeps it in results/upstream/codelabs-check.log.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
BRANCH=openplc-qnx-codelabs
EMAIL=84276911+aimanmalib@users.noreply.github.com
NAME="Aiman Malib"
CLONE= CLAAT= PUBLISHED=
while [ $# -gt 0 ]; do
  case $1 in
    --clone) CLONE=$2; shift 2 ;;
    --claat) CLAAT=$2; shift 2 ;;
    --published) PUBLISHED=$2; shift 2 ;;
    *) echo "codelabs-branch: unknown argument $1" >&2; exit 2 ;;
  esac
done
[ -n "$CLONE" ] && [ -n "$CLAAT" ] && [ -n "$PUBLISHED" ] || { sed -n 4,4p "$0" >&2; exit 2; }
[ -d "$CLONE/markdown" ] && [ -f "$CLONE/generate-codelabs.js" ] || { echo "$CLONE: not a qnx/codelabs checkout" >&2; exit 2; }
[ -x "$CLAAT" ] || { echo "$CLAAT: claat not executable" >&2; exit 2; }
[ -z "$(git -C "$CLONE" status --porcelain)" ] || { echo "$CLONE: working tree not clean" >&2; exit 1; }

IDS=$(python3 -c 'import json,sys; print(" ".join(p["id"] for p in json.load(open(sys.argv[1]))["upstream"]["pages"]))' \
  "$ROOT/codelab/site/site.json")
BEFORE=$(git -C "$CLONE" rev-parse --abbrev-ref HEAD)
restore() { git -C "$CLONE" checkout -q -- docs 2>/dev/null || true; git -C "$CLONE" clean -fdq -- docs 2>/dev/null || true
            git -C "$CLONE" checkout -q "$BEFORE" 2>/dev/null || true; }
trap restore EXIT

git -C "$CLONE" fetch -q origin
BASE=$(git -C "$CLONE" rev-parse --short origin/main)
echo "# qnx/codelabs branch $BRANCH: the English codelabs in that repository's layout (host side, no QNX target involved)"
echo "date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "openplc-qnx: $(git -C "$ROOT" rev-parse --short HEAD)$([ -n "$(git -C "$ROOT" status --porcelain)" ] && echo ' + working tree')"
echo "qnx/codelabs: $BASE ($(git -C "$CLONE" log -1 --format=%cs origin/main))"
echo "claat: $("$CLAAT" version 2>&1 | head -1), sha256 $(sha256sum "$CLAAT" | cut -c1-16)…"
echo "node: $(node --version)"
echo "pages: $IDS"
git -C "$CLONE" checkout -q -B "$BRANCH" origin/main

echo
echo "\$ python3 scripts/codelab-upstream.py --out <qnx/codelabs> --published $PUBLISHED"
python3 "$ROOT/scripts/codelab-upstream.py" --out "$CLONE" --published "$PUBLISHED" | sed "s|^$CLONE/||"

for id in $IDS; do
  echo
  echo "\$ claat export -f html -o docs ./markdown/$id/$id.md"
  (cd "$CLONE" && "$CLAAT" export -f html -o docs "./markdown/$id/$id.md" 2>&1)
  html=$CLONE/docs/$id/index.html
  [ -f "$html" ] || { echo "FAIL: no docs/$id/index.html"; exit 1; }
  echo "steps: $(grep -o '<google-codelab-step' "$html" | wc -l); code blocks: $(grep -o '<pre' "$html" | wc -l); images: $(grep -o '<img' "$html" | wc -l)"
done

echo
echo "\$ node generate-codelabs.js"
gen=$(cd "$CLONE" && node generate-codelabs.js 2>&1)
printf '%s\n' "$gen" | grep -v '^\s*$'
for id in $IDS; do
  grep -q "\"id\": \"$id\"" "$CLONE/docs/codelabs-list.js" || { echo "FAIL: $id not on the landing page list"; exit 1; }
done
printf '%s\n' "$gen" | grep -q ' 0 warnings' || { echo "FAIL: generate-codelabs.js warnings"; exit 1; }
echo "landing page list: $IDS listed"

echo
echo "\$ node --test 'test/*.test.js'"
(cd "$CLONE" && node --test 'test/*.test.js' 2>&1) | grep -E '^# (tests|pass|fail) '
(cd "$CLONE" && node --test 'test/*.test.js' >/dev/null 2>&1) || { echo "FAIL: qnx/codelabs tests"; exit 1; }

git -C "$CLONE" checkout -q -- docs
git -C "$CLONE" clean -fdq -- docs
echo
echo "\$ git status --short   # files the branch carries: markdown/<id>/ only"
git -C "$CLONE" status --short --untracked-files=all
other=$(git -C "$CLONE" status --porcelain --untracked-files=all | awk '{print $2}' | grep -v -E "^markdown/($(echo "$IDS" | tr ' ' '|'))/" || true)
[ -z "$other" ] || { echo "FAIL: files outside markdown/<id>/: $other"; exit 1; }

echo
for id in $IDS; do
  title=$(sed -n 's/^title: //p' "$CLONE/markdown/$id/$id.md" | head -1)
  git -C "$CLONE" add -- "markdown/$id"
  git -C "$CLONE" -c user.name="$NAME" -c user.email="$EMAIL" commit -q -m "Add codelab: $title" -- "markdown/$id"
  echo "commit $(git -C "$CLONE" rev-parse --short HEAD) $id ($(git -C "$CLONE" show --name-only --format= HEAD | wc -l) files)"
done
echo "branch $BRANCH = $BASE + $(git -C "$CLONE" rev-list --count "origin/main..$BRANCH") commits; not pushed"
echo "RESULT: PASS"
