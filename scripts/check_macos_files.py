#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_macos_files.py -- would each of these files start on a stranger's Mac?
# ===========================================================================
#
#      python3 scripts/check_macos_files.py out/macos-arm64
#      python3 scripts/check_macos_files.py wam-miner-v0.1.18-arm64-apple-darwin.tar.gz
#
#  Three things decide it, and all three are written in the file, so this
#  answers on any system. A release is made on Linux, where the file itself
#  cannot be started.
#
#  THE OLDEST macOS IT ASKS FOR. A compiler that is not told takes the version
#  of the machine it runs on, or of the SDK beside it. The number may not be
#  above the one scripts/release_note.sh promises.
#
#  ITS SIGNATURE. Apple Silicon runs no program without one, and kills a
#  program whose bytes are not the ones that were signed. The linker writes
#  it, and every tool that changes the file afterwards has to write it again.
#  This signature names nobody and promises nothing about who made the file:
#  that is what SHA256SUMS.asc is for.
#
#  THE LIBRARIES IT ASKS FOR. Only what every Mac has: /usr/lib and
#  /System/Library. A path under /opt/homebrew is on the builder's Mac alone.
#
#  Exit 0 every file starts, 1 one would not, 2 it could not look: nothing to
#  read, or a file that does not say.
# ===========================================================================

import hashlib
import pathlib
import re
import struct
import sys
import tarfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
GRN, RED, YLW, BLD, OFF = "\033[32m", "\033[31m", "\033[33m", "\033[1m", "\033[0m"

MAGIC_64 = 0xFEEDFACF           # little-endian, 64-bit: every Mac since 2012
ARM64 = 0x0100000C

LC_CODE_SIGNATURE = 0x1D
LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
LC_LIBRARY = {0x0C, 0x20, 0x80000018, 0x8000001F, 0x80000023}

# <kern/cs_blobs.h>, big-endian, unlike the rest of the file.
SIGNATURE = 0xFADE0CC0
CODE_DIRECTORY = 0xFADE0C02
SHA256 = 2

ON_EVERY_MAC = ("/usr/lib/", "/System/Library/")


def promised():
    """The macOS our own note names, so the promise and the check are one."""
    text = (ROOT / "scripts" / "release_note.sh").read_text(encoding="utf-8")
    found = {int(m) for m in re.findall(r"macOS (\d+) or newer", text)}
    return (found.pop(), 0) if len(found) == 1 else None


def unsigned(data, at, size):
    """Why the signature at `at` does not cover this file, or None when it does."""
    if at + size > len(data) or size < 20:
        return "its signature is cut short"
    magic, _, count = struct.unpack_from(">III", data, at)
    if magic != SIGNATURE:
        return "there is no signature where it says one is"
    for i in range(count):
        kind, where = struct.unpack_from(">II", data, at + 12 + 8 * i)
        if kind == 0:
            break
    else:
        return "its signature lists no code"

    d = at + where
    (magic, _, _, _, hashes, _, _, pages, covered, length, how, _, shift) = \
        struct.unpack_from(">9I4B", data, d)
    if magic != CODE_DIRECTORY or how != SHA256 or length != 32:
        return "its signature is of a kind this cannot check"
    if covered != at:
        return f"its signature covers {covered} bytes and the program has {at}"
    step = 1 << shift
    if pages != (covered + step - 1) // step:
        return "its signature does not have one entry for every page"
    for n in range(pages):
        page = data[n * step:min((n + 1) * step, covered)]
        entry = d + hashes + 32 * n
        if hashlib.sha256(page).digest() != data[entry:entry + 32]:
            return f"page {n} of {pages} is not the one that was signed"
    return None


def look(data):
    """(oldest macOS or None, what is wrong with it), or None if not a Mac program."""
    if len(data) < 32:
        return None
    magic, cpu, _, _, count = struct.unpack_from("<5I", data)
    if magic != MAGIC_64:
        return None

    floor, signed, wrong, at = None, False, [], 32
    for _ in range(count):
        if at + 16 > len(data):
            return None, ["it is cut short"]
        cmd, size = struct.unpack_from("<II", data, at)
        if size < 8:
            return None, ["it is cut short"]
        if cmd in (LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX):
            v = struct.unpack_from("<I", data, at + (12 if cmd == LC_BUILD_VERSION else 8))[0]
            floor = (v >> 16, (v >> 8) & 255)
        elif cmd == LC_CODE_SIGNATURE:
            signed = True
            why = unsigned(data, *struct.unpack_from("<II", data, at + 8))
            if why:
                wrong.append(why)
        elif cmd in LC_LIBRARY:
            name = data[at + struct.unpack_from("<I", data, at + 8)[0]:at + size]
            name = name.split(b"\0")[0].decode("utf-8", "replace")
            if not name.startswith(ON_EVERY_MAC):
                wrong.append(f"it asks for {name}, which a stranger does not have")
        at += size
    if cpu == ARM64 and not signed:
        wrong.append("it is not signed, and Apple Silicon starts nothing without that")
    return floor, wrong


def files(arg):
    """Every (name, bytes) under a file, a folder or an archive."""
    p = pathlib.Path(arg)
    if p.is_dir():
        for f in sorted(p.rglob("*")):
            if f.is_file():
                yield from files(f)
    elif p.name.endswith((".tar.gz", ".tgz")):
        with tarfile.open(p) as tar:
            for m in tar:
                if m.isfile():
                    yield pathlib.PurePosixPath(m.name).name, tar.extractfile(m).read()
    elif p.is_file():
        yield p.name, p.read_bytes()


def main():
    if len(sys.argv) < 2:
        print("usage: check_macos_files.py FILE|FOLDER|ARCHIVE.tar.gz [...]")
        return 2
    print(f"\n{BLD}would these files start on a stranger's Mac?{OFF}")
    limit = promised()
    if limit is None:
        print(f"  {YLW}??{OFF}    scripts/release_note.sh does not name one macOS version")
        return 2

    seen, refused, silent = 0, 0, 0
    for arg in sys.argv[1:]:
        if not pathlib.Path(arg).exists():
            print(f"  {YLW}??{OFF}    {arg} is not here")
            silent += 1
            continue
        for name, data in files(arg):
            answer = look(data)
            if answer is None:
                continue
            seen += 1
            floor, wrong = answer
            if floor and floor > limit:
                wrong.append(f"it asks for macOS {floor[0]}.{floor[1]}, and we promise {limit[0]}")
            if wrong:
                refused += 1
                for why in wrong:
                    print(f"  {RED}FAIL{OFF}  {name:16} {why}")
            elif floor is None:
                silent += 1
                print(f"  {YLW}??{OFF}    {name:16} does not say which macOS it asks for")
            else:
                print(f"  {GRN}ok{OFF}    {name:16} macOS {floor[0]}.{floor[1]}, its signature covers it")
    print()
    if refused:
        print(f"  {RED}{BLD}{refused} of {seen} would not start.{OFF}\n")
        return 1
    if silent or not seen:
        print(f"  {seen} Mac program(s) read, {silent} without an answer. Nothing is proved.\n")
        return 2
    print(f"  {GRN}{BLD}nothing in these {seen} would stop them on macOS {limit[0]}.{limit[1]}{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
