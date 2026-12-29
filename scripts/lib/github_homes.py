# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  github_homes.py -- which GitHub repository this checkout really pushes to
# ===========================================================================
#
#  A check that guards an account has to ask about that account. The name was
#  a constant once, and it outlived the home it named: the question went to a
#  repository that no longer answers, and "could not be asked" is what the
#  check said on every push after that.
#
#  git already knows the answer, because it is where git push goes.
#
#  AND THE NAMES THAT ARE GONE
#
#  A link to a lost account answers 404 to everybody, and always will. LOST is
#  the one list of them, and scripts/check_channels.py refuses a link to one
#  everywhere but in the posts already sent.
# ===========================================================================

import re
import subprocess

import quoted

LOST = ("wam-coin-official", "wamcoin-core-dev", "wamcoin-core", "wamcore-dev",
        "wamcoin-Project", "wam-coin")

_NAMES = "|".join(map(re.escape, LOST))
_DEAD = re.compile(
    # in an address: a page, a raw file, the API, a badge, a git remote
    rf"(?:github(?:usercontent)?\.com[/:]|api\.github\.com/repos/"
    rf"|/github/(?:[a-z]+/)+)({_NAMES})(?![\w-])"
    # or as owner/repository, the way a tool is told
    rf"|(?<![\w./-])({_NAMES})/"
    rf"(?:wamcore|wam-coin|wam-blockchain-core|coins|slips"
    rf"|blockchain-configuration-files)(?![\w-])", re.I)


def dead_links(text):
    """[(line number, name)] for every place that sends a reader to one.

    Naming a lost account is allowed. Pointing at it is not, unless the line
    is marked as a quotation; scripts/lib/quoted.py says how.
    """
    return [(n, m.group(1) or m.group(2))
            for n, line in quoted.unquoted_lines(text)
            for m in _DEAD.finditer(line)]

URL = re.compile(r"(?:^|@|//)github\.com[:/]+([\w.-]+/[\w.-]+?)(?:\.git)?/?$")


def repo_of(url):
    """'owner/name' if the URL is on github.com itself, else None."""
    m = URL.search((url or "").strip())
    return m.group(1) if m else None


def live_repos(root):
    """Every GitHub repository this checkout pushes to, each named once."""
    try:
        out = subprocess.run(["git", "-C", str(root), "remote", "-v"],
                             capture_output=True, text=True)
    except OSError:
        return []
    found = []
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == "(push)":
            repo = repo_of(parts[1])
            if repo and repo not in found:
                found.append(repo)
    return found
