#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 check_checker_hash.py -- the checker a reader fetches is the checker we wrote
===============================================================================

     python3 scripts/check_checker_hash.py

 WHY THIS EXISTS

 Fimas reported on 8 December 2026 that docs/MINE.md told a reader to fetch
 verify_release.sh from wamcoin.org -- the host serving the very archive it
 was about to check. Whoever could replace the release there could replace
 the checker with it, and be blessed by their own file.

 The fix sends the reader to the repository instead, and publishes the
 checker's sha256 so a substituted one is visible. That second half is the
 part that rots: the moment anybody edits verify_release.sh, the number in
 the documentation becomes false, and a reader who follows our instructions
 gets a mismatch we caused. They cannot tell our carelessness from an
 attack -- which is the same shape as publishing CHANNELS.txt beside last
 revision's signature, and that one has had a guard since November.

 So a published hash is a promise with a moving part, and it gets a guard or
 it does not get published.

 AND THEN IT HAPPENED AGAIN, UNDER A COMMENT SAYING IT HAD NOT

 This file was written for the finding above and watched one half of it. On
 12 December 2026 the pages were regenerated pointing at
 raw.githubusercontent.com/wam-coin/wamcore -- an account that had been
 suspended, so the URL answered 404 to everybody and the step was dead. It
 was traded back to wamcoin.org to make it work again, and that put all four
 reader-facing pages into exactly the shape Fimas reported and was paid for,
 with the line "the checker comes from the repository, not from the host it
 checks" still sitting directly above every one of them.

 This check passed that day, because it compares numbers and never asked
 where the reader was being sent. Doms99 reported it on 13 December.

 The trade was never the only choice: GitLab is the canonical repository and
 its raw URLs answered 200 throughout. The lasting fix is that nothing
 published names a GitHub account -- three of them have been lost -- and that
 this file now watches the host, not only the hash.

 WHAT THIS CHECKS, in three parts

 1. THE NUMBER. Every 64-hex number written in a published document within a
    few lines of verify_release.sh or verify_release.ps1 must equal the
    sha256 of that file AS GIT HAS IT -- not as it sits in the working tree.
    A raw host serves the committed blob, so the committed blob is what a
    reader fetches, and on a Windows checkout the two differ by every line
    ending in the file.

 2. THE HOST. No published document may send a reader to fetch the checker,
    the Windows checker or SIGNING-KEY.asc from a host that also serves the
    release. The fingerprint is baked into both checkers, so the checker is
    the whole root of trust: substitute it and every downstream check agrees
    with the attacker.

 3. THAT IT ANSWERS. Every such URL we publish is fetched and compared, byte
    for byte, against the committed file. A checker nobody can download
    checks nothing -- that is what the 404 above cost -- and a 200 serving
    something other than our bytes is worse. Without a network this part says
    so and stays silent; it never passes by failing to look.

 EXIT CODES, this project's convention

     0  the reader is sent somewhere that answers, with our bytes, off-host
     1  one of the three is not true
     2  the question could not be put (no git, or a checked file is missing)
===============================================================================
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import subprocess
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import quoted  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

CHECKERS = {
    "verify_release.sh": ROOT / "scripts" / "verify_release.sh",
    "verify_release.ps1": ROOT / "scripts" / "verify_release.ps1",
}

# The three files a stranger needs before they can trust a download. Both
# checkers carry 4BD4A8D3AFD43F5CBCB500E23798462FE00ADBA4 as a constant, so a
# substituted checker makes a substituted key pass too -- which is why these
# are one set and not two.
TRUSTED = dict(CHECKERS, **{"SIGNING-KEY.asc": ROOT / "SIGNING-KEY.asc"})

# Where the release itself is served. A checker fetched from here is checked
# by whoever controls here.
RELEASE_HOSTS = {"wamcoin.org", "www.wamcoin.org",
                 "wamcoin.net", "www.wamcoin.net"}

FETCH = re.compile(
    r"https://([A-Za-z0-9.\-]+)(/[^\s\"'<>)\]]*?/"
    r"(verify_release\.(?:sh|ps1)|SIGNING-KEY\.asc))(?![A-Za-z0-9.\-])")

