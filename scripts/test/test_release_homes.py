#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_release_homes.py -- does the check see a home that lacks a file?
===============================================================================

     python3 scripts/test/test_release_homes.py

 check_release_homes.py is asked about three homes that exist only here. No
 network is used.
"""

import contextlib
import copy
import hashlib
import io
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts" / "lib")]

import check_release_homes as C  # noqa: E402

TAG = "v9.9.9"
COIN, MINER = f"wam-coin-{TAG}-x86_64-linux-gnu.tar.gz", f"wam-miner-{TAG}-x86_64-linux-gnu.tar.gz"
LIST = f"{'a' * 64}  {COIN}\n{'b' * 64}  {MINER}\n"
SIGNATURE = "-----BEGIN PGP SIGNATURE-----\n"
SUMS = {COIN: "a" * 64, MINER: "b" * 64,
        "SHA256SUMS": hashlib.sha256(LIST.encode()).hexdigest(),
        "SHA256SUMS.asc": hashlib.sha256(SIGNATURE.encode()).hexdigest()}

SITE = f"https://wamcoin.org/downloads/{TAG}/"
GITLAB = "https://gitlab.com/api/v4/projects/WAMCoin%2Fwam-coin"
GITHUB = f"https://api.github.com/repos/an-owner/a-repository/releases/tags/{TAG}"
GITEA = f"https://gitea.com/api/v1/repos/WAMCoin/wam-coin/releases/tags/{TAG}"


def world():
    """Every address the check asks, and what it answers when all is well."""
    assets = [{"name": n, "digest": "sha256:" + h} for n, h in SUMS.items()]
    return {
        SITE + "SHA256SUMS": LIST,
        SITE + "SHA256SUMS.asc": SIGNATURE,
        f"{GITLAB}/releases/{TAG}": {"assets": {"links": [
            {"name": n, "url": f"{GITLAB}/packages/generic/wam-coin/{TAG}/{n}"} for n in SUMS]}},
        f"{GITLAB}/packages?package_name=wam-coin&package_version={TAG}": [{"id": 7, "version": TAG}],
        f"{GITLAB}/packages/7/package_files?per_page=100": [
            {"id": i, "file_name": n, "file_sha256": h} for i, (n, h) in enumerate(SUMS.items())],
        GITHUB: {"assets": copy.deepcopy(assets)},
        GITEA: {"assets": copy.deepcopy(assets), "draft": False},
    }


def ask(answers):
    """(exit code, what was printed) for a world that answers like this."""
    def fetch(url):
        if url not in answers:
            raise LookupError(url)
        if isinstance(answers[url], Exception):
            raise answers[url]
        return answers[url] if isinstance(answers[url], str) else json.dumps(answers[url])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = C.main([TAG], fetch=fetch, github="an-owner/a-repository")
    return code, out.getvalue()


failed = 0


def case(what, answers, code, *words):
    global failed
    got, text = ask(answers)
    missing = [w for w in words if w not in text]
    if got == code and not missing:
        print(f"  ok    {what}")
    else:
        failed += 1
        print(f"  FAIL  {what}: exit {got}, expected {code}; not said: {missing}\n{text}")


case("three homes with every file pass", world(), 0)

w = world()
w[GITEA]["assets"] = [a for a in w[GITEA]["assets"] if a["name"] != MINER]
case("a home that lacks one file is named, and the file", w, 1, "Gitea", MINER)

w = world()
w[GITHUB]["assets"][0]["digest"] = "sha256:" + "c" * 64
case("a file that is not the signed one", w, 1, "GitHub", COIN)

w = world()
del w[f"{GITLAB}/releases/{TAG}"]
case("a home with no entry for the release", w, 1, "GitLab", "no entry")

w = world()
w[f"{GITLAB}/releases/{TAG}"]["assets"]["links"].pop(0)
case("a file that is stored and not shown to a reader", w, 1, "GitLab", COIN)

w = world()
w[f"{GITLAB}/packages/7/package_files?per_page=100"].append(
    {"id": 99, "file_name": COIN, "file_sha256": "c" * 64})
case("a second upload under the same name is the one that is served", w, 1, "GitLab", COIN)

w = world()
w[GITEA] = OSError("timed out")
case("a home that does not answer is not one that agrees", w, 2, "Gitea")

w = world()
w[GITEA] = OSError("timed out")
w[GITHUB]["assets"].pop()
case("and it does not hide a file another home lacks", w, 1, "GitHub", "SHA256SUMS.asc")

w = world()
w[GITHUB]["assets"][0]["digest"] = None
case("a home that gives no sum was not compared", w, 2, "GitHub", COIN)

w = world()
w[SITE + "SHA256SUMS"] = OSError("no route")
case("without the signed list nothing was compared", w, 2)

print()
print(f"  {failed} failed" if failed else "  the check sees what it is for")
sys.exit(1 if failed else 0)
