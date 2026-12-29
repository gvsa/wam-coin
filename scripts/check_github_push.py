#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_github_push.py -- what is on GitHub is added to, never undone
# ===========================================================================
#
#      scripts/hooks/pre-push runs this; it is not run by hand
#      stdin:  <local ref> <local sha> <remote ref> <remote sha>
#
#  Their terms refuse a burden "disproportionate to the benefits provided",   wam:quote-line
#  and "automated excessive bulk activity". Neither carries a number, so this  wam:quote-line
#  keeps a wide distance from both. A push to github.com is refused when it
#
#    * deletes a branch or a tag, or moves a tag: a release that is tagged,
#      deleted and tagged again is one release and looks like a machine
#      gone wrong. Hold the tag until the tree is quiet, then tag once;
#    * rewrites a branch;
#    * creates a platform/ branch, whose only purpose is to start a build;
#    * is the seventh in a day. Batch the commits and push them together.
#
#  GitLab and Gitea are not judged: the servers follow one of them, and
#  neither has ever had a reason to count.
#
#  WAM_GITHUB_REWRITE=1 lets one through. Undoing something on a service this
#  project does not own is the owner's decision, so it takes his word and is
#  never part of a script.
#
#  Exit 0 the push may go, 1 it is refused, 2 the question could not be put.
# ===========================================================================

import os
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import github_homes  # noqa: E402  -- needs the path above

A_DAY = 24 * 3600
PUSHES_A_DAY = 6

RED, BLD, OFF = "\033[31m", "\033[1m", "\033[0m"


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def none(sha):
    return not sha.strip("0")


def refusals(refs):
    out = []
    for _lref, lsha, rref, rsha in refs:
        name = rref.split("/", 2)[-1]
        kind = "tag" if rref.startswith("refs/tags/") else "branch"
        if none(lsha):
            out.append(f"it deletes the {kind} {name}")
        elif kind == "tag" and not none(rsha):
            out.append(f"it moves the tag {name}, which is already there")
        elif rref.startswith("refs/heads/platform/"):
            out.append(f"the branch {name} exists only to start a build")
        elif kind == "branch" and not none(rsha):
            if git("cat-file", "-e", f"{rsha}^{{commit}}").returncode:
                out.append(f"{name} there holds {rsha[:7]}, which this machine has "
                           f"never seen -- fetch it first")
            elif git("merge-base", "--is-ancestor", rsha, lsha).returncode:
                out.append(f"it rewrites {name}")
    return out


def pushes_today(log, now):
    try:
        lines = log.read_text(encoding="utf-8").split()
    except OSError:
        return []
    return [int(w) for w in lines if w.isdigit() and now - int(w) < A_DAY]


def main():
    if len(sys.argv) < 3:
        print("  usage: check_github_push.py <remote name> <url>  < refs")
        return 2
    if github_homes.repo_of(sys.argv[2]) is None:
        return 0

    refs = [l.split() for l in sys.stdin.read().splitlines()]
    refs = [r for r in refs if len(r) == 4 and r[1] != r[3]]
    if not refs:
        return 0

    where = os.environ.get("WAM_GITHUB_LOG")
    if not where:
        common = git("rev-parse", "--git-common-dir")
        if common.returncode:
            print("  not a git checkout, so the push could not be judged")
            return 2
        where = pathlib.Path(common.stdout.strip()) / "wam-github-pushes"
    log, now = pathlib.Path(where), int(time.time())
    today = pushes_today(log, now)

    why = refusals(refs)
    if len(today) >= PUSHES_A_DAY:
        why.append(f"{len(today)} pushes have gone there in 24 hours, and a day "
                   f"holds {PUSHES_A_DAY}")
    if why and os.environ.get("WAM_GITHUB_REWRITE") != "1":
        print(f"\n{BLD}{RED}this push to GitHub is refused{OFF}\n")
        for w in why:
            print(f"  -- {w}")
        print("\n  What is there is added to and never undone. If it really must")
        print("  be, that is the owner's decision: WAM_GITHUB_REWRITE=1.\n")
        return 1
    if why:
        print("  WAM_GITHUB_REWRITE=1, so this goes although " + "; ".join(why))
    try:
        log.write_text("".join(f"{t}\n" for t in [*today, now]), encoding="utf-8")
    except OSError as e:
        print(f"  the push goes, but it could not be counted: {e}")
    return 0


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
