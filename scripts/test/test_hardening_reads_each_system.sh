#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_hardening_reads_each_system.sh -- three systems, one question
# ===========================================================================
#
#      bash scripts/test/test_hardening_reads_each_system.sh
#
#  check_binary_hardening.sh read Linux programs only, and a release is three
#  systems. This hands it Windows and macOS headers with one protection
#  switched off at a time, and expects it to notice.
# ===========================================================================

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
. "$ROOT/scripts/lib/python.sh" || exit 2
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
cd "$T" || exit 2

"$PY" - <<'PY'
import struct, zipfile

def windows(name, dll=0x0160, section=b".reloc", cut=None):
    optional = bytearray(240)
    struct.pack_into("<H", optional, 70, dll)
    b = b"MZ" + bytes(58) + struct.pack("<I", 64) + b"PE\0\0"
    b += struct.pack("<HHIIIHH", 0x8664, 1, 0, 0, 0, 240, 0x22) + bytes(optional)
    open(name, "wb").write((b + section.ljust(40, b"\0"))[:cut])

def macos(name, flags):
    open(name, "wb").write(b"\xcf\xfa\xed\xfe" + struct.pack("<6I", 0x100000c, 0, 2, 0, 0, flags) + bytes(4))

windows("whole.exe")
windows("no-nx.exe", dll=0x0060)
windows("fixed.exe", section=b".text")
windows("low.exe", dll=0x0140)
windows("cut.exe", cut=80)
macos("mac", 0x200085)
macos("mac-stack", 0x220085)
macos("mac-fixed", 0x85)
with zipfile.ZipFile("release.zip", "w") as z:
    z.write("no-nx.exe", "wam/bin/wamd.exe")
open("README.md", "w").write("no program\n")
PY

fail=0
case_() {   # what it is about, the file, the exit it wants, words it wants
    local out rc
    out="$(bash "$ROOT/scripts/check_binary_hardening.sh" "$T/$2" 2>&1)"; rc=$?
    if [ "$rc" = "$3" ] && printf '%s' "$out" | grep -qF -- "$4"; then
        printf '  ok    %s\n' "$1"
    else
        printf '  FAIL  %s (exit %s)\n%s\n' "$1" "$rc" "$out"; fail=1
    fi
}
echo
case_ "Windows, everything on"               whole.exe   0 "1 binary/binaries read"
case_ "Windows, data can be run as code"     no-nx.exe   1 "data can be run as code"
case_ "Windows, no relocations"              fixed.exe   0 "always at one address"
case_ "Windows, no high-entropy addresses"   low.exe     0 "always at one address"
case_ "Windows, a file cut short"            cut.exe     2 "could not be read"
case_ "macOS, everything on"                 mac         0 "1 binary/binaries read"
case_ "macOS, an executable stack"           mac-stack   1 "data can be run as code"
case_ "macOS, not position independent"      mac-fixed   0 "always at one address"
case_ "a program inside a .zip"              release.zip 1 "data can be run as code"
case_ "nothing to read"                      README.md   2 "not a pass"
echo
exit "$fail"
