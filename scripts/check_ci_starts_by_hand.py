#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_ci_starts_by_hand.py -- no push of ours starts work on their machines
# ===========================================================================
#
#      python3 scripts/check_ci_starts_by_hand.py
#      python3 scripts/check_ci_starts_by_hand.py --ref <commit>
#
#  A release is built on machines this project owns. GitHub, GitLab and Gitea
#  hold the source, and a push hands them source and nothing to do.
#
#  A workflow that starts on a tag starts again every time the tag moves, and
#  a long build repeated is the burden their terms call disproportionate,
#  whatever it was for. So the only trigger allowed is workflow_dispatch: a
#  person, on the page, once. A pipeline file for any other host is refused
#  outright, because those start on every push.
#
#  It reads text and needs no YAML library, because the pre-push hook runs it
#  with whatever Python it finds. A trigger it cannot read is refused.
#
#  Exit 0 all wait for a hand, 1 one starts by itself, 2 could not look.
# ===========================================================================

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_ci_mining as tree  # noqa: E402  -- the same files, read the same way

ALLOWED = {"workflow_dispatch"}
ON = re.compile(r"""^(?:on|"on"|'on')\s*:\s*(.*)$""")

GRN, RED, BLD, OFF = "\033[32m", "\033[31m", "\033[1m", "\033[0m"


def triggers(text):
    """The names under `on:`, or None when they cannot be read."""
    lines = [re.sub(r"(^|\s)#.*$", "", l).rstrip() for l in text.splitlines()]
    at = [(i, m.group(1)) for i, l in enumerate(lines) if (m := ON.match(l))]
    if len(at) != 1:
        return None
    i, rest = at[0]
    if rest:
        if "{" in rest:
            return None
        return [w.strip(" '\"") for w in rest.strip("[]").split(",") if w.strip(" '\"")]
    names, depth = [], None
    for l in lines[i + 1:]:
        if not l:
            continue
        indent = len(l) - len(l.lstrip())
        if indent == 0 and not l.startswith("-"):
            break
        depth = indent if depth is None else depth
        if indent == depth:
            names.append(l.strip().lstrip("- ").split(":")[0].strip(" '\""))
    return names or None


def judge(text):
    """Why this workflow may not be there. An empty list is a clean one."""
    names = triggers(text)
    if names is None:
        return ["its triggers cannot be read, so nothing says it waits"]
    return [f"it starts by itself on `{n}`" for n in names if n not in ALLOWED]


def main():
    argv = sys.argv[1:]
    ref = argv[1] if len(argv) > 1 and argv[0] == "--ref" else None
    print(f"\n{BLD}does a push of ours start work on somebody else's machine?{OFF}")
    files = tree.ci_files(ref)
    if files is None:
        print(f"  {RED}FAIL{OFF}  git could not list the tree -- this proves nothing\n")
        return 2
    bad = []
    for rel in files:
        if not rel.startswith(".github/workflows/"):
            bad.append((rel, "a pipeline for that host starts on every push"))
            continue
        text = tree.contents(rel, ref)
        bad += [(rel, why) for why in (judge(text) if text is not None
                                       else ["it could not be read"])]
    if bad:
        for rel, why in bad:
            print(f"  {RED}FAIL{OFF}  {rel} -- {why}")
        print("\n        Build on our machines: scripts/build_linux.sh and")
        print("        build_windows.sh need no runner. docs/HOSTING_RULES.md\n")
        return 1
    print(f"  {GRN}ok{OFF}    {len(files)} workflow(s), each waits for a person\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(2)
