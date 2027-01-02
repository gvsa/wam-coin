#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 check_release_homes.py -- the programs must be in more places than one
===============================================================================

     python3 scripts/check_release_homes.py [v0.1.18]

 The three homes held the same source, and the programs built from it lay on
 one machine of ours. Whoever does not compile had one place to download a
 wallet from, and losing one server would have closed it. Since v0.1.18 each
 home's releases page carries the signed files too.

 This reads, without an account, the sha256 that each home gives for each
 file, and compares it with the signed list on the site. Nothing large is
 downloaded. Without a version it asks about the newest one on the site.

 EXIT CODES, this project's convention

     0  every home has every file, and each is the signed one
     1  a home has no entry, lacks a file, or holds a different one
     2  something could not be asked, and nothing was learned about it
===============================================================================
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))

import github_homes  # noqa: E402
import releases  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

GITLAB = "https://gitlab.com/api/v4/projects/WAMCoin%2Fwam-coin"
GITEA = "https://gitea.com/api/v1/repos/WAMCoin/wam-coin"


def fetch_text(url):
    """The text at a URL. LookupError when there is nothing there."""
    req = urllib.request.Request(url, headers={"User-Agent": "wam-release-homes"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise LookupError(url) from None
        raise


def sum_of(digest):
    """'sha256:ab..' as 'ab..', or None when a home gives no sum."""
    return digest.partition(":")[2] if (digest or "").startswith("sha256:") else None


def by_digest(url, fetch):
    """GitHub and Gitea give the sum beside the name."""
    return {a["name"]: sum_of(a.get("digest")) for a in json.loads(fetch(url))["assets"]}


def gitlab(tag, fetch):
    """GitLab's entry is links, and the sums belong to the package they lead to.

    Both are asked: a file that is stored and not linked is not found by a
    reader, and a link alone says nothing about what is behind it. Of two
    uploads under one name the later one is served.
    """
    links = json.loads(fetch(f"{GITLAB}/releases/{tag}"))["assets"]["links"]
    stored = {}
    for package in json.loads(fetch(f"{GITLAB}/packages?package_name=wam-coin&package_version={tag}")):
        files = json.loads(fetch(f"{GITLAB}/packages/{package['id']}/package_files?per_page=100"))
        for f in sorted(files, key=lambda f: f["id"]):
            stored[f["file_name"]] = f["file_sha256"]
    return {l["name"]: stored[l["name"]] for l in links
            if l["name"] in stored
            and l["url"].endswith(f"/packages/generic/wam-coin/{tag}/{l['name']}")}


def signed(tag, fetch):
    """{file: sha256} of everything a release consists of, from the site."""
    base = f"{releases.DOWNLOADS}{tag}/"
    text, signature = fetch(base + "SHA256SUMS"), fetch(base + "SHA256SUMS.asc")
    want = {}
    for line in text.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            want[parts[1].lstrip("*").strip()] = parts[0].lower()
    if not want:
        raise OSError("the signed list is empty")
    for name, body in (("SHA256SUMS", text), ("SHA256SUMS.asc", signature)):
        want[name] = hashlib.sha256(body.encode()).hexdigest()
    return want


def main(argv=None, fetch=fetch_text, github=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    print(f"\n{BLD}the files of the release are in the three homes{OFF}\n")
    try:
        tag = "v" + (argv[0] if argv else releases.published()[1]).lstrip("v")
        want = signed(tag, fetch)
    except (LookupError, OSError, AttributeError) as e:
        print(f"  {YEL}??{OFF}    the signed list on the site could not be read ({e})")
        print(f"\n  {YEL}nothing was compared, and this is not a pass{OFF}\n")
        return 2

    github = github or next(iter(github_homes.live_repos(ROOT)), None)
    homes = [("GitLab", lambda: gitlab(tag, fetch)),
             ("GitHub", lambda: by_digest(f"https://api.github.com/repos/{github}/releases/tags/{tag}", fetch)),
             ("Gitea", lambda: by_digest(f"{GITEA}/releases/tags/{tag}", fetch))]

    bad, unasked = 0, 0
    for name, ask in homes:
        if name == "GitHub" and not github:
            print(f"  {YEL}??{OFF}    {name:<8} this checkout has no GitHub remote to ask")
            unasked += 1
            continue
        try:
            got = ask()
        except LookupError:
            print(f"  {RED}FAIL{OFF}  {name:<8} has no entry for {tag}")
            bad += 1
            continue
        except (OSError, ValueError, TypeError) as e:
            print(f"  {YEL}??{OFF}    {name:<8} could not be asked ({str(e)[:70]})")
            unasked += 1
            continue
        missing = [f for f in want if f not in got]
        silent = [f for f in want if f in got and not got[f]]
        other = [f for f in want if got.get(f) and got[f].lower() != want[f]]
        for f in missing:
            print(f"  {RED}FAIL{OFF}  {name:<8} lacks {f}")
        for f in other:
            print(f"  {RED}FAIL{OFF}  {name:<8} has another {f}: {got[f][:16]}, signed {want[f][:16]}")
        for f in silent:
            print(f"  {YEL}??{OFF}    {name:<8} gives no sum for {f}")
        bad += bool(missing or other)
        unasked += bool(silent)
        if not (missing or other or silent):
            print(f"  {GRN}ok{OFF}    {name:<8} {tag}: {len(want)} files, each the signed one")

    print()
    if bad:
        print(f"  {RED}a reader is told that every home has the release{OFF}")
        print("  docs/RELEASING.md, step 4d, says how the files get there.\n")
        return 1
    if unasked:
        print(f"  {YEL}a home that cannot be asked is not one that agrees{OFF}\n")
        return 2
    print(f"  {GRN}{BLD}three homes and the site hand out the same {tag}{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
