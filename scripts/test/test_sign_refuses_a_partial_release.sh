#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_sign_refuses_a_partial_release.sh -- three platforms, or no signature
# ===========================================================================
#
#      bash scripts/test/test_sign_refuses_a_partial_release.sh
#
#  It runs sign_release.sh on throwaway files and points it at an empty folder
#  instead of a USB stick, so no key is read and nothing can be signed. What is
#  tested is where it stops: a list that lacks a platform, or a file that names
#  whoever built it, is refused before the key is asked for (exit 1), and a
#  whole and clean one gets as far as asking (exit 2).
# ===========================================================================

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
. "$ROOT/scripts/lib/python.sh" || exit 2

GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'
pass=0; fail=0
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
: > "$T/empty"
release_files() { "$PY" "$ROOT/scripts/lib/components.py" "$1" "$T/empty" | tr -d '\r'; }
V="v$(sed -n 's/^WAM_CLIENT_VERSION *= *"\([0-9.]*\)".*/\1/p' "$ROOT/scripts/patch_upstream.py" | head -1)"

printf '\n%sa release without one of its platforms is not signed%s\n\n' "$BLD" "$OFF"

INSIDE="a program"
archives() {   # one small archive for each name on stdin, in the folder given
    "$PY" -c 'import io, sys, tarfile, zipfile
body = sys.argv[2].encode()
for name in sys.stdin.read().split():
    if name.endswith(".zip"):
        zipfile.ZipFile(f"{sys.argv[1]}/{name}", "w").writestr("program", body)
    else:
        with tarfile.open(f"{sys.argv[1]}/{name}", "w:gz") as t:
            m = tarfile.TarInfo("program"); m.size = len(body)
            t.addfile(m, io.BytesIO(body))' "$1" "$INSIDE"
}

# case_ "what" "files to leave out (grep -E)" WAM_SIGN_WITHOUT  expected-exit  expected-words
case_() {
    local dir="$T/case" out rc
    rm -rf "$dir"; mkdir -p "$dir" "$T/no-usb"
    release_files "$V" | grep -vE -- "$2" | archives "$dir"
    ( cd "$dir" && sha256sum wam-* > SHA256SUMS )
    out="$(WAM_SIGN_WITHOUT="$3" bash "$ROOT/scripts/sign_release.sh" "$dir" "$T/no-usb" 2>&1)"; rc=$?
    if [ "$rc" = "$4" ] && printf '%s' "$out" | grep -qF -- "$5"; then
        printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; pass=$((pass + 1))
    else
        printf '  %sFAIL%s  %s (exit %s)\n' "$RED" "$OFF" "$1" "$rc"; fail=$((fail + 1))
        printf '%s\n' "$out" | tail -8 | sed 's/^/          /'
    fi
    [ -e "$dir/SHA256SUMS.asc" ] && { echo "  a signature was written"; fail=$((fail + 1)); }
}

case_ "all nine files: it goes on to ask for the key"  '^$'            ""       2 "the key is not at"
case_ "no macOS: refused, and the files are named"     'apple-darwin'  ""       1 "wam-coin-$V-arm64-apple-darwin.tar.gz"
case_ "no Windows: refused"                            'mingw32'       ""       1 "wam-coin-$V-x86_64-w64-mingw32.zip"
case_ "no Linux: refused"                              'linux-gnu'     ""       1 "wam-coin-$V-x86_64-linux-gnu.tar.gz"
case_ "one wallet missing: refused"                    'wam-qt.*mingw' ""       1 "wam-qt-$V-x86_64-w64-mingw32.zip"
case_ "no macOS, and it was asked for by name"         'apple-darwin'  macos    2 "signing without macos"
case_ "no macOS, and another platform was named"       'apple-darwin'  windows  1 "wam-qt-$V-arm64-apple-darwin.tar.gz"
case_ "a platform that does not exist"                 '^$'            beos     2 "is linux, windows or macos"
INSIDE="built in /home/alice/wam"
case_ "a file that names whoever built it"             '^$'            ""       1 "names the person who built it"
INSIDE="a program"

# And nothing else signs. The scripts that build and pack a release run on
# machines whose keyrings nobody looked into, and a list of one platform's
# files with a good signature on it passes for a release.
. "$ROOT/scripts/lib/quoted.sh"
others="$(cd "$ROOT" && git ls-files scripts .github install.sh \
          | grep -vE '^scripts/(sign_[a-z]+|backup_signing_key)\.sh$|^scripts/test/' \
          | while IFS= read -r f; do
                [ -f "$f" ] && grep_unquoted -qE -e '--(detach-|clear-?)sign|--local-user' "$f" && printf '%s ' "$f"
            done)"
if [ -z "$others" ]; then
    printf '  %sok%s    only the sign_ scripts sign\n' "$GRN" "$OFF"; pass=$((pass + 1))
else
    printf '  %sFAIL%s  this signs too: %s\n' "$RED" "$OFF" "$others"; fail=$((fail + 1))
fi

echo
if [ "$fail" -gt 0 ]; then
    printf '  %s%d of %d failed%s\n\n' "$RED" "$fail" "$((pass + fail))" "$OFF"; exit 1
fi
printf '  %s%d passed: three platforms, or it is not signed%s\n\n' "$GRN" "$pass" "$OFF"
