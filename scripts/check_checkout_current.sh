#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_checkout_current.sh -- is this clone still the software we publish?
# ===========================================================================
#
#      bash scripts/check_checkout_current.sh
#      bash scripts/check_checkout_current.sh --quiet
#
#  exit 0  this checkout builds the newest release, or the check could not
#          be made (no network, no Python) and said so
#  exit 1  this checkout is behind, and nothing in between changed consensus
#  exit 2  this checkout is behind a release that changed a consensus rule,
#          so the node it builds will be rejected by the network
#
#  WHY THIS EXISTS
#
#  install.sh builds whatever is in the clone it is run from, and never
#  asked whether that was still current. The explorer invites strangers with
#  one line -- "Run one yourself: ./install.sh --network testnet" -- so a
#  person who cloned the repository last week and ran it today silently got
#  last week's node.
#
#  On 26 August someone did exactly that and joined on v0.1.5, two releases
#  behind, stayed briefly and left. Nothing had gone wrong from their side.
#  We handed them a tool that builds the past without saying so.
#
#  The founder put the cost plainly: somebody running a withdrawn release
#  does not conclude "my copy is old". They conclude the system is broken,
#  and they do not come back. At the beginning, that is the whole cost.
#
#  And on 15 September it stops being about impressions. A clone taken
#  before the consensus release builds a node that is rejected at height 1
#  and is never told why -- the protocol carries blocks, not notices.
#
#  HOW IT DECIDES A RELEASE CHANGED CONSENSUS
#
#  By the MANDATORY: line in the message of its tag, and when there is none,
#  by the consensus files at both tags. Both are asked of where they are
#  published and not of this clone: a stale clone's own tags are stale too.
#  scripts/lib/releases.py knows where that is.
# ===========================================================================

set -uo pipefail

# An interpreter that is actually Python: `python3` on Windows is a
# Microsoft Store stub that runs nothing and exits 49.
#
# None at all is not a finding about this checkout. It used to leave here with
# 2, which install.sh reads as "the network will reject the node you build",
# and a fresh server has no Python yet.
SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
if ! . "$SCRIPTS_DIR/lib/python.sh" 2>/dev/null; then
    echo "  !!    not compared with the newest release: that needs Python 3"
    exit 0
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
QUIET=0
[ "${1:-}" = "--quiet" ] && QUIET=1

GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'
say()  { [ "$QUIET" = 1 ] || printf '%s\n' "$*"; }
ok()   { say "  ${GRN}ok${OFF}    $*"; }
warn() { say "  ${YLW}!!${OFF}    $*"; }
bad()  { printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$*"; }

# --- what this clone would build ------------------------------------------
MINE="$(grep -oE 'WAM_CLIENT_VERSION[[:space:]]*=[[:space:]]*"[0-9]+\.[0-9]+\.[0-9]+"' \
        "$HERE/scripts/patch_upstream.py" 2>/dev/null \
        | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"

if [ -z "$MINE" ]; then
    warn "could not read WAM_CLIENT_VERSION from scripts/patch_upstream.py"
    exit 0
fi
say "  this checkout builds ${BLD}v${MINE}${OFF}"

# --- what is published ----------------------------------------------------
READ="$("$PY" - "$SCRIPTS_DIR/lib" "$MINE" 2>/dev/null <<'PYEOF'
import re, sys
sys.stdout.reconfigure(newline="\n")          # no \r on Windows
sys.path.insert(0, sys.argv[1])
import releases

mine = releases.key(sys.argv[2])
_, newest = releases.published()
print(newest or "")

# Every release after this checkout whose tag declares a consensus change.
if newest and releases.key(newest) > mine:
    said = releases.tag_messages() or {}
    print(",".join(sorted(
        (tag for tag, message in said.items()
         if re.fullmatch(r"v[\d.]+", tag)
         and mine < releases.key(tag) <= releases.key(newest)
         and re.search(r"^[ \t>*_]*MANDATORY:", message, re.I | re.M)),
        key=releases.key)))
PYEOF
)"

NEWEST_V="$(printf '%s\n' "$READ" | sed -n 1p)"
MANDS="$(printf '%s\n' "$READ" | sed -n 2p)"
NEWEST="v$NEWEST_V"

if [ -z "$NEWEST_V" ]; then
    warn "could not ask wamcoin.org for the newest release -- continuing"
    warn "if this machine has no internet, that is expected"
    exit 0
fi

if [ "$NEWEST_V" = "$MINE" ]; then
    ok "that is the newest published release"
    exit 0
fi

# Newer locally than anything published: a maintainer mid-release. Not a
# problem, and saying nothing about it would be the confusing outcome.
if [ "$(printf '%s\n%s\n' "$MINE" "$NEWEST_V" | sort -V | tail -1)" = "$MINE" ]; then
    ok "newer than the newest published release (v$NEWEST_V) -- building unreleased code"
    exit 0
fi

echo
bad "this checkout is v${MINE}. The newest release is ${NEWEST}."

# The marker is the fast answer, and v0.1.5 changed the rules without one. So
# when no marker is found, the question is put to the files themselves.
DERIVED=""
if [ -z "$MANDS" ]; then
    DERIVED="$("$PY" "$HERE/scripts/consensus_floor.py" \
                 --compare-remote "v${MINE}" "$NEWEST" 2>/dev/null \
               | tr -d '\r' | head -1)"
    if [ "$DERIVED" = "differs" ]; then
        MANDS="derived"
    fi
fi

if [ -n "$MANDS" ]; then
    printf '        %sA consensus rule changed between v%s and %s.%s\n' \
        "$BLD" "$MINE" "$NEWEST" "$OFF"
    printf '        A node built from this checkout will reject every valid block\n'
    printf '        and fork itself off the network -- and nothing will tell it,\n'
    printf '        because the protocol carries blocks and not notices.\n'
    if [ "$MANDS" = "derived" ]; then
        printf '        (No release in between declares it; this was read out of the\n'
        printf '         source at both tags, which is the answer that cannot go stale.)\n'
    else
        printf '        Declared by: %s\n' "$MANDS"
    fi
elif [ "$DERIVED" != "same" ]; then
    printf '        Whether a consensus rule changed in between could not be read,\n'
    printf '        so do not build from it until you know.\n'
else
    printf '        Nothing in between changed a consensus rule, so a node built\n'
    printf '        from it would still follow the chain. It would carry whatever\n'
    printf '        every release since v%s fixed, and someone meeting WAM through\n' "$MINE"
    printf '        it would meet the old faults and think they were ours.\n'
fi

# The address is written out: a clone may have come from a home that is gone.
echo
printf '        %sFix it in one command:%s\n\n' "$BLD" "$OFF"
printf '            git pull --ff-only https://gitlab.com/WAMCoin/wam-coin.git main\n\n'

[ -n "$MANDS" ] && exit 2
exit 1
