#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
Pointing at a GitHub name that is gone is refused; naming one is not.

    python3 scripts/test/test_dead_links.py

scripts/check_channels.py asks this of every tracked file. Here the question
itself is tested, with each lost name in each shape a link takes.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import github_homes  # noqa: E402

GRN, RED, OFF = "\033[32m", "\033[31m", "\033[0m"
MARK = "wam:quote-" + "line"

POINTS = [
    "https://github.com/{}/wamcore",
    "see github.com/{}.",
    "git clone git@github.com:{}/wam-coin.git",
    "https://raw.githubusercontent.com/{}/wamcore/main/SECURITY.md",
    "https://api.github.com/repos/{}/wamcore/releases?per_page=5",
    "![b](https://img.shields.io/github/v/release/{}/wamcore)",
    'REPO="{}/wamcore"',
    "gh release view v0.1.9 --repo {}/wam-coin",
]
MENTIONS = [
    "the account {} is gone",
    "`{}` was the first of them",
    "https://github.com/{}/wamcore answered 404   # " + MARK,
    "https://gitlab.com/{}-elsewhere/x",
]
# Ours today, and paths that only look like one.
ALIVE = [
    "https://github.com/WAMcoin-official/wamcore",
    "https://gitlab.com/WAMCoin/wam-coin/-/blob/main/README.md",
    "https://gitea.com/WAMCoin/wam-coin",
    "git clone https://gitlab.com/WAMCoin/wam-coin.git && cd wam-coin/scripts",
    "/home/user/wam-coin/wamcore",
    "github.com/wam-coin-fans/wamcore",
]

failed = 0


def expect(text, want):
    global failed
    got = [name.lower() for _, name in github_homes.dead_links(text)]
    good = got == want
    failed += not good
    print(f"  {GRN + 'ok' if good else RED + 'FAIL'}{OFF}    {text[:78]}"
          + ("" if good else f"   found {got}, wanted {want}"))


print("\npointing at a name that is gone is refused, naming it is not\n")
for name in github_homes.LOST:
    for text in POINTS:
        expect(text.format(name), [name.lower()])
    for text in MENTIONS:
        expect(text.format(name), [])
for text in ALIVE:
    expect(text, [])

print()
if failed:
    print(f"  {RED}{failed} failed{OFF}\n")
    sys.exit(1)
print(f"  {GRN}{len(github_homes.LOST) * (len(POINTS) + len(MENTIONS)) + len(ALIVE)}"
      f" passed{OFF}\n")
