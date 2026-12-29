#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_pre_push_refuses.sh -- the hook that guards the account is itself
#                              guarded, because it has already been wrong
# ===========================================================================
#
#  scripts/hooks/pre-push gained a block on 9 December 2026 that runs the CI
#  guards before every push, to every remote, at the owner's instruction:
#  "put a guard that stops you from the things that get the account banned,
#  and then do the work -- so you do not guess, or one day make a mistake."
#
#  Its first version refused EVERY push on a CLEAN tree, and the reason is
#  the one this file exists to catch: it picked the first python on PATH,
#  and on the owner's Windows machine that is the Microsoft Store stub --
#  on PATH, answers `command -v`, prints nothing, exits 49. Every guard it
#  ran "failed". A hook that is wrong on a clean tree is a hook somebody
#  passes --no-verify to by habit, and then it guards nothing on the day it
#  matters. That failure was invisible from reading the hook and obvious the
#  first time it was run.
#
#  IT MATTERS WHICH SHELL THIS RUNS IN, AND THAT IS NOT A FLAW IN IT.
#
#  It passed in Git Bash and failed in WSL the same hour, because the two
#  shells answer different questions: `gh` is on one and not the other, and
#  check_ci_reruns.py exits 2 -- "could not ask" -- without it. The hook read
#  not-zero as refused and blocked every WSL push with a sentence claiming
#  something had been found. The convention is sweep.sh's, written there
#  months ago: 0 passed, 1 found, 2 could not ask. Run this where you
#  actually push from, and if that is both, run it in both.
#
#  So this asks both halves, which is the whole point:
#
#    * a clean tree pushes, to every remote, including with WAM_SHIP=1 set
#    * each of the three things that cost this project an account is refused
#
#  WAM_SHIP=1 IS SET THROUGHOUT ON PURPOSE. scripts/ship.sh sets it on every
#  ordinary push, and the hook exits 0 on it a few lines further down. If the
#  CI block is ever moved below that line it stops running on the only path
#  anybody uses, and these cases go green while guarding nothing -- so they
#  are run the way the real path runs.
#
#  Nothing is pushed. The hook is invoked exactly as git invokes it: remote
#  name in $1, URL in $2, refs on stdin. What is planted is planted in a commit
#  that no branch names; the working tree is not touched.
#
#      exit 0  the hook allows what it must and refuses what it must
#      exit 1  it does not
#      exit 2  the check could not run
# ===========================================================================

set -uo pipefail

ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
    echo "  not a git checkout"; exit 2; }
cd "$ROOT" || exit 2

HOOK=scripts/hooks/pre-push
WF=.github/workflows/platform-build.yml
[ -x "$HOOK" ] || [ -f "$HOOK" ] || { echo "  no $HOOK"; exit 2; }
[ -f "$WF" ]   || { echo "  no $WF"; exit 2; }

PY=""
for c in python3 python py; do
    command -v "$c" >/dev/null 2>&1 || continue
    [ "$("$c" -c 'print("ok")' 2>/dev/null)" = "ok" ] || continue
    PY="$c"; break
done
[ -n "$PY" ] || { echo "  no working python"; exit 2; }

GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'
pass=0; fail=0

PLANTED="$(mktemp)"
# The hook counts a day's pushes to GitHub. These are not pushes, so they are
# counted somewhere else and the real count is left alone.
export WAM_GITHUB_LOG="$(mktemp)"
# Nor does proving the hook need a dozen requests to GitHub in one minute.
export WAM_CI_OFFLINE=1
trap 'rm -f "$PLANTED" "$WAM_GITHUB_LOG"' EXIT

SHA="$(git rev-parse HEAD)"

# Run the hook as git runs it. WAM_SHIP=1 for the reason in the header.
#
# The third argument is the LOCAL sha on the ref line -- the commit being
# pushed. It defaults to HEAD, which is what the clean-tree cases want.
#
# It exists because of a finding of 10 December 2026: the hook judged the
# checkout and never read the refs git hands it, so a push of any ref that
# was not the checkout was waved through on somebody else's clean tree. The
# hook asks the commit now, and the cases below are in a commit and nowhere
# else, so a hook that goes back to reading the checkout fails here.
hook_rc() {
    rc_sha="${3:-$SHA}"
    printf 'refs/heads/main %s refs/heads/main %s\n' "$rc_sha" "$SHA" \
        | WAM_SHIP=1 bash "$HOOK" "$1" "$2" >/dev/null 2>&1
    echo $?
}

# The same, with the ref line written out, for what a push does to a ref.
line_rc() {
    printf '%s\n' "$2" | WAM_SHIP=1 bash "$HOOK" github "$1" >/dev/null 2>&1
    echo $?
}

ok()  { pass=$((pass+1)); printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; }
bad() { fail=$((fail+1)); printf '  %sFAIL%s  %s\n          %s\n' "$RED" "$OFF" "$1" "$2"; }

printf '\n%s  the push that would cost the account is stopped here%s\n\n' "$BLD" "$OFF"

# ---- a clean tree must push, everywhere -----------------------------------
while IFS='|' read -r label name url; do
    [ -n "$label" ] || continue
    rc="$(hook_rc "$name" "$url")"
    if [ "$rc" -eq 0 ]; then
        ok "a clean tree pushes $label"
    else
        bad "a clean tree pushes $label" \
            "the hook refused a clean tree (exit $rc) -- it will be bypassed by habit"
    fi
done <<'REMOTES'
to the GitHub mirror|github|https://github.com/example/wam-blockchain-core.git
to the GitLab deploy remote|origin|https://gitlab.com/WAMCoin/wam-blockchain-core.git
to the gitea mirror|gitea|https://gitea.com/wamcoin/wam-blockchain-core.git
REMOTES

