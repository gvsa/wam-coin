#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_ui_session.sh -- --ui waits, starts, and stops without dying
# ===========================================================================
#
#  miner/test/webui_test.cpp asks whether the SERVER is correct. This asks
#  whether the MINER is, which is a different question and not one any unit
#  test can reach: it runs the real binary and drives it the way the page
#  does.
#
#  Four things, each of which was wrong at some point on 9 December 2026
#  while this was being written:
#
#  1. --ui WITH NO ADDRESS MUST WAIT. The first version exited 2 on "no
#     payout address" before it ever opened the page -- the check ran above
#     the --ui branch. A miner that refuses to start until you give it on
#     the command line the thing the page exists to ask you for is not a
#     graphical miner; it is the old one with a dead port.
#
#  2. STOP MUST NOT KILL THE PROCESS. If it did, the page would vanish at
#     the moment it is pressed, and the only way back would be a terminal --
#     which is the thing this whole feature is for not needing.
#
#  3. STOP MUST WORK WHILE THE MINER IS RETRYING. A wrong pool address puts
#     it in a backoff that reaches a minute, and that is exactly when a
#     person reaches for Stop. The server is polled inside the sleep for
#     this reason and for no other.
#
#  4. A REFUSAL MUST NAME THE FIELD. The person who gets it typed the value
#     and is looking at four boxes.
#
#      exit 0  all four hold
#      exit 1  one does not
#      exit 2  the check could not run (no binary, no curl)
# ===========================================================================

set -uo pipefail

ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "  not a checkout"; exit 2; }
cd "$ROOT" || exit 2

MINER=miner/wam-miner
[ -x "$MINER" ] || MINER=miner/wam-miner.exe
[ -x "$MINER" ] || { echo "  no miner built -- run miner/build.sh first"; exit 2; }
command -v curl >/dev/null 2>&1 || { echo "  no curl"; exit 2; }

GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'
pass=0; fail=0
ok()  { pass=$((pass+1)); printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; }
bad() { fail=$((fail+1)); printf '  %sFAIL%s  %s\n          %s\n' "$RED" "$OFF" "$1" "${2:-}"; }

# A port nothing else is on. 0 would be ideal but the page's port has to be
# known to ask it anything, and the miner prints it rather than returning it.
PORT=${WAM_UI_TEST_PORT:-18099}
LOG="$(mktemp)"
PID=""
cleanup() {
    [ -n "$PID" ] && kill "$PID" 2>/dev/null
    wait "$PID" 2>/dev/null
    rm -f "$LOG"
}
trap cleanup EXIT INT TERM

ADDR=WWWEvpC98mfzjRMZHtaRaucMjopqH2viQz
get()  { curl -s --max-time 5 "http://127.0.0.1:$PORT/api/status"; }
post() { curl -s --max-time 5 -X POST -H 'X-WAM-UI: 1' -d "$1" \
              "http://127.0.0.1:$PORT/api/start"; }

printf '\n%s  the miner waits for the page, and outlives it%s\n\n' "$BLD" "$OFF"

# ---- 1. it waits, with no address anywhere ------------------------------
"$MINER" --ui=$PORT > "$LOG" 2>&1 &
PID=$!
for _ in $(seq 1 40); do
    get >/dev/null 2>&1 && break
    sleep 0.25
done

if ! kill -0 "$PID" 2>/dev/null; then
    bad "--ui with no address waits instead of exiting" \
        "the miner exited: $(head -3 "$LOG" | tr '\n' ' ')"
    printf '\n  %s%d passed, %d failed%s\n\n' "$BLD" "$pass" "$fail" "$OFF"
    exit 1
fi
st="$(get)"
if printf '%s' "$st" | grep -q '"running":false'; then
    ok "--ui with no address waits, serving the page, mining nothing"
else
    bad "--ui with no address waits" "status was: ${st:0:120}"
fi
# The miner's own banner says "RandomX CPU miner", so a case-insensitive
# search for the word matches the program merely starting and reports an
# engine that never ran -- written that way first, and caught by running it.
# What is wanted is the Info line, lower-case and padded by its log tag:
# `randomx  full memory (2 GiB dataset)...`. Same mention-for-use fault that
# scripts/check_mentions.py exists to find, made in a test about it.
started_engine() { grep -q 'randomx  ' "$LOG"; }

