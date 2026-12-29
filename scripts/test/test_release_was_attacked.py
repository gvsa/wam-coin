#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""check_release_was_attacked.py, asked of a core and a laboratory made here."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "check_release_was_attacked.py"
failed = []


def git(d, *args):
    return subprocess.run(
        ["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
        check=True, capture_output=True, text=True).stdout.strip()


def write(d, files):
    for name, body in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body.encode())


def commit(d, files, message="x"):
    write(d, files)
    git(d, "add", "-A")
    git(d, "commit", "-q", "--allow-empty", "-m", message)
    return git(d, "rev-parse", "HEAD")


def case(name, want, build, says=None, version="v0.1.18"):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        core, lab = pathlib.Path(tmp) / "core", pathlib.Path(tmp) / "wam-lab"
        for d in (core, lab):
            d.mkdir()
            git(d, "init", "-q")
        (core / "scripts").mkdir()
        shutil.copy(SCRIPT, core / "scripts")
        at = commit(core, {"pool/server.js": "pay()\n", "pool/test/a": "1\n",
                           "scripts/patch_upstream.py": 'V = "0.1.17"\n', "README.md": "x\n"})

        def result(release="v0.1.18", outcome="works with changes", attacked=None):
            commit(lab, {"experiments/2026-01-01-a/RESULT.md":
                         f"# Result\n\nRelease: {release}\nAttacked: {attacked or at}\nOutcome: {outcome}\n"})

        build(core, lab, result)
        # The way the push guard asks: by the object an annotated tag is.
        git(core, "tag", "-a", version, "-m", "x")
        tag = git(core, "rev-parse", version) + "^{commit}"
        r = subprocess.run([sys.executable, str(core / "scripts" / SCRIPT.name), version, tag],
                           capture_output=True, text=True,
                           env={**os.environ, "WAM_LAB": str(lab), "PYTHONIOENCODING": "utf-8"})
        good = r.returncode == want and (says is None or says in r.stdout)
        print(f"  {'ok' if good else 'FAIL'}    {name}")
        if not good:
            failed.append(name)
            print(f"        exit {r.returncode}, wanted {want}: {(r.stdout + r.stderr).strip()[-300:]}")


print("\n  what is released is what was attacked\n")
case("a release attacked as it stands may go", 0, lambda c, l, r: r())
case("and so may one whose version number, tests and prose moved afterwards", 0,
     lambda c, l, r: (r(), commit(c, {"scripts/patch_upstream.py": 'V = "0.1.18"\n',
                                      "pool/test/a": "2\n", "README.md": "y\n"})))
case("one line of the pool changed after the attack is refused, by name", 1,
     lambda c, l, r: (r(), commit(c, {"pool/server.js": "pay(2)\n"})), "pool/server.js")
case("and a file that appeared after it", 1,
     lambda c, l, r: (r(), commit(c, {"miner/src/new.h": "x\n"})), "miner/src/new.h")
case("a release nobody attacked is refused", 1, lambda c, l, r: r(release="v0.1.17"), "nothing in")
case("an attack that still works holds the release", 1, lambda c, l, r: r(outcome="does not work"))
case("and one that could not be carried out holds it too", 1, lambda c, l, r: r(outcome="inconclusive"))
case("a commit that is not in this release proves nothing about it", 1,
     lambda c, l, r: r(attacked="1" * 40), "is not in")
case("a result edited and not committed is not a result", 1,
     lambda c, l, r: (r(outcome="does not work"),
                      write(l, {"experiments/2026-01-01-a/RESULT.md": "Release: v0.1.18\nOutcome: works\n"})),
     "not committed")
case("with no laboratory the question was not answered", 2, lambda c, l, r: None)
case("and a release cut before the rule is not asked", 0, lambda c, l, r: None, version="v0.1.17")

print()
if failed:
    print(f"  {len(failed)} failed\n")
    sys.exit(1)
print("  11 passed: nothing leaves that was not attacked first\n")
