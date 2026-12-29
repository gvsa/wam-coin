#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""verify_release.ps1, run by the PowerShell a Windows downloader has.

WHY IT IS RUN AND NOT READ
--------------------------
b14292b widened the walk to links and junctions and wrote

    $listed.ContainsKey($rel -replace '   <- a link$', '')

in which PowerShell reads the comma as a second argument. The call throws,
$ErrorActionPreference is Continue, the `if` is abandoned, and no file is ever
unlisted: a wamd.exe planted beside the genuine release was told

    exit 0, every file is accounted for

with a page of red text above it. The check that guarded this file grepped it
for `-Recurse -Force` and passed. Found in the laboratory on 24 December 2026,
before any release carried it.

WHAT IT CAN AND CANNOT PROVE
----------------------------
The list here is ours and unsigned, so the script never gets to say yes. It
does not need to: the walk comes before the signature, and what is asked is
whether each planted thing is named, and whether an honest directory is walked
without a complaint. The same shapes beside the real signed release are the
laboratory's, before each release.

    exit 0  pass      exit 1  fail      exit 2  no Windows PowerShell here
"""
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "scripts" / "verify_release.ps1"
LISTED = "wam-coin-v0.0.0-x86_64-w64-mingw32.zip"
UNLISTED = "are here and are NOT in the signed list"

GRN, RED, YEL, BLD, OFF = ("\033[32m", "\033[31m", "\033[33m", "\033[1m", "\033[0m") \
    if sys.stdout.isatty() else ("",) * 5


def junction(d):
    away = d.parent / "elsewhere"
    away.mkdir()
    (away / "wamd.exe").write_bytes(b"x")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(d / "bin"), str(away)],
                   check=True, capture_output=True)


def hidden(d):
    (d / "wamd.exe").write_bytes(b"x")
    subprocess.run(["attrib", "+h", "+s", str(d / "wamd.exe")], check=True)


def nested(d):
    (d / "bin").mkdir()
    (d / "bin" / LISTED).write_bytes(b"x")


def deny(path, rights):
    """Takes rights away from whoever runs this. check() gives them back."""
    subprocess.run(["icacls", str(path), "/deny", f"{os.environ['USERNAME']}:{rights}"],
                   check=True, capture_output=True)


def closed_file(d):
    deny(d / LISTED, "(RD)")


def closed_folder(d):
    (d / "bin").mkdir()
    (d / "bin" / "wamd.exe").write_bytes(b"x")
    deny(d / "bin", "(OI)(CI)(RD)")


def folder_as_file(d):
    (d / LISTED).unlink()
    (d / LISTED).mkdir()
    (d / LISTED / "wamd.exe").write_bytes(b"x")


def too_deep(d):
    """Past 260 characters, which is as far as this PowerShell walks."""
    far = "\\\\?\\" + str(d.joinpath("bin", *["d" * 60] * 5))
    os.makedirs(far)
    with open(far + "\\wamd.exe", "wb") as f:
        f.write(b"x")


# Reported by Lukman Arif, 26 December 2026: what the checker could not read,
# it passed over.
UNREAD = [
    ("a listed file that cannot be read", "COULD NOT BE READ", closed_file),
    ("a folder under a listed name", "COULD NOT BE READ", folder_as_file),
    ("a folder that cannot be entered", "what is in it is not known", closed_folder),
    ("a program deeper than PowerShell can walk", "what is in it is not known", too_deep),
]

PLANTED = [
    ("a program", "wamd.exe", lambda d: (d / "wamd.exe").write_bytes(b"x")),
    ("a hidden program", "wamd.exe", hidden),
    ("a dotfile", ".profile", lambda d: (d / ".profile").write_bytes(b"x")),
    ("a listed name, one folder down", f"bin/{LISTED}", nested),
    ("a second list", "SHA256SUMS.txt", lambda d: (d / "SHA256SUMS.txt").write_bytes(b"x")),
    ("a name with brackets", "wamd[1].exe", lambda d: (d / "wamd[1].exe").write_bytes(b"x")),
    ("a junction to a folder elsewhere", "bin", junction),
]


def main():
    shell = shutil.which("powershell")
    if not shell or sys.platform not in ("win32", "cygwin", "msys"):
        print(f"  {YEL}!!{OFF}    no Windows PowerShell here, so nothing was checked")
        return 2
    print(f"\n{BLD}  the Windows checker, run on Windows{OFF}\n")
    failed = []

    def say(ok, name, why=""):
        print(f"  {GRN + 'ok' + OFF if ok else RED + 'FAIL' + OFF}    {name}")
        if not ok:
            failed.append(name)
            print(f"        {why}")

    def check(plant):
        # Its own directory each time, and not the one the last junction is in.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            d = pathlib.Path(tmp) / "release"
            d.mkdir()
            (d / LISTED).write_bytes(b"a node")
            digest = hashlib.sha256(b"a node").hexdigest()
            (d / "SHA256SUMS").write_bytes(f"{digest}  {LISTED}\n".encode())
            (d / "SHA256SUMS.asc").write_bytes(b"not a signature\n")
            if plant:
                plant(d)
            r = subprocess.run(
                [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), str(d)],
                capture_output=True, timeout=60)
            subprocess.run(["icacls", str(d), "/reset", "/T", "/C", "/Q"], capture_output=True)
            try:
                (d / "bin").rmdir()             # the junction, and not what it leads to
            except OSError:                     # or a folder, which may go deep
                shutil.rmtree("\\\\?\\" + str(d / "bin"), ignore_errors=True)
            return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    code, text = check(None)
    say(UNLISTED not in text and "matches" in text,
        "an honest directory is walked and nothing in it is unlisted", text[-300:])
    say("FullyQualifiedErrorId" not in text and "NativeCommandError" not in text,
        "and PowerShell has nothing to complain of",
        next((l for l in text.splitlines() if "overload" in l or "Error" in l), text[-300:]))
    for name, seen, plant in PLANTED:
        try:
            code, text = check(plant)
        except (OSError, subprocess.CalledProcessError) as e:
            print(f"  {YEL}!!{OFF}    {name} could not be planted here ({e})")
            continue
        named = UNLISTED in text and seen in text.split(UNLISTED, 1)[1]
        say(code == 1 and named, f"{name} is refused, by name", f"exit {code}")
    for name, seen, plant in UNREAD:
        code, text = check(plant)
        say(code == 1 and seen in text and "FullyQualifiedErrorId" not in text,
            f"{name} is refused", f"exit {code}")

    print()
    if failed:
        print(f"  {RED}{BLD}{len(failed)} failed{OFF}\n")
        return 1
    print(f"  {GRN}{BLD}what is not on the signed list, or cannot be read, is refused on Windows too{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