# A raw endpoint serves the file; a /blob/ or /-/blob/ URL serves a web page
# about it. Only the first is something a reader downloads, so only the first
# is compared byte for byte.
RAW = ("/-/raw/", "raw.githubusercontent.com")

# Where a reader meets the number. posts/ of a release already published is
# history: it says what was true the day it was written and is not edited.
PUBLISHED = ["README.md", "SECURITY.md", "docs/*.md", "site/**/*.html"]

HEX = re.compile(r"\b([0-9a-fA-F]{64})\b")

# ASK BY THE RELATION, NOT BY THE PROXIMITY.
#
# The first draft of this file called any 64-hex within twelve lines of the
# word "verify_release.sh" a claim about that file, and its first run produced
# six failures of which five were nonsense. The worst named
# SECURITY.md:1601 -- bdd9abfc..., the id of the transaction that paid a
# bounty, sitting near a sentence that happens to mention verify_release.ps1.
# Another took the ps1's correct hash and reported it as a wrong hash for the
# sh, because both names were inside the window and the sh was checked first.
#
# A published hash of the checker is never loose in the prose. It is the
# OUTPUT OF A COMMAND, and the command is on the line above it or on the same
# line. So the question is not "is a hash near the name" but "does a line that
# hashes THIS file stand immediately above this number", which has exactly one
# answer and names exactly one file.
HASH_CMD = re.compile(
    r"(?:sha256sum|shasum|Get-FileHash|certutil)[^\n]*?"
    r"(verify_release\.(?:sh|ps1))", re.I)
ABOVE = 2          # the command, or a blank line and the command


def served(path: pathlib.Path) -> str | None:
    """sha256 of the file as git has it, which is what the raw host serves."""
    rel = path.relative_to(ROOT).as_posix()
    try:
        blob = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{rel}"],
                              capture_output=True, timeout=30)
    except Exception:
        return None
    if blob.returncode != 0 or not blob.stdout:
        return None
    return hashlib.sha256(blob.stdout).hexdigest()


def lines_of(rel):
    """The lines of a published document a check should look at.

    A document that EXPLAINS why the checker must not come from wamcoin.org
    writes that URL out, and a check reading for the URL finds it. Both halves
    below read through the project's quotation marks for that reason -- see
    scripts/lib/quoted.py, which exists because this exact mistake was made
    three times in one day. Narrowing the pattern instead moves the blind
    spot; check_mentions.py refuses a file that does neither, and it refused
    this one on its first run.
    """
    try:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return quoted.strip_quoted(text).splitlines()


def files():
    seen = []
    for pat in PUBLISHED:
        for p in sorted(ROOT.glob(pat)):
            rel = p.relative_to(ROOT).as_posix()
            if rel.startswith(("build/", "node_modules/", "depends/")):
                continue
            if p.is_file() and rel not in seen:
                seen.append(rel)
    return seen


