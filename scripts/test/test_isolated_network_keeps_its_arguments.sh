#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  Does isolated_network.sh still receive the arguments it was given?
# ===========================================================================
#
#  isolated_network.sh is the gate a release candidate passes before it gets
#  a tag, and `--tree` is how a candidate is named. The file re-executes
#  itself inside a network namespace, which means every option has to survive
#  an exec into a second copy of the script.
#
#  On 2026-11-29 none of them did. The re-exec passed "$@" after the option
#  loop had already consumed it with shift, so the working copy of the script
#  ran with no arguments: TREE fell back to build/wam-core, whose node was
#  nine days old, and the run gated v0.1.16 by measuring v0.1.15. It printed
#  `from WAM Coin version v0.1.15` in its own banner and then
#  `10 passed -- the candidate behaved like a network`, and both lines were
#  true of a tree nobody had asked about.
#
#  That is the failure this project keeps meeting in different clothes: a
#  check that runs, passes, and is about something else. So this asserts the
#  crossing itself rather than trusting it.
#
#  It mines nothing and starts nothing. WAM_ISOLATED_PRINT_PLAN makes the
#  harness print what survived the re-exec and stop, so this costs
#  milliseconds and is safe anywhere -- including the CI that the harness
#  itself refuses to run on.
#
#      exit 0  the options crossed
#      exit 1  they did not
#      exit 2  the harness could not be run at all
# ===========================================================================
set -uo pipefail

GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; DIM=$'\033[2m'; OFF=$'\033[0m'
if [ ! -t 1 ]; then GRN=; RED=; YLW=; DIM=; OFF=; fi

ROOT="$(cd -- "$(dirname -- "$0")/../.." && pwd)"
HARNESS="$ROOT/scripts/test/isolated_network.sh"
[ -r "$HARNESS" ] || { printf '  !!    no %s\n' "$HARNESS"; exit 2; }

FAILED=0
ok()  { printf '  %sok%s    %s\n' "$GRN" "$OFF" "$*"; }
bad() { FAILED=1; printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$1"
        shift || true; for l in "$@"; do printf '        %s\n' "$l"; done; }
note(){ printf '  %s..%s    %s\n' "$DIM" "$OFF" "$*"; }

# A tree that cannot exist, so a pass cannot come from a path that happens to
# be lying around, and a number no default could produce.
WANT_TREE="/nonexistent/wam-candidate-$$"
WANT_NODES=7

PLAN="$(WAM_ISOLATED_PRINT_PLAN=1 bash "$HARNESS" \
            --tree "$WANT_TREE" --nodes "$WANT_NODES" --keep 2>&1)" || {
    bad "the harness would not even print its plan" "$PLAN"
    exit 2
}

get() { printf '%s\n' "$PLAN" | sed -n "s/^$1=//p" | head -1; }

GOT_TREE="$(get tree)"; GOT_NODES="$(get nodes)"
GOT_KEEP="$(get keep)"; GOT_NETNS="$(get netns)"

# THE ONE THAT MATTERS. --tree names the candidate; if it does not arrive,
# the harness gates whatever was built last instead, and says it passed.
if [ "$GOT_TREE" = "$WANT_TREE" ]; then
    ok "--tree arrives in the copy that does the work"
else
    bad "--tree did not survive the re-exec into the namespace" \
        "asked for: $WANT_TREE" \
        "it used:   ${GOT_TREE:-<nothing>}" \
        "A release gated by this harness was gated against the wrong tree."
fi

[ "$GOT_NODES" = "$WANT_NODES" ] \
    && ok "--nodes arrives ($GOT_NODES)" \
    || bad "--nodes did not survive" "asked for $WANT_NODES, got ${GOT_NODES:-<nothing>}"

[ "$GOT_KEEP" = "1" ] \
    && ok "--keep arrives" \
    || bad "--keep did not survive" "got ${GOT_KEEP:-<nothing>}"

# AND THAT THE CROSSING HAPPENED AT ALL.
#
# If the namespace was never entered, the three checks above passed without
# testing anything: there was no exec for an argument to be lost in. That is
# a gap in the evidence, not a pass, and the harness's own header says the
# run continues without a namespace where user namespaces are unavailable.
if [ "$GOT_NETNS" = "1" ]; then
    ok "and it crossed a network namespace to get there"
else
    printf '  %s!!%s    the namespace was not entered, so nothing was crossed\n' \
           "$YLW" "$OFF"
    note "unshare -rn is unavailable here; this proves the parse, not the exec"
    note "run it on a machine with user namespaces to prove the exec"
fi

printf '\n'
[ "$FAILED" -eq 0 ] \
    && printf '  every option isolated_network.sh documents reaches the run\n\n' \
    || printf '  %sthe harness is not measuring what it is told to measure%s\n\n' "$RED" "$OFF"
exit "$FAILED"
