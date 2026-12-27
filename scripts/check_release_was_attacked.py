#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_release_was_attacked.py -- no release leaves that was not attacked
# ===========================================================================
#
#      python scripts/check_release_was_attacked.py v0.1.18 [commit]
#      scripts/hooks/pre-push runs it for every v* tag that leaves
#
#  Every fix has a unit test, written by the hand that wrote the fix. v0.1.18
#  was the first release to be attacked as a whole before it was cut -- a real
#  node, a real Redis, the files people download -- and four of its own fixes
#  were wrong with every test passing. So a release is attacked in the
#  laboratory, wam-lab, and this holds it to that. It asks:
#
#    * is there an experiment whose RESULT.md says `Release: v0.1.18`, whose
#      verdict lets a release out, and which is committed as it stands?
#    * is the commit it attacked, `Attacked: <commit>`, in this release?
#    * has anything people run changed since? The version number may. A line of
#      code may not: what is released is what was attacked.
#
#  The laboratory is a checkout beside this one, or wherever WAM_LAB says.
#
#  Exit 0 it was attacked and is unchanged, 1 it was not, 2 there is no
#  laboratory here to ask, which is not a pass.
# ===========================================================================

import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LAB = pathlib.Path(os.environ.get("WAM_LAB") or ROOT.parent / "wam-lab")

# What ends up running on somebody's machine, ours included. Tests and prose
# may move.
RUN = ["pool", "miner", "src", "explorer", "ops", "contrib", "install.sh",
       "scripts/patch_upstream.py", "scripts/install_release.sh",
       "scripts/verify_release.sh", "scripts/verify_release.ps1",
       "scripts/gen_founder_key.py", "scripts/import_founder_key.sh",
       "scripts/treasury_spend.py"]
NOT_RUN = re.compile(r"(^|/)(test|tests)/|\.md$")
VERSION = re.compile(rb"\bv?\d+\.\d+\.\d+\b")
LETS_IT_OUT = ("works", "works with changes")
FIRST = (0, 1, 18)              # the ones before it were cut before this rule

GRN, RED, YLW, OFF = ("\033[32m", "\033[31m", "\033[33m", "\033[0m") \
    if sys.stdout.isatty() else ("",) * 4


def git(where, *args, text=True):
    r = subprocess.run(["git", "-C", str(where), *args], capture_output=True)
    if r.returncode:
        raise LookupError(r.stderr.decode("utf-8", "replace").strip())
    return r.stdout.decode("utf-8", "replace") if text else r.stdout


def field(text, name):
    m = re.search(rf"^{name}:[ \t]*(\S.*?)[ \t]*$", text, re.M | re.I)
    return m.group(1) if m else None


def changed(attacked, ref):
    """Files people run that differ by more than a version number."""
    names = git(ROOT, "diff", "--name-only", "--no-renames", attacked, ref, "--", *RUN).split("\n")
    for name in filter(None, names):
        if NOT_RUN.search(name):
            continue
        sides = []
        for commit in (attacked, ref):
            try:
                sides.append(VERSION.sub(b"", git(ROOT, "show", f"{commit}:{name}", text=False)))
            except LookupError:
                sides.append(None)              # it is not there on that side
        if sides[0] != sides[1]:
            yield name


def main(argv):
    if len(argv) not in (1, 2) or not re.fullmatch(r"v\d+\.\d+\.\d+", argv[0]):
        print("usage: check_release_was_attacked.py vX.Y.Z [commit]")
        return 2
    version, ref = argv[0], argv[1] if len(argv) == 2 else "HEAD"
    if tuple(map(int, version[1:].split("."))) < FIRST:
        print(f"  {GRN}ok{OFF}    {version} was cut before releases were attacked")
        return 0
    if not (LAB / "experiments").is_dir():
        print(f"  {YLW}!!{OFF}    no laboratory at {LAB}; WAM_LAB says where it is")
        return 2

    def no(why):
        print(f"  {RED}FAIL{OFF}  {version}: {why}")
        return 1

    found = [p for p in sorted((LAB / "experiments").glob("*/RESULT.md"))
             if field(p.read_text(encoding="utf-8"), "Release") == version]
    if not found:
        return no(f"nothing in {LAB / 'experiments'} says it was attacked")
    result = found[-1]
    name, text = result.parent.name, result.read_text(encoding="utf-8")
    rel = result.relative_to(LAB).as_posix()
    if git(LAB, "status", "--porcelain", "--", rel).strip():
        return no(f"{rel} is not committed as it stands")
    verdict = (field(text, "Outcome") or "").lower()
    if verdict not in LETS_IT_OUT:
        return no(f"{name} ended in '{verdict or 'no verdict'}'")
    attacked = field(text, "Attacked") or ""
    if not re.fullmatch(r"[0-9a-f]{40}", attacked):
        return no(f"{name} does not name the commit it attacked in full")
    try:
        git(ROOT, "merge-base", "--is-ancestor", attacked, ref)
    except LookupError:
        return no(f"{attacked[:9]}, which was attacked, is not in {ref}")
    since = list(changed(attacked, ref))
    if since:
        print(f"  {RED}FAIL{OFF}  {version}: changed since it was attacked at {attacked[:9]}:")
        for f in since:
            print(f"            {f}")
        print("          Attack it again; the laboratory takes five minutes.")
        return 1
    print(f"  {GRN}ok{OFF}    {version}: attacked at {attacked[:9]} in {name} ({verdict}), "
          "and nothing people run has changed since")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
