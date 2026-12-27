#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_github_account_guards.py -- the pattern that loses an account, replayed
===============================================================================

     python3 scripts/test/test_github_account_guards.py

 GitHub's terms refuse "any activity that places a burden on our servers,        wam:quote-line
 where that burden is disproportionate to the benefits provided to users",       wam:quote-line
 and "automated excessive bulk activity". Neither names a number, so three       wam:quote-line
 guards hold this project well short of both:

   check_ci_starts_by_hand.py   no push of ours starts a build there
   check_github_push.py         nothing there is deleted, moved or rewritten,
                                and a day holds a handful of pushes
   check_ci_reruns.py           if a build is ever started by hand, a third
                                run in one day is refused, whatever commit

 The last one is why this file exists. That check counted runs PER COMMIT, so
 a release tagged, deleted and tagged again on a new commit was one run each
 time and it said ok. It also asked a repository named in a constant, which
 went on naming a home this project had already left, and answered "could not
 be asked" to every push.

 The replay below is that day, on a repository made and destroyed here.
 Nothing is pushed and nothing is asked of GitHub.

     exit 0  each guard refuses what it must and allows ordinary work
     exit 1  one of them does not
     exit 2  the check could not run
===============================================================================
"""

import contextlib
import importlib.util
import io
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
GRN, RED, BLD, OFF = "\033[32m", "\033[31m", "\033[1m", "\033[0m"
ZERO = "0" * 40
HUB = "https://github.com/example/wamcore.git"

passed = failed = 0


def check(label, got, want, why=""):
    global passed, failed
    if got == want:
        passed += 1
        print(f"  {GRN}ok{OFF}    {label}")
    else:
        failed += 1
        print(f"  {RED}FAIL{OFF}  {label}\n          got {got!r}, wanted {want!r}"
              + (f"\n          {why}" if why else ""))


def load(name):
    path = ROOT / "scripts" / f"{name}.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def quietly(fn):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = fn()
    return rc, out.getvalue()


# --- a build started by hand, and started again ------------------------------
def reruns():
    print(f"\n{BLD}a third build in one day is refused, whatever its commit{OFF}")
    m = load("check_ci_reruns")

    def judge(rows):
        m.repos = lambda: ["example/wamcore"]
        m.runs = lambda repo: rows
        sys.argv = ["check_ci_reruns.py"]
        return quietly(m.main)[0]

    def run(sha, when, name="release"):
        return {"name": name, "head_sha": sha * 40, "conclusion": "success",
                "created_at": when}

    check("three commits, one workflow, one day",
          judge([run("a", "2026-12-11T08:40:00Z"), run("b", "2026-12-11T14:00:00Z"),
                 run("c", "2026-12-11T17:58:00Z")]), 1,
          "each run has its own commit, so a count per commit never sees it")
    check("the same three, when the day turns over in the middle",
          judge([run("a", "2026-12-10T19:00:00Z"), run("b", "2026-12-10T23:30:00Z"),
                 run("c", "2026-12-11T09:00:00Z")]), 1)
    check("one run and one honest retry",
          judge([run("a", "2026-12-11T08:40:00Z"), run("a", "2026-12-11T10:00:00Z")]), 0)
    check("three releases in three weeks",
          judge([run("a", "2026-12-01T08:00:00Z"), run("b", "2026-12-08T08:00:00Z"),
                 run("c", "2026-12-15T08:00:00Z")]), 0)
    check("two different workflows on one release day",
          judge([run("a", "2026-12-11T08:00:00Z"), run("a", "2026-12-11T08:10:00Z", "platform-build"),
                 run("a", "2026-12-11T12:00:00Z", "platform-build")]), 0)
    check("one commit three times, however far apart",
          judge([run("a", "2026-12-01T08:00:00Z"), run("a", "2026-12-08T08:00:00Z"),
                 run("a", "2026-12-15T08:00:00Z")]), 1)
    check("nothing has ever run there", judge([]), 0)
    check("GitHub could not be asked is not a pass", judge(None), 2)


def homes():
    print(f"\n{BLD}and it asks the repository this checkout pushes to{OFF}")
    sys.path.insert(0, str(ROOT / "scripts" / "lib"))
    try:
        import github_homes
    except ImportError:
        check("scripts/lib/github_homes.py exists", False, True)
        return
    with tempfile.TemporaryDirectory() as d:
        git = lambda *a: subprocess.run(["git", "-C", d, *a], capture_output=True, text=True)
        git("init", "-q")
        check("no GitHub remote, no repository", github_homes.live_repos(d), [])
        git("remote", "add", "origin", "git@gitlab.com:WAMCoin/wam-coin.git")
        git("remote", "add", "github", HUB)
        git("remote", "add", "again", "git@github.com:example/wamcore.git")
        git("remote", "add", "lookalike", "https://github.com.example.org/a/b.git")
        check("https and ssh forms of one repository are one",
              github_homes.live_repos(d), ["example/wamcore"])
    text = (ROOT / "scripts" / "check_ci_reruns.py").read_text(encoding="utf-8")
    check("no repository is written into the check itself",
          [l for l in text.splitlines() if l.startswith("REPO")], [])


# --- a push that starts a build ----------------------------------------------
def by_hand():
    print(f"\n{BLD}no push of ours starts anything on a hosted runner{OFF}")
    m = load("check_ci_starts_by_hand")
    if m is None:
        check("scripts/check_ci_starts_by_hand.py exists", False, True)
        return
    ok = lambda text: m.judge(text) == []
    hand = "name: x\non:\n  workflow_dispatch:\n    inputs:\n      version:\n        required: true\njobs:\n"
    check("a workflow only a person can start", ok(hand), True)
    check("the short form of the same", ok("on: workflow_dispatch\njobs:\n"), True)
    for label, text in (
        ("a tag", "on:\n  push:\n    tags: ['v*']\n  workflow_dispatch:\njobs:\n"),
        ("a branch", "on:\n  workflow_dispatch:\n  push:\n    branches:\n      - 'platform/**'\njobs:\n"),
        ("every push, in one word", "on: push\njobs:\n"),
        ("a list with one harmless entry", "on: [workflow_dispatch, push]\njobs:\n"),
        ("a list written downwards", "on:\n  - workflow_dispatch\n  - push\njobs:\n"),
        ("a clock", "on:\n  schedule:\n    - cron: '0 0 * * *'\njobs:\n"),
        ("a stranger's pull request", "'on':\n  pull_request_target:\njobs:\n"),
        ("a quoted key", "\"on\": push\njobs:\n"),
        ("a mapping on one line", "on: {push: {branches: [main]}}\njobs:\n"),
        ("no trigger that can be read", "name: x\njobs:\n"),
    ):
        check(f"refused: {label}", ok(text), False)
    check("a comment naming a trigger is not one",
          ok("on:\n  # push: used to be here\n  workflow_dispatch:\njobs:\n"), True)

    rc = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_ci_starts_by_hand.py")],
                        capture_output=True, text=True, encoding="utf-8").returncode
    check("and every workflow in this tree waits for a hand", rc, 0)


# --- what a push does to what is already there --------------------------------
def pushes():
    print(f"\n{BLD}nothing on GitHub is deleted, moved or rewritten by a push{OFF}")
    script = ROOT / "scripts" / "check_github_push.py"
    if not script.is_file():
        check("scripts/check_github_push.py exists", False, True)
        return
    with tempfile.TemporaryDirectory() as d:
        log = pathlib.Path(d) / "pushes.log"
        repo = pathlib.Path(d) / "repo"
        repo.mkdir()

        def git(*a):
            p = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t",
                                "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false",
                                "-c", "tag.gpgsign=false", *a], capture_output=True, text=True)
            return p.stdout.strip()

        def push(*lines, url=HUB, **env):
            p = subprocess.run([sys.executable, str(script), "github", url], cwd=repo,
                               input="".join(f"{l}\n" for l in lines), text=True,
                               capture_output=True, encoding="utf-8",
                               env={**os.environ, "WAM_GITHUB_LOG": str(log), **env})
            return p.returncode

        git("init", "-q", "-b", "main")
        for i in "abcd":
            git("commit", "-q", "--allow-empty", "-m", i)
        c = git("rev-list", "--reverse", "HEAD").split()
        main = lambda new, old: f"refs/heads/main {new} refs/heads/main {old}"
        tag = lambda new, old: f"refs/tags/v0.1.17 {new} refs/tags/v0.1.17 {old}"

        check("main moves forward", push(main(c[1], c[0])), 0)
        check("a new tag, once", push(tag(c[1], ZERO)), 0)
        check("refused: the tag deleted", push(f"(delete) {ZERO} refs/tags/v0.1.17 {c[1]}"), 1)
        check("refused: the tag moved", push(tag(c[2], c[1])), 1)
        check("refused: a branch deleted", push(f"(delete) {ZERO} refs/heads/old {c[1]}"), 1)
        check("refused: main rewritten", push(main(c[0], c[2])), 1)
        check("refused: main over a commit this machine has never seen",
              push(main(c[3], "1" * 40)), 1)
        check("refused: a branch whose name asks for a build",
              push(f"refs/heads/platform/gui-macos {c[1]} refs/heads/platform/gui-macos {ZERO}"), 1)
        check("refused even beside a harmless one", push(main(c[3], c[2]), tag(c[2], c[1])), 1)
        check("the other two homes are not judged",
              [push(tag(c[2], c[1]), url=u) for u in ("git@gitlab.com:WAMCoin/wam-coin.git",
                                                      "git@gitea.com:WAMCoin/wam-coin.git")], [0, 0])
        check("the owner's word lets one through",
              push(tag(c[2], c[1]), WAM_GITHUB_REWRITE="1"), 0)

        print(f"\n{BLD}and a day holds a handful of pushes{OFF}")
        log.unlink()
        rcs = [push(main(c[1], c[0])) for _ in range(8)]
        check("six in a day, and the seventh waits", rcs, [0] * 6 + [1] * 2)
        check("a push that carries nothing is not counted",
              (log.write_text(""), [push() for _ in range(9)], push(main(c[1], c[0])))[1:], ([0] * 9, 0))
        log.write_text("".join(f"{int(time.time()) - 25 * 3600}\n" for _ in range(9)))
        check("yesterday's pushes are yesterday's", push(main(c[1], c[0])), 0)
        log.write_text("not a time\n\n")
        check("a damaged log does not stop work", push(main(c[1], c[0])), 0)

        print(f"\n{BLD}the day itself, replayed{OFF}")
        log.unlink()
        day = [("main and the tag", [main(c[1], c[0]), tag(c[1], ZERO)]),
               ("the tag deleted", [f"(delete) {ZERO} refs/tags/v0.1.17 {c[1]}"]),
               ("the tag again", [tag(c[2], c[1])]),
               ("a branch that builds Windows", [f"refs/heads/platform/gui-windows {c[2]} "
                                                 f"refs/heads/platform/gui-windows {ZERO}"]),
               ("the tag deleted again", [f"(delete) {ZERO} refs/tags/v0.1.17 {c[2]}"]),
               ("the tag a third time", [tag(c[3], c[2])]),
               ("a branch that builds macOS", [f"refs/heads/platform/gui-macos {c[3]} "
                                               f"refs/heads/platform/gui-macos {ZERO}"])]
        check("only the first of its seven steps would have left this machine",
              [push(*lines) for _, lines in day], [0, 1, 1, 1, 1, 1, 1])


def main():
    for part in (reruns, homes, by_hand, pushes):
        part()
    print()
    if failed:
        print(f"{BLD}{RED}  {failed} failed, {passed} passed{OFF}\n")
        return 1
    print(f"{BLD}{GRN}  {passed} passed: ordinary work goes through, that day does not{OFF}\n")
    return 0


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
