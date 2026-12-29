#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_one_mac_build.py -- however long it waits, a Mac is built on once
===============================================================================

     python3 scripts/test/test_one_mac_build.py

 GitHub drops a job that was given no Mac within fifteen minutes. So
 .github/workflows/platform-build.yml waits in turns: a turn begins only when
 the one before it was given no machine. If that condition is wrong in one
 direction, a build that failed is built again by itself, seven times over, on
 machines that are not ours. If it is wrong in the other, the turns are there
 and none of them ever begins.

 Neither can be tried without asking GitHub for eight Macs. So the conditions
 are read out of the file, as they are written there, and played through every
 way a turn can end.

     exit 0  one build at the most, and no turn is wasted
     exit 1  the turns are not what they are said to be
     exit 2  the check could not run
===============================================================================
"""

import json
import pathlib
import re
import sys

try:
    import yaml
except ImportError:
    print("  ??    PyYAML is not here, so the workflow could not be read")
    sys.exit(2)

FILE = pathlib.Path(__file__).resolve().parents[2] / ".github/workflows/platform-build.yml"
GRN, RED, OFF = "\033[32m", "\033[31m", "\033[0m"
failed = 0


def check(label, got, want):
    global failed
    if got == want:
        print(f"  {GRN}ok{OFF}    {label}")
    else:
        failed += 1
        print(f"  {RED}FAIL{OFF}  {label}\n          got {got}, not {want}")


jobs = yaml.safe_load(FILE.read_text(encoding="utf-8"))["jobs"]
turns = [name for name, job in jobs.items() if str(job.get("runs-on", "")).startswith("macos")]


def begins(name, needs, stopped):
    """Whether GitHub would begin this job, by the words in the file."""
    words = jobs[name].get("if")
    if words is None:                    # with no condition, what it needs must have passed
        return not stopped and all(needs[n]["result"] == "success" for n in needs_of(name))
    words = re.fullmatch(r"\s*\$\{\{(.*)\}\}\s*", str(words), re.S).group(1)
    words = re.sub(r"fromJSON\('(.*?)'\)", lambda m: repr(json.loads(m.group(1))), words)
    words = re.sub(r"needs\.(\w+)\.outputs\.(\w+)", r"N['\1']['outputs'].get('\2', '')", words)
    words = re.sub(r"needs\.(\w+)\.result", r"N['\1']['result']", words)
    words = re.sub(r"!(?!=)", " not ", words).replace("&&", " and ").replace("||", " or ")
    return bool(eval(" ".join(words.split()), {"__builtins__": {}}, {
        "N": needs, "cancelled": lambda: stopped, "contains": lambda many, one: one in many}))


def needs_of(name):
    needs = jobs[name].get("needs") or []
    return [needs] if isinstance(needs, str) else needs


# How a turn can end: what `needs` says of it afterwards, and whether a Mac was at work.
NO_MAC = ("abandoned", {}, 0)            # as a dependent job has read it
NO_MAC_2 = ("cancelled", {}, 0)          # as the documentation has it
BUILT = ("success", {"machine": "yes"}, 1)
BROKE = ("failure", {"machine": "yes"}, 1)
LOST = ("failure", {}, 1)                # the machine went away and said nothing
TOO_LONG = ("cancelled", {"machine": "yes"}, 1)


def play(ends, version_ok=True, stopped_after=None):
    """The turns that began, and the Macs that were put to work."""
    needs = {"before": {"result": "success" if version_ok else "failure", "outputs": {}}}
    began = macs = 0
    for i, name in enumerate(turns):
        if begins(name, needs, stopped_after is not None and i >= stopped_after):
            result, outputs, mac = ends[min(began, len(ends) - 1)]
            began, macs = began + 1, macs + mac
        else:
            result, outputs = "skipped", {}
        needs[name] = {"result": result, "outputs": outputs}
    return began, macs


print("\na Mac is built on once, however long it waits")
check("there are eight turns", len(turns), 8)
check("each waits for the one before it, so no two are ever at once",
      [needs_of(t) for t in turns], [["before"]] + [["before", t] for t in turns[:-1]])
check("every turn does the same work, on the same kind of machine",
      [t for t in turns if (jobs[t]["steps"], jobs[t]["runs-on"], jobs[t]["timeout-minutes"], jobs[t].get("outputs"))
       != (jobs[turns[0]]["steps"], "macos-latest", 240, jobs[turns[0]].get("outputs"))], [])
first = jobs[turns[0]]["steps"][0]
check("the first thing a machine does is say that it was given",
      (first.get("id"), first.get("run"), jobs[turns[0]].get("outputs")),
      ("machine", 'echo "given=yes" >> "$GITHUB_OUTPUT"', {"machine": "${{ steps.machine.outputs.given }}"}))

check("a machine at once: one turn, one build", play([BUILT]), (1, 1))
check("none, none, then one: three turns, one build", play([NO_MAC, NO_MAC_2, BUILT]), (3, 1))
check("only the last turn is given one: eight turns, one build", play([NO_MAC] * 7 + [BUILT]), (8, 1))
check("no Mac all morning: eight turns, no build, and then it stops", play([NO_MAC]), (8, 0))
check("a build that fails is not built again", play([BROKE]), (1, 1))
check("nor one that fails after a wait", play([NO_MAC, BROKE]), (2, 1))
check("nor one whose machine was lost", play([NO_MAC, LOST]), (2, 1))
check("nor one that ran out of time", play([TOO_LONG]), (1, 1))
check("the wrong version asks for no Mac", play([BUILT], version_ok=False), (0, 0))
check("stopped by hand, no further turn begins", play([NO_MAC], stopped_after=2), (2, 0))

print()
sys.exit(1 if failed else 0)
