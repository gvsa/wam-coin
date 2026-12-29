#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  consensus_floor.py -- the oldest release a node may run and still be valid
# ===========================================================================
#
#      python3 scripts/consensus_floor.py
#      python3 scripts/consensus_floor.py --explain
#
#  WHY THIS EXISTS
#
#  check_peer_versions.py asked whether every independent operator was on the
#  newest release, and warned that anyone older "will reject every valid
#  block and fork off at height 1".
#
#  That was true when the newest release was the one that changed consensus.
#  It stopped being true the moment v0.1.6 shipped -- a miner fix that
#  touches no consensus rule -- and within an hour of upgrading our own nodes
#  the check was telling us that a node on v0.1.5 would be thrown off the
#  network. v0.1.5 is correct and will stay correct.
#
#  A launch-critical warning that cries wolf is worse than none. The next
#  person to read it is an operator who did exactly the right thing and is
#  being told it was not enough.
#
#  HOW THE ANSWER IS FOUND
#
#  Not from a constant somebody has to remember to bump -- this project has
#  been bitten three separate times by one fact living in two places. It is
#  derived from the repository:
#
#    for each tag, newest first, read the consensus values out of
#    src/wam/chainparams.cpp and src/wam/wam-params.h at that tag; the floor
#    is the newest tag whose values differ from the tag before it.
#
#  Comments, whitespace and anything that is not a consensus value are
#  stripped first, so reformatting a file or rewriting a comment cannot move
#  the floor. Only the values can.
# ===========================================================================

import argparse
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts" / "lib"))

import releases  # noqa: E402  -- needs the path above
from cpp_text import class_body, squeeze, strip_comments, strip_literals  # noqa: E402

CHAINPARAMS = "src/wam/chainparams.cpp"
PARAMS = "src/wam/wam-params.h"

# EVERY STATEMENT OF A SHARED NETWORK COUNTS, BUT FOR THOSE NAMED IN NOT_A_RULE.
#
# This was a list of what to look for, and what nobody had thought of was missed
# in silence: all of the first block's settings but its nonce, a port given by
# name, and a checkpoint, which docs/CHECKPOINTS.md says is seen here. Read this
# way round, a setting that did not exist when this was written is a change until
# somebody says here why it is none.
#
# How the first block is put together is in functions above the networks, and
# they are not read: its hash is asserted in each network, and no program can be
# built without its assertions.
ADDRESSES = r'WAM_(?:FOUNDER|TREASURY)_ADDRESS_(?:MAINNET|TESTNET)\s*=\s*"[^"]*"'

# Whoever runs regtest mines its block 1, so no rule there can put a node on the
# wrong side of a chain that somebody else is on. The other is never started.
NOT_SHARED = ("CRegTestParams", "CUnusedNetParams")

# Two nodes that differ in one of these accept the same blocks. Counting one is
# not harmless: v0.1.8 set the testnet's nMinimumChainWork, which moved this
# floor, and the release could not go out without telling every operator that an
# update was required which nobody needed.
NOT_A_RULE = {
    "consensus.nMinimumChainWork": "how much work a header chain shows before a new node follows it; "
                                   "scripts/check_min_chain_work.py watches it",
    "vSeeds": "where a node looks for its first peers",
    "vFixedSeeds": "the same, written as addresses",
    "nPruneAfterHeight": "how much disk a pruned node keeps",
    "m_assumed_blockchain_size": "how much disk the wallet says it will need",
    "m_assumed_chain_state_size": "the same, for the coins",
    "chainTxData": "the progress shown while a node catches up",
    "fDefaultConsistencyChecks": "how often a node checks itself",
    "m_is_mockable_chain": "whether a test may set the clock",
}

# wam-params.h is nothing but consensus numbers, so every definition counts, to
# its semicolon: the unlock times and the genesis phrase take several lines.
#
# This was a pattern for `static const` and for a line that begins `constexpr`,
# in a file where every number is `static constexpr`. It saw the include guard
# and nothing else, at every tag, until v0.1.18: a release that moved the
# halving or the treasury's share would have been told it changed no rule. None
# had. The only change it missed was v0.1.1's, before there was a chain.
PARAMS_PATTERN = r'^[ \t]*(?:(?:static|inline)\s+)*(?:constexpr|const)\b[^;]*;'

# What is no rule there: how a wallet derives an address, how an amount is
# printed, the port a program asks on its own machine, and the private chain
# nobody shares.
NOT_A_PARAMS_RULE = re.compile(r"\bWAM_(?:BIP44_COIN_TYPE|DECIMALS|\w+_RPC_PORT|REGTEST_\w+)\b")

# A rule that was written down with the value it already had is no change either.
#
# enforce_BIP94 was read in three places and set by no network, and every
# program released until then read false. v0.1.12 says false for mainnet and
# testnet, so a v0.1.11 node and a v0.1.12 node accept the same blocks. It is
# left out while it has the value below, and for no other: `true` always counts,
# at whatever tag, so nothing has to be remembered at the next one.
ASSIGNED_NOT_CHANGED = {
    "enforce_BIP94": "false",
}


