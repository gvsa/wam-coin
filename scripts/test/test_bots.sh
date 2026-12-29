#!/bin/bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_bots.sh -- every bot test, in one command the sweep can call
# ===========================================================================
#
#      bash scripts/test/test_bots.sh
#
#  WHY
#
#  bots/test/ holds eight files and a hundred and twenty-seven cases over
#  what reaches Telegram and Discord: the markup, the routing, the release
#  gate, and the preamble -- the one thing that decides whether a release is
#  announced or whether its filing instructions are.
#
#  scripts/sweep.sh ran none of them. Not one, since the day the directory
#  was created.
#
#  bots/README.md says how to run them, in a for-loop a person is expected to
#  type. That is not a guard, and the cost of it is measurable: the preamble
#  test written on 2026-11-26 -- after the channels twice received the tag
#  file's editing instructions instead of the release -- said in its own
#  comment that release.yml hands the bot a body with the preamble still in
#  it. That stopped being true in the same commit that wrote the test, which
#  taught release.yml to drop the preamble itself. The test went on asserting
#  a premise that no longer held for eight days, and the two strips it could
#  no longer see composed into a third fault: the workflow cut at the rule
#  under the preamble and the bot cut at the next rule, deleting the two
#  paragraphs the tag file exists to protect.
#
#  Nothing was going to notice, because nothing ran it.
#
#  So the loop out of the README is a file, and the sweep calls the file.
#  Exit 0 all passed, 1 something failed, 2 node is not here -- which is this
#  project's convention for a check that could not look, and is not a pass.
# ===========================================================================

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../.." && pwd)"
cd "$HERE" || exit 2

GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'

if ! command -v node >/dev/null 2>&1; then
    printf '  %s??%s  node is not installed, so the bot tests could not run\n' \
        "$YLW" "$OFF"
    exit 2
fi

shopt -s nullglob
files=(bots/test/*.test.js)
if [ ${#files[@]} -eq 0 ]; then
    printf '  %sFAIL%s  bots/test/ holds no test files at all\n' "$RED" "$OFF"
    printf '        This check exists because that directory is what stands\n'
    printf '        between a tag message and five thousand people.\n'
    exit 1
fi

printf '\n%s  what the bots would say%s\n\n' "$BLD" "$OFF"

pass=0; fail=0
for f in "${files[@]}"; do
    name="$(basename "$f" .test.js)"
    out="$(node "$f" 2>&1)"
    rc=$?
    # The count each file prints for itself, so a file that silently runs
    # nothing cannot be reported as a file that passed.
    tally="$(printf '%s' "$out" | sed 's/\x1b\[[0-9;]*m//g' \
             | grep -oE '[0-9]+ (passed|failed)' | tr '\n' ' ' | sed 's/ $//')"
    if [ $rc -eq 0 ] && [ -n "$tally" ]; then
        printf '  %sok%s    %-28s %s\n' "$GRN" "$OFF" "$name" "$tally"
        pass=$((pass+1))
    elif [ $rc -eq 0 ]; then
        printf '  %sFAIL%s  %-28s exited 0 and counted nothing\n' \
            "$RED" "$OFF" "$name"
        fail=$((fail+1))
    else
        printf '  %sFAIL%s  %-28s\n' "$RED" "$OFF" "$name"
        printf '%s' "$out" | sed 's/\x1b\[[0-9;]*m//g' \
            | grep -iE '^ *(FAIL|AssertionError|Error)' | head -4 \
            | sed 's/^/        /'
        fail=$((fail+1))
    fi
done

echo
if [ $fail -gt 0 ]; then
    printf ' %s%s%d of %d bot test files failed%s\n\n' \
        "$RED" "$BLD" "$fail" "$((pass+fail))" "$OFF"
    exit 1
fi
printf ' %s%sall %d bot test files passed%s\n\n' "$GRN" "$BLD" "$pass" "$OFF"
exit 0
