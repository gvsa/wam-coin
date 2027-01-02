#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 check_mining_commands.py -- a mining command we publish is one our miner takes
===============================================================================

     python3 scripts/check_mining_commands.py

 WHY THIS EXISTS

 One program mines this chain, and it is ours: the header is Bitcoin's, the
 hash is RandomX, and no other miner puts the two together. miner/README.md has
 said so from the beginning. The README, under "Running the pool", and the
 pool's own page, under "Connect a miner", told people to start XMRig all the
 same, from the first public commit until 31 December 2026. Whoever copied that
 line had a program that could mine nothing here, on the very page where he
 meant to begin, and no way to tell why.

 WHAT IT HOLDS

 On every page a reader copies from, a command that points a program at a pool
 names our miner, and uses only options that miner/src/main.cpp takes. The
 options are read out of that file and not written down again here.

 When another miner learns this chain, put its name in MINERS beside ours,
 with the options it takes.

 EXIT CODES, this project's convention

     0  every mining command is one that works
     1  one is not
     2  the pages or the miner's source could not be read
===============================================================================
"""

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import quoted  # noqa: E402

MINER = "wam-miner"

# What a reader copies from. Not posts/, which is what was said on a day and is
# never edited, and not the scripts, which start the miner and are run by it.
PAGE = re.compile(r"\.(md|html|service|conf|txt)$|^(pool|explorer)/web/")
NOT_A_PAGE = re.compile(r"^(posts|scripts)/")

# A line that goes on: a backslash at its end, in a shell or a service, and the
# same inside a JavaScript string that is closed, added to and opened again.
GOES_ON = re.compile(r"\\\s*$|\\+n?[`'\"]\s*\+\s*$")
OPENS_AGAIN = re.compile(r"^\s*[`'\"]?")

POOL = re.compile(r"(?:^|\s)(?:-o|--url)[ =]+"
                  r"(?=stratum|\$\{\w+\}://|[\w.<>-]+:\d{2,5}\b)")
STARTS = re.compile(r"`|<[^>]*>|&&|;|\||=(?=\S*miner)|^\s*[$#]\s")
ENDS = re.compile(r"`|</|&&|;|\s\|")
OPTION = re.compile(r"(?:^|\s)(--?[A-Za-z][\w-]*)")


def miner_options():
    source = (ROOT / "miner/src/main.cpp").read_text(encoding="utf-8")
    return set(re.findall(r'\ba == "(--?[A-Za-z][\w-]*)"', source))


def whole_lines(text):
    """(number of the first line, the line with what continues it)."""
    lines = quoted.strip_quoted(text).splitlines()
    i = 0
    while i < len(lines):
        first, line = i + 1, lines[i]
        while GOES_ON.search(line) and i + 1 < len(lines):
            i += 1
            line = GOES_ON.sub(" ", line) + OPENS_AGAIN.sub("", lines[i])
        yield first, line
        i += 1


def commands(text):
    """(line, program, its options) for each command that names a pool."""
    for number, line in whole_lines(text):
        for m in POOL.finditer(line):
            before = STARTS.split(line[:m.start()])[-1].split()
            if not before:
                continue
            rest = ENDS.split(line[m.start():], maxsplit=1)[0]
            program = re.split(r"[/\\]", before[0])[-1]
            program = re.sub(r"\.exe$", "", program)
            yield number, program, OPTION.findall(" ".join(before[1:]) + " " + rest)


def faults(text, options):
    found = []
    for number, program, used in commands(text):
        if program != MINER:
            found.append((number, f"{program} cannot mine this chain; {MINER} can"))
            continue
        for option in used:
            if option not in options:
                found.append((number, f"{MINER} takes no option {option}"))
    return found


def main():
    try:
        names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True,
                               capture_output=True).stdout.decode("utf-8").split("\0")
        options = miner_options()
    except (OSError, subprocess.CalledProcessError) as why:
        print(f"  could not read the pages or the miner's source: {why}")
        return 2
    if "-o" not in options:
        print("  miner/src/main.cpp no longer names its options the way this reads them")
        return 2
    seen = bad = 0
    for name in names:
        if not name or not PAGE.search(name) or NOT_A_PAGE.search(name):
            continue
        try:
            text = (ROOT / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        seen += sum(1 for _ in commands(text))
        for number, what in faults(text, options):
            print(f"  FAIL  {name}:{number}  {what}")
            bad += 1
    if not seen:
        print("  no mining command on any page: this check has stopped seeing them")
        return 2
    print(f"  {'ok    ' if not bad else ''}{seen} mining commands on our pages, {bad} that cannot work")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