def git(*args):
    r = subprocess.run(["git", "-C", str(REPO), *args],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def ver_tuple(tag):
    return tuple(int(x) for x in re.findall(r"\d+", tag.lstrip("v")))


def tags():
    out = git("tag", "-l", "v*") or ""
    return sorted((t.strip() for t in out.split("\n") if t.strip()),
                  key=ver_tuple)


def statements(chainparams):
    """(network, statement) for all that a shared network's class says, with the
    comments gone and the spacing made one."""
    code = strip_comments(chainparams)
    shape = strip_literals(code)            # as long as code, and no ; or } inside a string
    for m in re.finditer(r"^class\s+(C\w*Params)\b[^;{]*\{", shape, re.M):
        if m.group(1) in NOT_SHARED:
            continue
        at, end = m.end(), m.end() + len(class_body(shape, m.end() - 1))
        while at < end:
            stop = shape.find(";", at, end)
            stop = end if stop < 0 else stop
            # What opens the class and its constructor, and what closes them, says nothing.
            said = re.sub(r"^(?:(?:public|protected|private):|\w+Params\(\)\{|\})+", "", squeeze(code[at:stop]))
            if said:
                yield m.group(1), said
            at = stop + 1


def fingerprint_text(chainparams, params, tag=None):
    """Every consensus value in those two files, normalised, in a stable
    order. Separated from the git plumbing so the same definition serves the
    local walk below and the over-the-network comparison install.sh makes --
    two places asking 'did consensus change' must not answer differently.

    Each is kept with the network it is set for. Without that, a value one
    network has hides the same value set in another: enforce_BIP94 is true on
    regtest, and turning it on for mainnet would have added nothing new."""
    if chainparams is None or params is None:
        return None

    values = []
    for net, said in statements(chainparams):
        name = re.match(r"[\w.]*", said).group(0)
        if any(name == n or name.startswith(n + ".") for n in NOT_A_RULE):
            continue
        # Still the value it had before it was written down: ASSIGNED_NOT_CHANGED.
        if any(said == f"consensus.{f}={v}" for f, v in ASSIGNED_NOT_CHANGED.items()):
            continue
        values.append(f"{net}: {said}")
    rules = [squeeze(m) for m in re.findall(PARAMS_PATTERN, strip_comments(params), re.M)]
    if not values or not rules:
        return None                 # a file it cannot read has not stayed the same
    values += [squeeze(m) for m in re.findall(ADDRESSES, strip_comments(chainparams))]
    values += [r for r in rules if not NOT_A_PARAMS_RULE.search(r)]

    return "\n".join(sorted(set(values)))


def fingerprint(tag):
    """Every consensus value at that tag, read from this repository."""
    return fingerprint_text(git("show", f"{tag}:{CHAINPARAMS}"),
                            git("show", f"{tag}:{PARAMS}"), tag)


def fetch_tag(tag):
    """The two consensus files at a tag, read from where they are published
    rather than from here. A checkout that is behind has tags that are behind
    too, so it cannot answer this question about itself."""
    return releases.file_at(tag, CHAINPARAMS), releases.file_at(tag, PARAMS)


def floor():
    """(tag, reason) -- the newest tag at which consensus changed."""
    ts = tags()
    if not ts:
        return None, "the repository has no version tags"

    prints = {}
    for t in ts:
        prints[t] = fingerprint(t)

    usable = [t for t in ts if prints[t] is not None]
    if not usable:
        return None, "no tag has readable consensus files"

    for i in range(len(usable) - 1, 0, -1):
        if prints[usable[i]] != prints[usable[i - 1]]:
            return usable[i], f"consensus values last changed in {usable[i]}"

    return usable[0], f"consensus has not changed since {usable[0]}"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--explain", action="store_true",
                    help="show what changed at the floor, and at every tag")
    ap.add_argument("--compare-remote", nargs=2, metavar=("TAG_A", "TAG_B"),
                    help="fetch both published tags and say whether any "
                         "consensus value differs between them; exit 2 if it "
                         "does, 0 if not, 1 if they could not be read")
    args = ap.parse_args()

    # Asked by install.sh, from a clone whose own tags may be out of date.
    # A MANDATORY marker in the release notes is the fast answer, but it
    # depends on somebody having written it -- and the one consensus release
    # this project has made, v0.1.5, was published without one. This derives
    # the answer from the files instead, so the guard holds even when the
    # marker is missing.
    if args.compare_remote:
        a, b = args.compare_remote
        # The tag is passed here too, or install.sh's over-the-network
        # comparison and the local walk would answer differently about the
        # same pair -- which is the one thing fingerprint_text exists to
        # prevent.
        fa = fingerprint_text(*fetch_tag(a), tag=a)
        fb = fingerprint_text(*fetch_tag(b), tag=b)
        if fa is None or fb is None:
            print("unreadable")
            return 1
        if fa == fb:
            print("same")
            return 0
        print("differs")
        sa, sb = set(fa.split("\n")), set(fb.split("\n"))
        for line in sorted(sb - sa):
            print(f"  + {line[:100]}")
        for line in sorted(sa - sb):
            print(f"  - {line[:100]}")
        return 2

    tag, reason = floor()
    if tag is None:
        print(reason, file=sys.stderr)
        return 1

    if not args.explain:
        print(tag)
        return 0

    print(f"\n  consensus floor: {tag}")
    print(f"  {reason}\n")
    ts = tags()
    prev = None
    for t in ts:
        f = fingerprint(t)
        if f is None:
            print(f"    {t:<8} (consensus files not present)")
        elif prev is None:
            print(f"    {t:<8} first tag with consensus values")
        elif f != prev:
            a, b = set(prev.split("\n")), set(f.split("\n"))
            for line in sorted(b - a):
                print(f"    {t:<8} + {line[:88]}")
            for line in sorted(a - b):
                print(f"    {t:<8} - {line[:88]}")
        else:
            print(f"    {t:<8} unchanged")
        if f is not None:
            prev = f
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
