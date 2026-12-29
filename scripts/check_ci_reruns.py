#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_ci_reruns.py -- a failing job is diagnosed, not run again
# ===========================================================================
#
#      python3 scripts/check_ci_reruns.py            # asks GitHub
#      python3 scripts/check_ci_reruns.py --offline  # says so and stops
#
#  WHY THIS EXISTS
#
#  The account suspended on 2026-10-29 was the second, and unlike the first
#  it came with no message and no reason. This repository recorded that gap
#  honestly and then, on 2026-10-31, filled it with a guess.
#
#  The founder supplied the actual answer, because he watched it happen: a
#  workflow was started, it failed, and it was started again. Once, twice,
#  three times. Not a build that was forbidden -- a build that was repeated.
#
#  GitHub's own terms name it, fourth in the Actions list:
#
# wam:quote-begin
#      Any activity that places a burden on our servers, where that burden is
#      disproportionate to the benefits provided to users
# wam:quote-end
#
#  A failed run repeated without a change between is exactly that. Nothing
#  new is produced, their machines are spent, and an abuse detector counts
#  runs and cannot see an intention.
#
#  THE RULE THIS ENFORCES
#
#  A failing job is read, reproduced on our own machine, fixed, and only then
#  run again. One retry for a genuine flake is a retry. The third run of the
#  same workflow against the same commit is the pattern that cost an account.
#
#  AND THE THIRD IN ONE DAY, WHATEVER THE COMMIT
#
#  The count was per commit and nothing else, so a tag deleted and pushed again
#  on a new commit was one run each time. Six builds in a day passed this check
#  that way. Their machines are spent the same whether the commit moved or not.
#
#  WHAT IT CANNOT DO
#
#  It cannot stop the click. It counts what already happened, which is the
#  only thing an API can see, and it is in the sweep so the count is read
#  before the next release rather than after the next suspension. The part
#  that prevents is not code: it is that a build is proved locally first --
#  scripts/build_linux.sh, build_windows.sh and the test scripts all run
#  without a runner.
#
#  Exit 0 all good, 1 the pattern is present, 2 the question could not be
#  asked -- which is never the same as an answer.
# ===========================================================================

import collections
import datetime
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import github_homes  # noqa: E402  -- needs the path above

# Two runs of one workflow against one commit is a retry. Three is the thing
# that was being done when the account went.
LIMIT = 2
A_DAY = datetime.timedelta(hours=24)

GRN, RED, YLW, BLD, OFF = "\033[32m", "\033[31m", "\033[33m", "\033[1m", "\033[0m"


def repos():
    """The GitHub repositories this checkout pushes to, asked of git itself.

    This was a constant, and it went on naming a home the project had left.
    A repository that is gone answers nothing, so every push was told the
    question could not be asked -- about an account nobody was using.
    """
    return github_homes.live_repos(ROOT)


def runs(repo):
    """The last hundred workflow runs, or None if they cannot be asked for.

    One request. A guard on how much this project asks of GitHub does not walk
    every page it holds, and the pattern it looks for is in the newest.

    subprocess.run RAISES when the binary is not there. It does not come back
    with a non-zero status, so "gh is missing" -- which the message in main()
    has named since this check was written -- was never reached by the thing
    it describes.

    On 2026-11-05 the sweep was run on US-east, where gh is not installed. The
    traceback killed the script, the sweep read exit 1, and the row printed

        a failure is read, not repeated    FAIL

    which says a failing workflow is being started over and over. That is the
    pattern that cost an account on 29 October. Nothing had been measured.
    A false alarm on this row in particular is how the true one gets ignored.

    The timeout is the same lesson one step further on. TimeoutExpired is a
    SubprocessError, so both ways of failing to ask arrive here as None, and
    main() turns None into exit 2 -- "could not run", which the sweep reports
    as such instead of counting it a failure.

    check_components.py, one file away, has asked gh this way all along.
    """
    try:
        p = subprocess.run(
            ["gh", "api",
             f"repos/{repo}/actions/runs?per_page=100",
             "--jq", ".workflow_runs[] | {name, head_sha, conclusion, created_at}"],
            capture_output=True, text=True, timeout=30,
            encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    out = []
    for line in p.stdout.splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                return None
    return out


def crowded(data):
    """[(workflow, how many, the day it began)] for every third run in a day."""
    by = collections.defaultdict(list)
    for r in data:
        by[r["name"]].append(datetime.datetime.fromisoformat(
            r["created_at"].replace("Z", "+00:00")))
    out = []
    for name, times in sorted(by.items()):
        times.sort()
        most, began = max((sum(1 for u in times if t <= u < t + A_DAY), t) for t in times)
        if most > LIMIT:
            out.append((name, most, began.date().isoformat()))
    return out


def judge(repo, data):
    """Print what one repository's runs say. True when the pattern is there."""
    if not data:
        print(f"  {GRN}ok{OFF}    nothing has ever run on {repo}")
        return False
    per = collections.Counter((r["name"], r["head_sha"]) for r in data)
    heavy = sorted(((n, sha, c) for (n, sha), c in per.items() if c > LIMIT),
                   key=lambda t: -t[2])
    days = crowded(data)
    failed = sum(1 for r in data if r.get("conclusion") == "failure")
    print(f"  {GRN}ok{OFF}    {repo}: {len(data)} run(s) seen, {failed} of them failed")
    for name, sha, c in heavy[:8]:
        print(f"  {RED}FAIL{OFF}  {c:>3} runs of {name} on one commit, {sha[:7]}")
    for name, c, day in days[:8]:
        print(f"  {RED}FAIL{OFF}  {c:>3} runs of {name} within 24 hours, from {day}")
    return bool(heavy or days)


def main():
    print(f"\n{BLD}is a failing job being run again instead of read?{OFF}")

    if "--offline" in sys.argv or os.environ.get("WAM_CI_OFFLINE"):
        print(f"  {YLW}skipped{OFF}  offline, so GitHub was not asked")
        print()
        return 2

    found, unasked = False, []
    where = repos()
    for repo in where:
        data = runs(repo)
        if data is None:
            unasked.append(repo)
        else:
            found = judge(repo, data) or found

    if found:
        print()
        print("        A repeated run spends their machines and that is the")
        print("        burden their terms call disproportionate. Read the log,")
        print("        reproduce it here, fix it, then run it once.")
        print()
        return 1
    if unasked or not where:
        print(f"  {YLW}!!{OFF}    GitHub could not be asked"
              f"{' about ' + ', '.join(unasked) if unasked else ''} -- gh is missing,")
        print(f"          unauthenticated, the network is down, or no remote here "
              f"is on GitHub.")
        print(f"          Nothing here says the pattern is absent.")
        print()
        return 2

    print(f"\n  {GRN}{BLD}a failure here is read, not repeated{OFF}\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(2)
