#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_wallet_opens.sh -- does the wallet we just built start?
# ===========================================================================
#
#      bash scripts/test/test_wallet_opens.sh path/to/wam-qt [log to keep]
#
#  Linking proves the toolchain. It does not prove the program starts: a Qt
#  build with a plugin missing links perfectly and dies before it draws
#  anything. So this opens the wallet on an empty private chain and waits for
#  "Done loading", which the node behind the window writes when the window,
#  the node and everything between them came up.
#
#  The same test for Windows, Linux and macOS, on the packaged file.
#
#  THE NETWORK IS OFF. -networkactive=0 makes no connection and accepts none,
#  and the log has to say so, or this test fails. It is what lets the file be
#  tested on a machine that is not ours.
#
#  Exit 0 it opened, 1 it did not, 2 there was nothing to open.
# ===========================================================================

set -uo pipefail

QT="${1:-}"
KEEP="${2:-}"
[ -n "$QT" ] || { echo "usage: $0 path/to/wam-qt [log to keep]" >&2; exit 2; }
[ -f "$QT" ] || { echo "there is no wallet at $QT" >&2; exit 2; }

GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'
ok()  { printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; }
bad() { printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$1"; }

printf '\n%sdoes the wallet open?%s\n  %s\n\n' "$BLD" "$OFF" "$QT"

DATA="$(mktemp -d "${TMPDIR:-/tmp}/wamqt.XXXXXX")" || exit 2
LOG="$DATA/regtest/debug.log"
SAID="$DATA/output.txt"
PID=""

finish() {
    if [ -n "$PID" ]; then
        kill "$PID" 2>/dev/null
        for _ in $(seq 1 20); do kill -0 "$PID" 2>/dev/null || break; sleep 0.5; done
        kill -9 "$PID" 2>/dev/null
    fi
    if [ -n "$KEEP" ]; then
        { echo "--- what the program printed"; cat "$SAID" 2>/dev/null
          echo "--- its debug.log";            cat "$LOG"  2>/dev/null; } > "$KEEP"
    fi
    rm -rf "$DATA"
}
trap finish EXIT INT TERM

# -choosedatadir=0, so that a first run does not stop to ask where the chain
# should go, which is a window nobody here will answer.
"$QT" -regtest -datadir="$DATA" -networkactive=0 -listen=0 -dnsseed=0 -fixedseeds=0 \
      -choosedatadir=0 -splash=0 > "$SAID" 2>&1 &
PID=$!

opened=0
for _ in $(seq 1 120); do
    if grep -q "init message: Done loading" "$LOG" 2>/dev/null; then opened=1; break; fi
    kill -0 "$PID" 2>/dev/null || break
    sleep 1
done

if [ "$opened" != "1" ]; then
    bad "the wallet did not finish starting"
    # A program that finds no display plugin says so here and never writes a
    # debug.log, so both are shown.
    { cat "$SAID"; tail -20 "$LOG" 2>/dev/null; } | sed 's/^/          /'
    exit 1
fi
ok "it started, and finished loading"

if grep -q "SetNetworkActive: false" "$LOG"; then
    ok "its network was off the whole time"
else
    bad "the log does not say that its network was off"
    exit 1
fi

printf '\n  %sthe wallet opens%s\n\n' "$GRN" "$OFF"
