#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_key_files_are_created_not_overwritten.py
===============================================================================

     python3 scripts/test/test_key_files_are_created_not_overwritten.py

 WHY THIS EXISTS

 gen_founder_key.py --out wrote the founder key with

     os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

 and printed "written to FILE (mode 0600)". The comment above it said 0600
 before writing, not after, so the key never exists world-readable -- and
 that was true only for a path that did not already exist.

 The mode argument to os.open applies ON CREATION ONLY. Open an existing
 0644 file and it stays 0644: the founder key was written world-readable and
 the line below it reported 0600 over the top of that. Without O_EXCL the
 same call also follows a symbolic link, so a path under any directory
 somebody else can write to could take the key somewhere else entirely, and
 still be reported as 0600.

 And O_TRUNC destroys what was there. The thing most likely to be at the
 path an operator passes to --out, on the machine where this ceremony is
 run, is an earlier ceremony's key.

 Reported by mpit, 10 December 2026.

 WHAT IS CHECKED

 The behaviour, by running the real script, not the spelling of the flags.
 A future rewrite that reaches the same guarantee another way passes.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "gen_founder_key.py"

GRN, RED, YEL, OFF = "\033[32m", "\033[31m", "\033[33m", "\033[0m"
failures: list[str] = []
passes = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passes
    if condition:
        passes += 1
        print(f"  {GRN}ok{OFF}    {name}")
    else:
        failures.append(name)
        print(f"  {RED}FAIL{OFF}  {name}")
        if detail:
            for line in detail.strip().splitlines():
                print(f"        {line}")


def run(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(cwd), capture_output=True, text=True, timeout=120)


def main() -> int:
    print(f"\n\033[1m  a key file is created, or nothing happens{OFF}\n")

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)

        # ---- the path that does not exist still works --------------------
        fresh = d / "fresh.txt"
        r = run("--network", "testnet", "--out", str(fresh), cwd=d)
        check("a path that does not exist is written",
              r.returncode == 0 and fresh.is_file() and fresh.stat().st_size > 0,
              f"exit {r.returncode}\n{r.stdout[-400:]}\n{r.stderr[-400:]}")

        before = fresh.read_bytes()

        # ---- the same path again is refused, and NOTHING is written -------
        r = run("--network", "testnet", "--out", str(fresh), cwd=d)
        check("the same path a second time is refused",
              r.returncode != 0 and "REFUSED" in (r.stdout + r.stderr),
              f"exit {r.returncode} -- an existing file was accepted, which "
              f"is how an earlier ceremony's only copy is destroyed")
        check("and the file that was there is byte-for-byte unchanged",
              fresh.read_bytes() == before,
              "the refusal arrived after the truncation, which is no refusal")

        # ---- the refusal happens BEFORE a key is generated ----------------
        # A refusal that arrives after the key is printed leaves the operator
        # holding a key with nowhere to put it, on a machine meant to be wiped.
        check("and no key was printed on the run that refused",
              "WIF" not in r.stdout and "PRIVATE" not in r.stdout.upper(),
              "a key was generated and shown before the path was checked")

        # ---- a symbolic link is not followed ------------------------------
        target = d / "target.txt"
        target.write_bytes(b"precious\n")
        link = d / "link.txt"
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError, AttributeError):
            print(f"  {YEL}could not check{OFF}  a symbolic link is not followed")
            print("        this filesystem would not make one -- the check needs "
                  "a platform\n        that has them, not a different guarantee")
        else:
            r = run("--network", "testnet", "--out", str(link), cwd=d)
            check("a symbolic link is refused, not followed",
                  r.returncode != 0 and target.read_bytes() == b"precious\n",
                  "the key was written through the link, to a file chosen by "
                  "whoever could\n        write that directory -- and reported "
                  "as mode 0600")

        # ---- the public address file is created exclusively too -----------
        addr = d / "addr.txt"
        r = run("--network", "testnet", "--address-out", str(addr), cwd=d)
        check("an address file that does not exist is written",
              r.returncode == 0 and addr.is_file(),
              f"exit {r.returncode}\n{r.stderr[-300:]}")
        addr_before = addr.read_bytes()
        r = run("--network", "testnet", "--address-out", str(addr), cwd=d)
        check("and the same address path a second time is refused",
              r.returncode != 0 and addr.read_bytes() == addr_before,
              "it carries no secret, but it is the address a premine is sent "
              "to, and a\n        file this tool silently replaced is one "
              "somebody reads as this run's answer")

        # ---- the mode it reports is the mode it set ----------------------
        if hasattr(os, "getuid"):           # POSIX only; Windows has no modes
            m = d / "mode.txt"
            r = run("--network", "testnet", "--out", str(m), cwd=d)
            check("the file it calls 0600 is 0600",
                  r.returncode == 0 and (m.stat().st_mode & 0o777) == 0o600,
                  f"mode is {m.stat().st_mode & 0o777:04o}; a umask of 0077 is "
                  f"not guaranteed,\n        and 0600 is what the operator was "
                  f"told the file is")
        else:
            print(f"  {YEL}could not check{OFF}  the file it calls 0600 is 0600")
            print("        this platform has no file modes to read back")

    print()
    if failures:
        print(f"{RED}\033[1m  {len(failures)} failed{OFF}")
        for f in failures:
            print(f"        {f}")
        return 1
    print(f"{GRN}\033[1m  {passes} passed: the ceremony does not write over "
          f"anything{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
