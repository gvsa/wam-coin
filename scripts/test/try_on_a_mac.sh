#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  try_on_a_mac.sh -- do the files we are about to publish work on a Mac?
# ===========================================================================
#
#      bash scripts/test/try_on_a_mac.sh <folder of archives> <folder of tests>
#
#  A release's Mac files are made on Linux, where they cannot be started. A
#  real Mac is asked before anybody signs them. This unpacks the archives as a
#  stranger would, runs the tests build_macos.sh left beside them, and writes
#  all it saw in wam-mac-report.txt, in the folder it was started from.
#
#  IT LEAVES NOTHING BEHIND AND CONNECTS TO NOBODY. Everything happens in one
#  temporary folder that is removed at the end, and the settings the wallet
#  writes for its window are put back as they were. The node and the wallet run
#  on a private chain of their own with the network switched off. It needs an
#  Apple chip, macOS 11 or newer, and neither Homebrew nor Xcode.
#
#  The report ends with the SHA-256 of every archive: a trial says something
#  about the file it was run on and about no other.
#
#  Written for bash 3.2, which is what a Mac ships.
#
#  Exit 0 everything passed, 1 something did not, 2 this is not a Mac with an
#  Apple chip or there was nothing to try.
# ===========================================================================

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../.." && pwd)"
ARCHIVES="${1:-$HERE/archives}"
TESTS="${2:-$HERE/tests}"
REPORT="$PWD/wam-mac-report.txt"

GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'
stop() { printf '\n  %s%s%s\n\n' "$RED" "$*" "$OFF" >&2; exit 2; }

