#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""check_builder_name.py -- does a release name the person who built it

    python scripts/check_builder_name.py out/release/*.tar.gz

A compiler writes the folder it works in into the program, and the folder a
library is installed to is written there as well. Built in somebody's home, a
program carries their login name to everyone who downloads it. tar writes the
name once more beside every file it packs, together with the number of the
account; root unpacking the archive gives the files to whoever has that number.

It opens .tar.gz and .zip, and reads folders and single files as they are.

Exit 0: nobody is named. 1: somebody is. 2: something could not be read, or
there was nothing to read.
"""

import re
import sys
import tarfile
import zipfile
from pathlib import Path

# A home folder as each system writes it, and once more in the two bytes a
# letter that Windows uses for text.
NAME = rb"([A-Za-z0-9._-]+)"
PATTERNS = [
    re.compile(rb"(?:/home|[\\/]Users)[\\/]+" + NAME),
    re.compile(rb"(?:/\0h\0o\0m\0e\0|[\\/]\0U\0s\0e\0r\0s\0)(?:[\\/]\0)+"
               rb"((?:[A-Za-z0-9._-]\0)+)"),
]

# The account of a hosted build machine, and the one in the help text of
# Bitcoin Core's -signer option, /Users/you/Downloads/hwi.py. Neither is a
# person.
NOBODY = {"runner", "you"}
SYSTEM = {"", "0", "root", "runner", "docker", "staff", "wheel"}


def named_in(data):
    found = set()
    for pattern in PATTERNS:
        for m in pattern.finditer(data):
            name = m.group(1).replace(b"\0", b"").decode("ascii")
            if name not in NOBODY:
                found.add(f"the home of {name}")
    return found


def read(target):
    """Every file of a target, as (its name, its bytes, who tar says owns it)."""
    if target.is_dir():
        for f in sorted(p for p in target.rglob("*") if p.is_file()):
            yield str(f.relative_to(target)), f.read_bytes(), ()
    elif target.name.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(target) as archive:
            for m in archive:
                body = archive.extractfile(m).read() if m.isfile() else b""
                yield m.name, body, (m.uname, m.gname)
    elif target.name.endswith(".zip"):
        with zipfile.ZipFile(target) as archive:
            for m in archive.infolist():
                yield m.filename, archive.read(m), ()
    else:
        yield target.name, target.read_bytes(), ()


def main(arguments):
    if not arguments:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    guilty = unread = 0
    for target in map(Path, arguments):
        findings, files = {}, 0
        try:
            for name, body, owners in read(target):
                files += 1
                who = named_in(body)
                who.update(f"owned by {o}" for o in owners if o not in SYSTEM)
                for w in who:
                    findings.setdefault(w, []).append(name)
        except (OSError, tarfile.TarError, zipfile.BadZipFile) as e:
            print(f"  ??    {target}: {e}")
            unread += 1
            continue
        if not files:
            print(f"  ??    {target}: there is no file in it")
            unread += 1
        elif not findings:
            print(f"  ok    {target.name}: {files} files, nobody is named")
        for w, names in sorted(findings.items()):
            guilty += 1
            more = f" and {len(names) - 1} more" if len(names) > 1 else ""
            print(f"  FAIL  {target.name}: {w}, in {names[0]}{more}")
    if guilty:
        print("\n  Build in a folder that is nobody's home, as docs/RELEASING.md"
              "\n  says in step 3, and pack with"
              "\n      tar --owner=0 --group=0 --numeric-owner")
        return 1
    return 2 if unread else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