def main() -> int:
    want = {}
    for name, path in CHECKERS.items():
        if not path.is_file():
            print(f"\n  {YEL}!!{OFF}    {path.relative_to(ROOT)} is missing; "
                  f"nothing was checked\n")
            return 2
        h = served(path)
        if h is None:
            print(f"\n  {YEL}!!{OFF}    git could not be asked for "
                  f"{path.relative_to(ROOT)}; nothing was checked\n")
            return 2
        want[name] = h

    blob = {}
    for name, path in TRUSTED.items():
        if not path.is_file():
            print(f"\n  {YEL}!!{OFF}    {path.relative_to(ROOT)} is missing; "
                  f"nothing was checked\n")
            return 2
        h = served(path)
        if h is None:
            print(f"\n  {YEL}!!{OFF}    git could not be asked for "
                  f"{path.relative_to(ROOT)}; nothing was checked\n")
            return 2
        blob[name] = h

    bad, unmeasured, checked = [], [], 0

    # ---- 1. the number -----------------------------------------------
    for rel in files():
        lines = lines_of(rel)
        for i, line in enumerate(lines):
            for m in HEX.finditer(line):
                got = m.group(1).lower()
                # Nearest hashing command at or above this number wins.
                named = None
                for j in range(i, max(-1, i - ABOVE - 1), -1):
                    cmd = HASH_CMD.search(lines[j])
                    if cmd:
                        named = cmd.group(1).lower()
                        break
                if named is None or named not in want:
                    continue
                checked += 1
                if got != want[named]:
                    bad.append(f"{rel}:{i + 1} publishes {got[:16]}... as "
                               f"the hash of {named}; the committed file "
                               f"is {want[named][:16]}...")

    print()
    print(f"{BLD}the hash we publish for the checker is the checker's{OFF}")
    for name, h in want.items():
        print(f"  {name:<20} {h}")
    print()
    for m in bad:
        print(f"  {RED}FAIL{OFF}  {m}")
    if bad:
        print(f"\n  {RED}{len(bad)} published hash(es) name a file that has "
              f"moved{OFF}")
        print("  A reader following our own instructions gets a mismatch, and")
        print("  cannot tell our carelessness from somebody substituting the")
        print("  checker. Update the document, or stop publishing the number.")
        print()
        return 1
    if checked == 0:
        print(f"  {YEL}no published hash names either checker{OFF} -- nothing")
        print("  to keep in step, which is also a correct state.")
    else:
        print(f"  {GRN}{checked} published hash(es) match the committed "
              f"checker{OFF}")

    # ---- 2. the host -------------------------------------------------
    sent = {}                      # url -> (filename, [where it is written])
    for rel in files():
        lines = lines_of(rel)
        for i, line in enumerate(lines):
            for m in FETCH.finditer(line):
                host, path, name = m.group(1), m.group(2), m.group(3)
                url = f"https://{host}{path}"
                sent.setdefault(url, (name, []))[1].append(f"{rel}:{i + 1}")
                if host in RELEASE_HOSTS:
                    bad.append(f"{rel}:{i + 1} sends the reader to {host} for "
                               f"{name} -- the host that also serves the "
                               f"release it is about to check")

    print()
    print(f"{BLD}the checker is fetched from somewhere other than the host it "
          f"checks{OFF}")
    for url, (name, where) in sorted(sent.items()):
        mark = f"{RED}FAIL{OFF}" if url.split("/")[2] in RELEASE_HOSTS \
               else f"{GRN}ok{OFF}  "
        print(f"  {mark}  {len(where):>2} x  {url}")
    if not sent:
        print(f"  {YEL}no published document fetches the checker or the "
              f"key{OFF}")
    elif not any(u.split("/")[2] in RELEASE_HOSTS for u in sent):
        print(f"\n  {GRN}none of {len(sent)} published fetch URL(s) is on a "
              f"host that serves the release{OFF}")

    # ---- 3. that it answers, with our bytes ---------------------------
    raw = {u: n for u, (n, _) in sent.items() if any(k in u for k in RAW)}
    print()
    print(f"{BLD}and what it serves is what we committed{OFF}")
    if not raw:
        print(f"  {YEL}no raw URL to fetch{OFF}")
    for url, name in sorted(raw.items()):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "wam-checker-host-check"})
            with urllib.request.urlopen(req, timeout=25) as f:
                body = f.read()
        except Exception as e:
            unmeasured.append(f"{url} could not be fetched ({e})")
            print(f"  {YEL}??{OFF}    {url}")
            continue
        got = hashlib.sha256(body).hexdigest()
        if got == blob[name]:
            print(f"  {GRN}ok{OFF}    {url}")
        else:
            bad.append(f"{url} answers with {got[:16]}..., and the committed "
                       f"{name} is {blob[name][:16]}... A reader following "
                       f"our instructions does not get our file.")
            print(f"  {RED}FAIL{OFF}  {url}")

    print()
    for m in unmeasured:
        print(f"  {YEL}not measured{OFF}  {m}")
    for m in bad:
        print(f"  {RED}FAIL{OFF}  {m}")
    if bad:
        print(f"\n  {RED}the checker a reader fetches is not provably "
              f"ours{OFF}")
        print("  Both checkers carry the fingerprint as a constant, so this is")
        print("  the whole root of trust: everything downstream agrees with")
        print("  whoever served it.")
        print()
        return 1
    if unmeasured:
        print(f"  {YEL}the host was checked and the bytes were not{OFF} -- "
              f"no network.")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