[ "$(uname -s) $(uname -m)" = "Darwin arm64" ] || stop "this needs a Mac with an Apple chip"
ARCHIVES="$(cd "$ARCHIVES" 2>/dev/null && pwd)" || stop "no folder of archives: ${1:-$HERE/archives}"
TESTS="$(cd "$TESTS" 2>/dev/null && pwd)"       || stop "no folder of tests: ${2:-$HERE/tests}"
for part in coin miner qt; do
    set -- "$ARCHIVES"/wam-$part-v*-arm64-apple-darwin.tar.gz
    [ $# -eq 1 ] && [ -f "$1" ] || stop "there has to be one wam-$part archive for arm64-apple-darwin in $ARCHIVES"
done

W="$(mktemp -d "${TMPDIR:-/tmp}/wam-mac.XXXXXX")" || stop "no temporary folder"
LOG="$W/log"; : > "$LOG"
mkdir -p "$W/unpacked" "$W/bin" "$W/tests" "$W/tmp"
export TMPDIR="$W/tmp"                      # every script below asks mktemp

# On a private chain the wallet keeps the size of its window under this name,
# which it shares with Bitcoin Core.
WINDOW=org.bitcoin.Bitcoin-Qt-regtest
defaults read "$WINDOW" >/dev/null 2>&1 && defaults export "$WINDOW" "$W/window" >/dev/null 2>&1
finish() {
    if [ -f "$W/window" ]; then defaults import "$WINDOW" "$W/window"; else defaults delete "$WINDOW"; fi >/dev/null 2>&1
    rm -rf "$W"
}
trap finish EXIT

passed=0; failed=""
# ask "what is asked" command [argument...]
ask() {
    local what="$1" rc; shift
    printf '  ..    %s\r' "$what"
    printf '\n=== %s\n' "$what" >> "$LOG"
    ( cd "$W" && "$@" ) >> "$LOG" 2>&1; rc=$?
    printf -- '--- exit %d\n' "$rc" >> "$LOG"
    if [ "$rc" -eq 0 ]; then
        passed=$((passed + 1)); printf '  %sok%s    %s\n' "$GRN" "$OFF" "$what"
    else
        failed="$failed
          $what (exit $rc)"
        printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$what"
    fi
}

unpack() {
    local a
    for a in "$ARCHIVES"/wam-*-arm64-apple-darwin.tar.gz; do
        tar -xzf "$a" -C "$W/unpacked" || return 1
    done
    find "$W/unpacked" -type f -perm -u+x -name 'wam*' -exec cp {} "$W/bin/" \;
    cp -R "$TESTS/." "$W/tests/" || return 1
    find "$W/tests" -type f -exec chmod +x {} \;
    ls -l "$W/bin" "$W/tests" "$W/tests/miner"
    [ "$(find "$W/bin" -type f | wc -l | tr -d ' ')" = 7 ]
}

# Apple's own answer about the signature, which nothing on Linux can give.
signed() {
    local f bad=0
    for f in "$W"/bin/*; do codesign --verify --strict --verbose=2 "$f" || bad=1; done
    return $bad
}

# The command the note in the archive gives, on files marked the way a browser
# marks a download.
unmark() {
    xattr -w com.apple.quarantine '0081;00000000;Safari;' "$W"/bin/* || return 1
    ( cd "$W" && xattr -d com.apple.quarantine bin/* ) || return 1
    ! xattr "$W"/bin/* | grep -q quarantine
}

says_its_version() {
    local f v bad=0
    v="$(basename "$ARCHIVES"/wam-coin-v*-arm64-apple-darwin.tar.gz)"
    v="${v#wam-coin-}"; v="${v%-arm64-apple-darwin.tar.gz}"
    for f in wamd wam-cli wam-tx wam-util wam-wallet; do
        "$W/bin/$f" -version 2>&1 | head -1 | tee "$W/said"
        grep -q "$v" "$W/said" || { echo "$f does not say $v"; bad=1; }
    done
    # The miner has a number of its own, and says it with its options.
    "$W/bin/wam-miner" --help > "$W/said" 2>&1 || bad=1
    head -3 "$W/said"
    return $bad
}

miner_tests() {
    local t rc bad=0
    for t in "$W"/tests/miner/*; do
        echo "--- $(basename "$t")"
        "$t"; rc=$?
        [ "$rc" -eq 0 ] || { echo "$(basename "$t"): exit $rc"; bad=1; }
    done
    return $bad
}

{
    echo "WAM Coin, the Mac files of a release, tried on a Mac"
    echo
    echo "date    $(date -u '+%Y-%m-%d %H:%M UTC')"
    echo "system  macOS $(sw_vers -productVersion), $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) cores"
} | tee -a "$LOG"
printf '\n%swhat a stranger downloads%s\n' "$BLD" "$OFF"
ask "the archives unpack, and hold seven programs"            unpack
ask "macOS accepts the signature of every program"            signed
ask "the command in RELEASE.txt removes the download mark"    unmark
ask "every program starts, and says which version it is"      says_its_version
printf '\n%sthe rules of the coin%s\n' "$BLD" "$OFF"
ask "RandomX matches its published vectors"                   "$W/tests/randomx-tests"
ask "the consensus tests: supply, treasury, lock, difficulty" "$W/tests/test_bitcoin" --run_test='wam_*'
ask "every other test of the node"                            "$W/tests/test_bitcoin"
printf '\n%sthe miner, the wallet and the node%s\n' "$BLD" "$OFF"
ask "the miner's own tests"                                   miner_tests
ask "the miner matches the vectors and speaks TLS"            bash "$HERE/scripts/check_miner_tls.sh" "$W/bin/wam-miner"
ask "the node accepts a block the miner built"                bash "$HERE/scripts/test/test_platform_check.sh" "$W/bin"
ask "the miner finds two blocks on a private chain"           bash "$HERE/scripts/test/test_platform_solo.sh" "$W/bin"
ask "the wallet opens (a window appears, and closes)"         bash "$HERE/scripts/test/test_wallet_opens.sh" "$W/bin/wam-qt"

{
    echo
    echo "=== the files this was asked of"
    ( cd "$ARCHIVES" && shasum -a 256 wam-*-arm64-apple-darwin.tar.gz )
    echo
    if [ -z "$failed" ]; then echo "ALL $passed PASSED"; else echo "$passed passed. FAILED:$failed"; fi
} | tee -a "$LOG"

# A path under somebody's home carries their login name, and no colour belongs
# in a file.
sed -e "s|$HOME|~|g" -e $'s/\033\\[[0-9;]*m//g' "$LOG" > "$REPORT"
printf '\n  the whole report: %s\n\n' "$REPORT"
[ -z "$failed" ]
