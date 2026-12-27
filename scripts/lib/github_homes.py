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
# ===========================================================================

import re
import subprocess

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
