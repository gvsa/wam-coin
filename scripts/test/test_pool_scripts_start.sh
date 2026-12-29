#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_pool_scripts_start.sh -- every operator script starts against every
#                                config this project ships
# ===========================================================================
#
#      bash scripts/test/test_pool_scripts_start.sh
#
#  WHY THIS EXISTS
#
#  pool/scripts/resolve_lost_payment.js read `config.daemon`. Every config
#  this project ships -- example, mainnet, testnet -- writes `daemons`. So
#  the value was undefined, the Daemon constructor threw "at least one daemon
#  must be configured", and the script exited 2 before doing anything at all.
#
#  It is the script an operator reaches for when a payment has already gone
#  wrong, so the only person who would ever discover this is somebody
#  holding a broken payment journal at three in the morning. Reported by
#  mpit on 26 November 2026.
#
#  scripts/check_pool_config_keys.py refuses the SHAPE -- a key the code
#  reads under a name no config writes. This is the other half: actually
#  start each script, against each shipped config, and require that it gets
#  past its own configuration before it fails at anything else.
#
#  AND IT WAS PROMISED BEFORE IT WAS WRITTEN
#
#  The commit that fixed resolve_lost_payment.js wrote, in that file, that
#  "scripts/test/test_pool_scripts_start.sh runs every operator script in
#  this directory once against a shipped config". That file did not exist.
#  The sweep caught the dangling reference two days later, which is two days
#  of a comment describing a test nobody had written. It exists now.
#
#  WHAT COUNTS AS FAILURE, AND WHAT DOES NOT
#
#  Not: a refused connection. There is no redis and no daemon here, and a
#  script that says so has already read its config correctly -- that is the
#  proof this test is looking for.
#
#  Yes: anything that says the configuration itself was wrong. An undefined
#  read, a missing required field, a TypeError in a constructor. Those are
#  the shape of the defect, in every spelling node produces for it.
# ===========================================================================
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../.." && pwd)"
cd "$HERE" || exit 2

RED=$'\033[31m'; GRN=$'\033[32m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'

command -v node >/dev/null 2>&1 || {
    printf '\n  %s!!%s    node is not installed, so nothing was checked\n\n' \
           "$YLW" "$OFF"; exit 2; }

# PYTHON IS PROBED, NOT NAMED -- AND ITS ABSENCE IS NOT A FINDING.
#
# The config each script is started against is derived here by a short python
# program, and this file called `python3` by name. On this project's Windows
# laptop `python3` resolves to the Microsoft Store stub in WindowsApps, which
# is on PATH, answers `command -v`, and runs nothing. So the derivation
# produced no file and this test printed
#
#     FAIL  could not derive a config from pool/config.example.json
#
# three times, for all three configs, in the sweep of 2026-12-04 -- about a
# repository where nothing was wrong. A check that reports a finding when it
# could not run is the fault this project has paid for twice in the channels:
# the release DOES NOT VERIFY alarms of 3 October, and two panel rows reading
# FAILING over a slow ssh on 4 November.
#
# The probe is the one in scripts/wam-facts.sh, and it is a probe rather than
# a name for exactly this reason: it asks each candidate to import sys, which
# the stub cannot do.
PY=""
for _c in python3 python py; do
    if command -v "$_c" >/dev/null 2>&1 \
       && "$_c" -c 'import sys' >/dev/null 2>&1; then PY="$_c"; break; fi
done
[ -n "$PY" ] || {
    printf '\n  %s!!%s    no working python was found, so nothing was checked\n\n' \
           "$YLW" "$OFF"; exit 2; }

