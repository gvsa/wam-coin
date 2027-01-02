#!/bin/bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_release_note.sh -- every note in every archive, checked here
# ===========================================================================
#
#      bash scripts/test/test_release_note.sh
#
#  scripts/release_note.sh writes the note inside each archive. It needs no
#  binaries, no archive and no runner -- a platform and a version -- so all of
#  them can be read in a second, before anything is built.
#
#  It has been wrong in ways nobody saw until an archive was opened: empty on
#  a Mac; telling Mac owners their files were made somewhere they were not; and
#  still sending people to a test network months after the real one opened.
#  Each of those is a line below.
# ===========================================================================

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../.." && pwd)"
NOTE="$HERE/scripts/release_note.sh"

GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'
pass=0; fail=0
ok()  { printf '  %sok%s    %s\n' "$GRN" "$OFF" "$*"; pass=$((pass+1)); }
bad() { printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$*"; fail=$((fail+1)); }

# has/hasnt LABEL PATTERN -- is it in $out, and is the answer the right one?
has()   { if printf '%s' "$out" | grep -qE -- "$2"; then ok "$1"; else bad "$1"; fi; }
hasnt() { if printf '%s' "$out" | grep -qE -- "$2"; then bad "$1"; else ok "$1"; fi; }

printf '\n%severy archive gets a note that is true of it%s\n' "$BLD" "$OFF"

[ -f "$NOTE" ] || { bad "$NOTE is missing -- nothing was checked"; echo; exit 2; }

V=v9.9.9

for plat in linux linux-arm64 windows macos-arm64 macos-x86_64; do
    case "$plat" in
        linux)        T=x86_64-linux-gnu;    X=tar.gz; S=Linux ;;
        linux-arm64)  T=aarch64-linux-gnu;   X=tar.gz; S=Linux ;;
        windows)      T=x86_64-w64-mingw32;  X=zip;    S=Windows ;;
        macos-arm64)  T=arm64-apple-darwin;  X=tar.gz; S=macOS ;;
        macos-x86_64) T=x86_64-apple-darwin; X=tar.gz; S=macOS ;;
    esac
    for part in node wallet; do
        w="$plat/$part"
        if ! out="$(bash "$NOTE" --platform "$plat" --version "$V" --part "$part" 2>&1)"; then
            bad "$w: the script exited non-zero"; continue
        fi
        n=$(printf '%s' "$out" | wc -c | tr -d ' ')
        if [ "$n" -lt 1500 ]; then
            bad "$w: $n bytes, which is not a release note"; continue
        fi
        has "$w: names $V and $T"             "$V -- $T"
        has "$w: carries the fingerprint"     "4BD4 A8D3 AFD4 3F5C BCB5  00E2 3798 462F E00A DBA4"
        has "$w: fetches the signature"       "downloads/$V/SHA256SUMS\.asc"
        has "$w: says what is NOT claimed"    "What is NOT claimed"
        has "$w: says where it was checked"   "On $S, before these files were signed"

        # What stopped being true, and must not come back.
        hasnt "$w: sends nobody to a test network"  "testnet|test network|TESTNET"
        hasnt "$w: asks for no package"             "apt-get|apt install|dnf |pacman"
        # A release is not run against the live chain on a hosted machine.
        hasnt "$w: claims no sync of the live chain" "synced|live test chain|peer-to-peer"
        # An empty pair of brackets or a doubled gap is a command that ran in
        # the middle of a sentence and left a hole where it stood.
        hasnt "$w: no hole left by a command"        "--  exits|which  never|\\\$[A-Z(]"

        if [ "$plat" = "windows" ]; then
            has   "$w: gives the PowerShell checker"  "verify_release\.ps1"
        else
            has   "$w: gives the shell checker"       "verify_release\.sh"
        fi
        case "$plat" in
            linux-arm64|windows|macos-arm64)
                has   "$w: says cross-compiled"         "Cross-compiled on Linux"
                has   "$w: and where it was then run"   "then run on" ;;
            *)  hasnt "$w: does not say cross-compiled" "Cross-compiled on Linux" ;;
        esac
        if [ "$S" = "macOS" ]; then
            has   "$w: tells a Mac owner how to open it" "xattr -d com\.apple\.quarantine"
            has   "$w: says nobody here owns a Mac"      "nobody on this project owns a Mac"
        else
            hasnt "$w: no Mac advice"                    "xattr|owns a Mac"
        fi
        if [ "$w" = "windows/node" ]; then
            has   "$w: carries the antivirus warning" "YOUR ANTIVIRUS"
        else
            hasnt "$w: no antivirus warning"          "YOUR ANTIVIRUS"
        fi
    done

    # The wallet and the miner are separate files, so the node's note has to
    # name them, right down to the extension, because a reader will type it.
    out="$(bash "$NOTE" --platform "$plat" --version "$V" --with-gui)"
    has "$plat: names the wallet's file"  "wam-qt-$V-$T\.$X"
    has "$plat: names the miner's file"   "wam-miner-$V-$T\.$X"
    # And a wallet that was not built is not offered.
    out="$(bash "$NOTE" --platform "$plat" --version "$V")"
    hasnt "$plat: offers no wallet when none was built" "wam-qt"
done

# Refused, not guessed at.
for args in "--platform freebsd" "--platform linux --part pool"; do
    # shellcheck disable=SC2086
    if bash "$NOTE" --version "$V" $args >/dev/null 2>&1; then
        bad "'$args' produced a note instead of an error"
    else
        ok "'$args' is refused"
    fi
done

# Both packaging scripts take the note from here and write none of their own.
for s in package_release.sh package_platform.sh; do
    if grep -q "release_note.sh" "$HERE/scripts/$s" \
       && ! grep -qE 'cat > .*(RELEASE|README)\.txt' "$HERE/scripts/$s"; then
        ok "$s writes no note of its own"
    else
        bad "$s writes a note of its own"
    fi
done

echo
if [ "$fail" -gt 0 ]; then
    printf ' %s%d of %d checks failed%s\n\n' "$RED" "$fail" "$((pass+fail))" "$OFF"
    exit 1
fi
printf ' %s%s%d checks on every note, none of them needing its platform%s\n\n' \
    "$GRN" "$BLD" "$pass" "$OFF"
