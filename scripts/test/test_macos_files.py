#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""check_macos_files.py refuses what a Mac would refuse, and nothing else.

A small Mac program is written here byte by byte, signed the way a linker signs
one, and then spoiled one thing at a time. No Mac and no compiler is needed.
"""

import hashlib
import io
import pathlib
import struct
import subprocess
import sys
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHECK = ROOT / "scripts" / "check_macos_files.py"
SYSTEM = "/usr/lib/libSystem.B.dylib"
ARM64, INTEL = 0x0100000C, 0x01000007


def program(floor=(11, 0), library=SYSTEM, signed=True, cpu=ARM64, says=True, page=12, short=0):
    """The bytes of one Mach-O program. `short` leaves that many off the signed length."""
    commands = []
    if says:
        commands.append(struct.pack("<6I", 0x32, 24, 1, floor[0] << 16 | floor[1] << 8, 14 << 16, 0))
    name = library.encode() + b"\0"
    name += b"\0" * (-len(name) % 8)
    commands.append(struct.pack("<6I", 0x0C, 24 + len(name), 24, 2, 0, 0) + name)
    end = 9000                                  # three pages of 4 KiB, the last not full
    code = end - short
    pages = (code + (1 << page) - 1) >> page
    directory = 88
    blob = 20 + directory + 32 * pages
    if signed:
        commands.append(struct.pack("<4I", 0x1D, 16, end, blob))
    head = struct.pack("<8I", 0xFEEDFACF, cpu, 0, 2, len(commands), sum(map(len, commands)), 0x200085, 0)
    body = head + b"".join(commands)
    body += bytes(i * 7 & 255 for i in range(end - len(body)))
    if not signed:
        return body
    out = struct.pack(">5I", 0xFADE0CC0, blob, 1, 0, 20)
    out += struct.pack(">9I4B", 0xFADE0C02, directory + 32 * pages, 0x20400, 0x20002,
                       directory, directory, 0, pages, code, 32, 2, 0, page)
    out += b"\0" * (directory - 40)
    for n in range(pages):
        out += hashlib.sha256(body[n << page:min((n + 1) << page, code)]).digest()
    return body + out


def spoil(data, at):
    out = bytearray(data)
    out[at] ^= 1
    return bytes(out)


def ask(files, packed=False):
    """(exit code, what it said) for a folder, or an archive, of these files."""
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        if packed:
            with tarfile.open(d / "wam.tar.gz", "w:gz") as tar:
                for name, data in files.items():
                    entry = tarfile.TarInfo(f"wam/bin/{name}")
                    entry.size = len(data)
                    tar.addfile(entry, io.BytesIO(data))
        else:
            for name, data in files.items():
                (d / name).write_bytes(data)
        r = subprocess.run([sys.executable, str(CHECK), str(d / "wam.tar.gz" if packed else d)],
                           capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout + r.stderr


good = program()
cases = [
    ("a sound program", {"wamd": good}, 0, "its signature covers it"),
    ("one beside a text file", {"wamd": good, "README.md": b"words " * 20}, 0, "nothing in these 1"),
    ("an Intel program with no signature", {"wamd": program(cpu=INTEL, signed=False)}, 0, "macOS 11.0"),
    ("pages of 16 KiB", {"wamd": program(page=14)}, 0, "its signature covers it"),
    ("no signature", {"wamd": program(signed=False)}, 1, "it is not signed"),
    ("a byte changed after signing, first page", {"wamd": spoil(good, 500)}, 1, "page 0 of 3"),
    ("a byte changed after signing, last page", {"wamd": spoil(good, 8999)}, 1, "page 2 of 3"),
    ("a signature that stops before the end", {"wamd": program(short=5000)}, 1, "covers 4000 bytes"),
    ("a signature cut off", {"wamd": good[:-40]}, 1, "cut short"),
    ("no signature where it says one is", {"wamd": spoil(good, 9000)}, 1, "no signature where"),
    ("a library of Homebrew", {"wamd": program(library="/opt/homebrew/lib/libssl.3.dylib")}, 1, "/opt/homebrew/lib/libssl.3.dylib"),
    ("a library beside the program", {"wamd": program(library="@rpath/libz.dylib")}, 1, "@rpath/libz.dylib"),
    ("a newer macOS than the note", {"wam-miner": program(floor=(26, 0))}, 1, "macOS 26.0"),
    ("one bad among good", {"a": good, "b": spoil(good, 700), "c": good}, 1, "1 of 3"),
    ("a file that names no macOS", {"wamd": program(says=False)}, 2, "does not say"),
    ("nothing to read", {"README.md": b"words " * 20}, 2, "Nothing is proved"),
]

bad = 0
for packed in (False, True):
    for what, files, want, words in cases:
        rc, said = ask(files, packed)
        if rc != want or words not in said:
            bad += 1
            print(f"  FAIL  {what}{', in an archive' if packed else ''}: exit {rc}, wanted {want} and '{words}'\n{said}")
r = subprocess.run([sys.executable, str(CHECK), "no-such-folder"], capture_output=True)
if r.returncode != 2:
    bad += 1
    print(f"  FAIL  a folder that is not there: exit {r.returncode}, wanted 2")

print(f"  {'FAIL' if bad else 'ok'}    check_macos_files.py: {2 * len(cases) + 1 - bad} of {2 * len(cases) + 1} right")
sys.exit(1 if bad else 0)