# ---- and each banned thing must be refused --------------------------------
#
# Planted inside a real `run:` block, because that is where one would really
# appear and because the guards skip comments and quoted regions.
plant() {
    # The first line of the first `run:` block, whatever that block does. This
    # used to look for one line of the workflow, and when that line went, every
    # case below was tried on a file with nothing planted in it.
    PLANT_LINE="$1" "$PY" - "$WF" > "$PLANTED" <<'PY' || return 1
import os, re, sys
s = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"^( *)run: \|\n( +)", s, re.M)
if not m:
    raise SystemExit("no run: block in the workflow")
sys.stdout.buffer.write((s[:m.start(2)] + m.group(2) + os.environ["PLANT_LINE"]
                         + "\n" + s[m.start(2):]).encode("utf-8"))
PY
    grep -qF -- "$1" "$PLANTED" || return 1
    # Built with plumbing on purpose: hash-object, a throwaway index, and
    # commit-tree. Nothing is checked out, HEAD does not move, no branch is
    # created and the working tree is not disturbed -- a test that moves the
    # developer's HEAD to prove a point is a test that loses their work the
    # day it is interrupted.
    PLANT_IDX="$(git rev-parse --git-dir)/test-plant-index"
    rm -f "$PLANT_IDX"
    plant_blob="$(git hash-object -w "$PLANTED")" || return 1
    GIT_INDEX_FILE="$PLANT_IDX" git read-tree HEAD || return 1
    GIT_INDEX_FILE="$PLANT_IDX" git update-index --add \
        --cacheinfo 100644,"$plant_blob",".github/workflows/platform-build.yml" \
        || return 1
    plant_tree="$(GIT_INDEX_FILE="$PLANT_IDX" git write-tree)" || return 1
    PLANTED_SHA="$(git commit-tree "$plant_tree" -p HEAD \
                   -m 'planted by test_pre_push_refuses.sh, never pushed')" \
        || return 1
    rm -f "$PLANT_IDX"
}

while IFS='|' read -r label line; do
    [ -n "$label" ] || continue
    if ! plant "$line"; then
        bad "$label" "could not plant the line"
        continue
    fi
    rc="$(hook_rc github https://github.com/example/wam-blockchain-core.git \
          "$PLANTED_SHA")"
    if [ "$rc" -ne 0 ]; then
        ok "refused: $label"
    else
        bad "refused: $label" "the hook allowed it -- this is how an account is lost"
    fi
done <<'PLANTS'
mining, the first account|wam-cli -regtest generatetoaddress 2 "$addr"
a node on the live test network, the third account|wamd -testnet -addnode=169.58.159.165
a node backgrounded with -daemon|wamd -daemon
the miner, mining|./bin/wam-miner --solo --threads 4
a third-party miner|xmrig -o pool.example.com:3333
PLANTS

# ---- and what is on GitHub is not undone, WAM_SHIP or not -------------------
#
# The rules are proved one by one in test_github_account_guards.py. What is
# asked here is that the hook reaches them, on the path ship.sh takes.
HUB=https://github.com/example/wam-blockchain-core.git
ZERO=0000000000000000000000000000000000000000
OLD="$(git rev-parse HEAD~1)"
for c in "a tag deleted|(delete) $ZERO refs/tags/v0.0.1 $OLD" \
         "a tag moved|refs/tags/v0.0.1 $SHA refs/tags/v0.0.1 $OLD" \
         "main taken back a commit|refs/heads/main $OLD refs/heads/main $SHA"; do
    rc="$(line_rc "$HUB" "${c#*|}")"
    if [ "$rc" -ne 0 ]; then ok "refused: ${c%%|*}"
    else bad "refused: ${c%%|*}" "the hook let it reach GitHub"; fi
done
rc="$(line_rc "$HUB" "refs/heads/main $SHA refs/heads/main $OLD")"
if [ "$rc" -eq 0 ]; then ok "and main moving forward goes out"
else bad "and main moving forward goes out" "the hook refused ordinary work (exit $rc)"; fi

# ---- and a release nobody attacked or read does not leave, for anywhere -----
#
# Both are asked before either refuses, so both have to be heard here.
WAM_LAB="$(mktemp -d)"; export WAM_LAB; mkdir "$WAM_LAB/experiments"
for url in https://gitlab.com/WAMCoin/wam-coin.git "$HUB"; do
    out="$(printf '%s\n' "refs/tags/v9.9.9 $SHA refs/tags/v9.9.9 $ZERO" \
           | WAM_SHIP=1 bash "$HOOK" x "$url" 2>&1)"; rc=$?
    for c in "nobody attacked|says it was attacked" "whose message nobody read|not an annotated tag"; do
        if [ "$rc" -ne 0 ] && printf '%s' "$out" | grep -qF -- "${c#*|}"; then
            ok "refused: a release tag ${c%%|*}, to ${url#https://}"
        else bad "refused: a release tag ${c%%|*}" "the hook did not ask about v9.9.9 (exit $rc)"; fi
    done
done
rm -rf "$WAM_LAB"; unset WAM_LAB

printf '\n'
if [ "$fail" -gt 0 ]; then
    printf '%s%s  %d failed%s -- the account guard does not hold\n\n' "$BLD" "$RED" "$fail" "$OFF"
    exit 1
fi
printf '%s%s  %d passed: a clean tree ships, and the three causes do not%s\n\n' \
       "$BLD" "$GRN" "$pass" "$OFF"
exit 0