# EVERY SCRIPT IN THE DIRECTORY, AND EVERY CONFIG THE PROJECT SHIPS.
#
# Neither is a list kept in this file. A list here is a list that falls
# behind the directory, which is the fault this whole file exists because of:
# the defect lived in the one script nothing ran.
mapfile -t SCRIPTS < <(ls pool/scripts/*.js 2>/dev/null | sort)
mapfile -t CONFIGS < <(ls pool/config.example.json pool/config.mainnet.json \
                          pool/config.testnet.json 2>/dev/null | sort)

printf '\n%severy operator script starts against every shipped config%s\n\n' \
       "$BLD" "$OFF"

if [ "${#SCRIPTS[@]}" -eq 0 ]; then
    printf '  %sFAIL%s  pool/scripts holds no .js at all -- this proves nothing\n\n' \
           "$RED" "$OFF"; exit 1
fi
if [ "${#CONFIGS[@]}" -eq 0 ]; then
    printf '  %sFAIL%s  this project ships no pool config -- this proves nothing\n\n' \
           "$RED" "$OFF"; exit 1
fi

# wam:quote-begin
# The spellings node uses for "your configuration is wrong". Marked as a
# quotation so that scripts/check_mentions.py does not read this list as the
# very text it is looking for -- which is the rule this repository has for
# exactly this situation.
CONFIG_FAULTS='at least one daemon must be configured
Cannot read properties of undefined
Cannot read property
is not iterable
is not a function
undefined is not an object
Required config
missing required'
# wam:quote-end

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# THE SCRIPT HAS TO REACH THE LINE BEFORE THE LINE CAN BE TESTED.
#
# The first version of this file ran each script against the shipped config
# as it stands, and PASSED with the defect deliberately planted back in.
# resolve_lost_payment.js checks whether the payment journal exists and
# exits 0 with "nothing to resolve" when it does not -- forty lines before
# it builds the Daemon. So the test never reached the broken construction,
# and a test that cannot fail is the thing this repository spent today
# writing a guard about.
#
# Each run therefore gets its own copy of the shipped config with the
# journal pointed at a file that exists, and redis pointed at a port where
# nothing is listening. Everything the script does after reading its config
# then fails -- which is the point. What must not happen is a failure
# BEFORE that.
: > "$WORK/journal.log"

failed=0; checked=0
for s in "${SCRIPTS[@]}"; do
    for c in "${CONFIGS[@]}"; do
        checked=$((checked + 1))
        tag="$(basename "$s" .js).$(basename "$c" .json)"
        log="$WORK/$tag.log"
        cfg="$WORK/$tag.json"

        CFG_IN="$c" CFG_OUT="$cfg" JOURNAL="$WORK/journal.log" "$PY" - <<'PY'
import json, os
blob = json.load(open(os.environ["CFG_IN"], encoding="utf-8"))
blob["paymentJournal"] = os.environ["JOURNAL"]
blob.setdefault("redis", {})
blob["redis"]["host"] = "127.0.0.1"
blob["redis"]["port"] = 6
json.dump(blob, open(os.environ["CFG_OUT"], "w", encoding="utf-8"), indent=2)
PY
        [ -f "$cfg" ] || { printf '  %sFAIL%s  could not derive a config from %s\n' \
                           "$RED" "$OFF" "$c"; failed=$((failed+1)); continue; }

        # --dry-run because these scripts move money when they are not asked
        # not to. The timeout is short on purpose: the construction under
        # test runs within a second of start, so a run still alive at ten
        # seconds has already passed it.
        timeout 10 node "$s" --config "$cfg" --dry-run >"$log" 2>&1
        rc=$?

        hit=""
        while IFS= read -r needle; do
            [ -z "$needle" ] && continue
            if grep -qF -- "$needle" "$log"; then hit="$needle"; break; fi
        done <<< "$CONFIG_FAULTS"

        name="$(basename "$s")  against  $(basename "$c")"
        if [ -n "$hit" ]; then
            printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$name"
            printf '          it never got past its own configuration: %s\n' "$hit"
            printf '          %s\n' "$(grep -m1 -F -- "$hit" "$log" | cut -c1-110)"
            failed=$((failed + 1))
        elif [ "$rc" = 124 ]; then
            printf '  %sok%s    %s %s(ran until the timeout, so the config was read)%s\n' \
                   "$GRN" "$OFF" "$name" "$YLW" "$OFF"
        else
            printf '  %sok%s    %s %s(exit %s, past its config)%s\n' \
                   "$GRN" "$OFF" "$name" "$YLW" "$rc" "$OFF"
        fi
    done
done

echo
if [ "$failed" -gt 0 ]; then
    printf '  %s%d of %d start(s) died on the configuration itself%s\n\n' \
           "$RED" "$failed" "$checked" "$OFF"
    exit 1
fi
printf '  %s%sall %d start(s) read their config and got past it%s\n\n' \
       "$GRN" "$BLD" "$checked" "$OFF"
