#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_checkout_check.sh -- what a clone is told about its own age
# ===========================================================================
#
#      bash scripts/test/test_checkout_check.sh
#
#  install.sh asks check_checkout_current.sh before it builds, and stops on
#  what it is told. Each answer is tried here with a library that says what
#  the case needs, so nothing is asked of the network.
# ===========================================================================

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'
pass=0; fail=0
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT

mkdir -p "$T/scripts/lib"
cp "$ROOT"/scripts/check_checkout_current.sh "$ROOT"/scripts/consensus_floor.py "$T/scripts/"
cp "$ROOT"/scripts/lib/{python.sh,releases.py,cpp_text.py} "$T/scripts/lib/"
printf 'WAM_CLIENT_VERSION = "0.1.16"\n' > "$T/scripts/patch_upstream.py"

# The library, with its three questions answered from the environment.
cat >> "$T/scripts/lib/releases.py" <<'PY'

import os as _os

def published(timeout=25, base=DOWNLOADS):
    newest = _os.environ["FAKE_NEWEST"]
    if newest == "down":
        raise OSError("no network")
    return {newest: {}}, newest

def tag_messages(timeout=25):
    if _os.environ["FAKE_TAGS"] == "down":
        return None
    mandatory = _os.environ["FAKE_TAGS"].split()
    return {t: ("a release\n\nMANDATORY: the rule moved\n" if t in mandatory
                else "a release\n\nnothing MANDATORY: here\n")
            for t in ("v0.1.15", "v0.1.16", "v0.1.17", "v0.1.18", "v0.1.19")}

def file_at(tag, path, timeout=25):
    how = _os.environ["FAKE_FILES"]
    if how == "down":
        return None
    percent = 6 if how == "differ" and tag == "v0.1.18" else 5
    return ("class CMainParams {\nCMainParams() {\n    nDefaultPort = 9555;\n}\n};\n" if path.endswith(".cpp")
            else "static constexpr int64_t WAM_DEVFEE_PERCENT = %d;\n" % percent)
PY

# case_ "what" newest "mandatory tags" same|differ|down  exit  "words" ["words it must not say"]
case_() {
    local out rc
    out="$(FAKE_NEWEST="$2" FAKE_TAGS="$3" FAKE_FILES="$4" \
           bash "$T/scripts/check_checkout_current.sh" 2>&1)"; rc=$?
    if [ "$rc" = "$5" ] && printf '%s' "$out" | grep -qF -- "$6" \
       && { [ -z "${7:-}" ] || ! printf '%s' "$out" | grep -qF -- "$7"; }; then
        printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; pass=$((pass + 1))
    else
        printf '  %sFAIL%s  %s (exit %s, wanted %s)\n' "$RED" "$OFF" "$1" "$rc" "$5"
        printf '%s\n' "$out" | sed 's/^/          /'; fail=$((fail + 1))
    fi
}

printf '\n%swhat a clone is told about its own age%s\n\n' "$BLD" "$OFF"
case_ "it is the newest"                          0.1.16 ""        same   0 "that is the newest published release"
case_ "it is newer than anything published"       0.1.15 ""        same   0 "newer than the newest published release"
case_ "behind, and no rule changed"               0.1.18 ""        same   1 "Nothing in between changed a consensus rule"
case_ "behind a release that declares a change"   0.1.18 "v0.1.17" same   2 "Declared by: v0.1.17"
case_ "a change older than this clone is not one" 0.1.18 "v0.1.15 v0.1.16" same 1 "Nothing in between changed"
case_ "nor one that is not published yet"         0.1.18 "v0.1.19" same   1 "Nothing in between changed"
case_ "a change nobody declared"                  0.1.18 ""        differ 2 "read out of the"
case_ "the tags do not answer, the files do"      0.1.18 "down"    differ 2 "read out of the"
case_ "neither answers: it does not guess"        0.1.18 "down"    down   1 "could not be read" "Nothing in between"
case_ "no network"                                down   ""        same   0 "could not ask wamcoin.org"
case_ "the way out works from a dead origin"      0.1.18 ""        same   1 "https://gitlab.com/WAMCoin/wam-coin.git main"

# A fresh server has no Python. That says nothing about the clone.
mkdir -p "$T/bin"
for tool in bash dirname grep head cat; do ln -s "$(command -v "$tool")" "$T/bin/$tool" 2>/dev/null \
    || cp "$(command -v "$tool")" "$T/bin/$tool"; done
out="$(PATH="$T/bin" "$BASH" "$T/scripts/check_checkout_current.sh" 2>&1)"; rc=$?
if [ "$rc" = 0 ] && printf '%s' "$out" | grep -qF "needs Python 3"; then
    printf '  %sok%s    no Python: it says so and does not accuse the clone\n' "$GRN" "$OFF"; pass=$((pass + 1))
else
    printf '  %sFAIL%s  no Python (exit %s): %s\n' "$RED" "$OFF" "$rc" "$out"; fail=$((fail + 1))
fi

echo
if [ "$fail" -gt 0 ]; then
    printf '  %s%d of %d failed%s\n\n' "$RED" "$fail" "$((pass + fail))" "$OFF"; exit 1
fi
printf '  %s%d passed%s\n\n' "$GRN" "$pass" "$OFF"
