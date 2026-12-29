#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""What a Windows or a macOS program asks its system for, read from its header.

    python3 scripts/lib/exe_flags.py FILE

Prints two words, in the vocabulary check_binary_hardening.sh uses for Linux:

    RW or RWE   whether data may be run as code. RWE is a Windows file without
                NX_COMPAT, or a Mac one with MH_ALLOW_STACK_EXECUTION.
    yes or no   whether it can load at a different address every time. On
                Windows that takes DYNAMIC_BASE, HIGH_ENTROPY_VA and the
                relocations both need; on a Mac, MH_PIE.

Exit 2 when the file is neither, or is cut short.
"""

import struct
import sys


def windows(b):
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    if b[pe:pe + 4] != b"PE\0\0":
        return None
    sections, optional, file_flags = struct.unpack_from("<H12xHH", b, pe + 6)
    dll_flags = struct.unpack_from("<H", b, pe + 24 + 70)[0]
    table = pe + 24 + optional
    names = [b[table + 40 * i:table + 40 * i + 8].rstrip(b"\0") for i in range(sections)]
    moves = b".reloc" in names and not file_flags & 0x0001
    return bool(dll_flags & 0x0100), moves and dll_flags & 0x0060 == 0x0060


def macos(b):
    flags = struct.unpack_from("<I", b, 24)[0]
    return not flags & 0x20000, bool(flags & 0x200000)


def main():
    with open(sys.argv[1], "rb") as f:
        head = f.read(65536)
    try:
        answer = (windows(head) if head[:2] == b"MZ"
                  else macos(head) if head[:4] == b"\xcf\xfa\xed\xfe" else None)
    except struct.error:
        answer = None
    if answer is None:
        return 2
    print("RW" if answer[0] else "RWE", "yes" if answer[1] else "no")
    return 0


if __name__ == "__main__":
    sys.exit(main())