if started_engine; then
    bad "and builds no dataset while it waits" \
        "the engine was initialised before anybody pressed anything"
else
    ok "and builds no 2 GiB dataset until somebody presses the button"
fi

# ---- 2. every refusal names the field -----------------------------------
while IFS='|' read -r label body want; do
    [ -n "$label" ] || continue
    r="$(post "$body")"
    if printf '%s' "$r" | grep -qi -- "$want"; then
        ok "refused, and says which box: $label"
    else
        bad "refused, and says which box: $label" "answer was: ${r:0:140}"
    fi
done <<PLANTS
an address too short|{"address":"abc","poolUrl":"stratum+tcp://127.0.0.1:3333","threads":1}|address
no address at all|{"address":"","poolUrl":"stratum+tcp://127.0.0.1:3333","threads":1}|wallet address
a scheme we do not speak|{"address":"$ADDR","poolUrl":"gopher://x:70","threads":1}|stratum
a pool with no port|{"address":"$ADDR","poolUrl":"pool.wamcoin.org","threads":1}|port
a worker name with a space|{"address":"$ADDR","poolUrl":"stratum+tcp://127.0.0.1:3333","worker":"my rig","threads":1}|worker name
a newline inside the address|{"address":"$ADDR\\nmining.authorize","poolUrl":"stratum+tcp://127.0.0.1:3333","threads":1}|character
PLANTS

if started_engine; then
    bad "and none of them started anything" "the engine ran during a refusal"
else
    ok "and not one of them started a miner"
fi

# ---- 3. a real start, into a pool that is not there ---------------------
#
# 127.0.0.1:1 refuses instantly, which puts the miner in the retry backoff
# on purpose: that is the state case 4 needs.
r="$(post "{\"address\":\"$ADDR\",\"poolUrl\":\"stratum+tcp://127.0.0.1:1\",\"worker\":\"rig-1\",\"threads\":99}")"
if printf '%s' "$r" | grep -q '"ok":true'; then
    ok "the page's own start is accepted"
else
    bad "the page's own start is accepted" "answer was: ${r:0:140}"
fi

for _ in $(seq 1 60); do
    get 2>/dev/null | grep -q '"running":true' && break
    sleep 0.5
done
st="$(get)"
cores="$(printf '%s' "$st" | sed -n 's/.*"maxThreads":\([0-9]*\).*/\1/p')"
thr="$(printf '%s' "$st" | sed -n 's/.*"threads":\([0-9]*\).*/\1/p')"
if [ -n "$cores" ] && [ "$thr" = "$cores" ]; then
    ok "99 threads asked for became $thr, which is every core this machine has"
else
    bad "a thread count past the ceiling is clamped" "threads=$thr max=$cores"
fi
if printf '%s' "$st" | grep -q "\"worker\":\"rig-1\"" &&
   printf '%s' "$st" | grep -q "\"address\":\"$ADDR\""; then
    ok "the page gets its address and its worker back as two fields, not one"
else
    bad "address and worker come back separately" "status: ${st:0:200}"
fi

# ---- 4. Stop, mid-backoff, and the process lives ------------------------
curl -s --max-time 5 -X POST -H 'X-WAM-UI: 1' -d '{}' \
     "http://127.0.0.1:$PORT/api/stop" >/dev/null 2>&1

stopped=0
for _ in $(seq 1 40); do
    get 2>/dev/null | grep -q '"running":false' && { stopped=1; break; }
    sleep 0.5
done
if [ "$stopped" = "1" ]; then
    ok "Stop is honoured while the miner is in a retry backoff"
else
    bad "Stop is honoured during a backoff" \
        "still running after 20s -- the server is not polled inside the sleep"
fi
if kill -0 "$PID" 2>/dev/null && get >/dev/null 2>&1; then
    ok "and the process is still up, still serving the page"
else
    bad "the process survives Stop" "it exited; the page died with it"
fi

printf '\n'
if [ "$fail" -gt 0 ]; then
    printf '%s%s  %d failed%s\n\n' "$BLD" "$RED" "$fail" "$OFF"
    exit 1
fi
printf '%s%s  %d passed%s\n\n' "$BLD" "$GRN" "$pass" "$OFF"
exit 0
