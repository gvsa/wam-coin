#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_ci_mining.py -- nothing of ours hashes on somebody else's machine
# ===========================================================================
#
#      python3 scripts/check_ci_mining.py
#
#  WHY THIS EXISTS
#
#  On 2026-09-24 a step in platform-build.yml mined two regtest blocks on a
#  GitHub runner. The account was suspended within the hour, and with it went
#  the repository, every release download, raw.githubusercontent.com and
#  wamcoin.org -- all 404 to the public, on a release day.
#
#  The chain was worthless and the intent was a correctness proof. Neither is
#  visible to an abuse detector, and GitHub's terms forbid mining on their
#  runners whatever the chain is worth.
#
#  The step was changed the same day: `--check` builds a block and hashes
#  nothing, `--solo` mines and runs only on hardware this project owns. That
#  fix has held for five weeks and nothing enforces it. One `--solo` typed
#  back into a workflow by somebody who does not know this story, and the
#  third account goes the way of the first.
#
#  WHAT THIS IS NOT
#
#  It is NOT an objection to building on hosted CI. Building is what CI is
#  for, every serious project does it, and this project did it for v0.1.8
#  through v0.1.12 without trouble. The line is not between our machines and
#  theirs -- it is between work and PROOF OF WORK.
#
#  On 2026-10-31 that distinction was lost here: an unexplained suspension was
#  read as "builds caused it", a rule was built on the reading, and the whole
#  release pipeline was nearly deleted. The answer was in this repository the
#  whole time, written in the comment above the very step that caused it.
#
#  WHERE IT LOOKS
#
#  Every CI definition, not only GitHub's. The repository is published at
#  three companies and any of them can be given a pipeline; a guard that
#  reads one vendor's directory is a guard against one vendor.
#
#  COMMENTS ARE NOT STEPS
#
#  These files explain the incident at length, so they are full of the words
#  this check looks for. Whole-line comments are stripped before the search,
#  and the `wam:quote-` marks are honoured for anything else -- a check that
#  fires on the paragraph explaining why it exists is a check that gets
#  deleted.
#
#  Exit 0 all good, 1 something would hash on a runner, 2 it could not run.
# ===========================================================================

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import quoted  # noqa: E402  -- needs the path above

GRN, RED, YLW, BLD, OFF = "\033[32m", "\033[31m", "\033[33m", "\033[1m", "\033[0m"

# Any vendor's pipeline, because the repository lives at three companies.
CI_GLOBS = (
    ".github/workflows/*.yml", ".github/workflows/*.yaml",
    ".gitea/workflows/*.yml", ".gitea/workflows/*.yaml",
    ".forgejo/workflows/*.yml", ".forgejo/workflows/*.yaml",
    ".gitlab-ci.yml", ".gitlab/ci/*.yml",
    ".woodpecker.yml", ".woodpecker/*.yml",
    ".circleci/config.yml", "azure-pipelines.yml", "Jenkinsfile",
    ".drone.yml", ".travis.yml", "appveyor.yml",
)

# Each is a way to compute proof of work, or to tell a node to.
#
# `--solo` is ours. The generate RPCs are Core's, and a workflow calling one
# is mining on the runner whichever binary it uses. The third group is the
# off-the-shelf miners an intruder would reach for, which is a different
# problem with the same ending: the account.
HASHES = (
    (r"--solo\b", "--solo mines; CI gets --check, which hashes nothing"),
    (r"\bgeneratetoaddress\b", "generatetoaddress mines blocks"),
    (r"\bgeneratetodescriptor\b", "generatetodescriptor mines blocks"),
    (r"\bsetgenerate\b", "setgenerate mines blocks"),
    (r"(?<![-\w])-generate\b", "-generate mines blocks"),
    (r"\b(?:xmrig|cpuminer|ethminer|nbminer|t-rex|lolminer)\b",
     "that is a miner, and not one of ours"),
)

# THE MINER MAY BE NAMED. IT MAY NOT BE RUN WITHOUT A HARMLESS FLAG.
#
# The first version of this matched the word anywhere on a line, and on its
# first run it reported six findings, every one of them a filename:
#
# wam:quote-begin
#     ls -l bin/wam-miner.exe
#     for n in wamd wam-cli wam-miner; do
#     for a in out/release/wam-miner-*.tar.gz
# wam:quote-end
#
# Packaging steps naming an artefact. That is the mention-against-use fault
# this repository keeps a library for, committed inside a guard written about
# not repeating mistakes -- caught by running it rather than by trusting it.
#
# An invocation is the name followed by whitespace and a flag. A filename is
# followed by a quote, a semicolon, a hyphen or the end of the line, and a
# loop word is followed by `;` or `do`. So the space and the dash are the
# whole distinction, and they are enough.
MINER = re.compile(r"(?<![\w-])[\w./$\"'-]*wam-miner(?:\.exe)?[\"']?\s+-")
MINER_OK = re.compile(r"--check\b|--self-test\b|--help\b|--version\b")

# A NODE IS NOT A MINER, AND THIS GUARD DID NOT KNOW THAT
#
# Everything above looks for proof of work. Nothing above looked for a NODE,
# so on 2026-12-09 this file was passing a step in platform-build.yml that
# had been starting one for months:
#
# wam:quote-begin
#     "$QT" -datadir="$D" -regtest > wallet-start.log 2>&1 &
# wam:quote-end
#
# -- the macOS wallet, backgrounded on a hosted Mac for ninety seconds to
# prove its Qt platform plugin could be reached. It mined nothing and it
# spoke to nobody, and the guard written to keep this project's software off
# other people's machines watched it go past every single run.
#
# Three accounts have been lost, and the record is the owner's, not an
# inference: the first to mining, the second to building the same thing over
# and over until it went green, the third to a node that reached the live
# network's peers. Only the first of those three is what the patterns above
# describe. scripts/check_ci_reruns.py answers the second. This answers what
# is left, and it is deliberately broader than the third: not "a node that
# touched mainnet" but a node AT ALL, because -regtest is what the macOS
# step used and -regtest is what sailed past.
#
# Same mention-against-use rule as the miner, for the same reason -- the
# packaging steps that name wamd in a loop are not starting it. An
# invocation is the name, whitespace, then a flag.
# MATCH THE FLAGS, NOT THE NAME -- THE NAME WAS IN A VARIABLE
#
# The first version of this matched binary names, and it would have missed
# the very line it was written for, because that line never said one:
#
# wam:quote-begin
#     QT="$(find ... -name wam-qt ...)"
#     "$QT" -datadir="$D" -regtest > wallet-start.log 2>&1 &
# wam:quote-end
#
# It also reported `find "$work" -name wamd -type f` as a node starting --
# the same mention-against-use fault the miner pattern above was written to
# avoid, made again one screen below the comment describing it. Caught by
# running it, which is the only reason either is known.
#
# A node is recognised by what it is ASKED, not by what it is called. These
# flags mean a chain is being opened, and no variable can hide them.
#
# -regtest AND -datadir ARE NOT HERE, AND THAT IS NOT AN OVERSIGHT
#
# scripts/test/test_ci_never_reaches_the_network.py already settled this in
# writing, with its reasons: "A regtest node in a temporary directory, bound
# to loopback with no peers, is not that: it is a unit test that happens to
# be a process, and it is how the release workflow proves a packaged binary
# accepts a packaged miner's block. That stays."
#
# The first version of this list forbade -regtest. It would have refused the
# release workflow's own permitted test, and it was a second rule written
# beside an existing one instead of matching it -- which is how two guards
# come to disagree and the stricter one gets deleted by whoever it blocks.
# The line that is forbidden is a node on a LIVE network, or one that dials
# any peer at all.
NODE_FLAGS = (
    (r"(?<![-\w])-testnet\b", "-testnet is a live network"),
    (r"(?<![-\w])-signet\b", "-signet is a live network"),
    (r"(?<![-\w])-daemon\b", "-daemon starts a node in the background, and a "
                             "backgrounded node outlives the step that reads it"),
    (r"(?<![-\w])-addnode=", "-addnode= dials another machine's node"),
    (r"(?<![-\w])-connect=", "-connect= dials another machine's node"),
)

# And the bare start, which carries no flag at all: `wamd &` is mainnet.
# Anchored at a command position -- start of line, after ; & | ( $( , or
# after a YAML `run:` -- so that a name sitting in a find expression is a
# filename, not a command.
#
# `run:` was added on 10 December 2026: Doms99 reported that `- run: wamd`
# passed, because the name sat after a colon and the anchor did not know
# that a colon is where a GitHub step's command begins. It is the most
# ordinary way to write a step in these files.
NODE = re.compile(
    r"(?:^|[;&|(]|\$\(|run:)\s*"
    r"[\w./$\"'{}-]*(?:wamd|wam-qt|bitcoind|bitcoin-qt)"
    r"(?:\.exe)?[\"']?\s*(?:-|&|$)")
# What a node may be asked on a runner: questions that print and exit.
NODE_OK = re.compile(r"-{1,2}(?:version|help|help-debug)\b")

# AND THE START THAT CARRIES NO NAME THIS FILE KNOWS
#
# Reported 10 December 2026 by Doms99, against the guard added the day
# before. The comment above says "no variable can hide them", and that is
# true of the FLAGS and false of the bare start, which is the one case with
# no flag to match: NODE needs one of four literal binary names, so the shape
# this repository's own macOS step uses --
#
#     "$QT" -datadir="$D" -regtest > wallet-start.log 2>&1 &
#
# -- passes the checker with the one word that makes it safe removed. A step
# copied from that one without -regtest starts a MAINNET node on a hosted
# runner, which is what cost this project its third account, and nothing here
# said a word.
#
# -datadir= is the tell, by the same argument the list above already makes
# about flags: it is a flag that means a chain is being opened, and it is
# written whatever the binary is called. So a line carrying it is a node
# start unless it also says which private chain -- and -regtest remains
# permitted here for the reason written above, which has not changed.
NODE_DATADIR = re.compile(r"(?<![-\w])-datadir[= ]")
NODE_DATADIR_OK = re.compile(r"(?<![-\w])-regtest\b|-{1,2}(?:version|help)\b")

COMMENT = re.compile(r"^\s*#")


def steps_only(text):
    """The file with whole-line comments and quoted regions removed.

    Line numbers survive both, so a finding still names the real line.
    """
    kept = []
    skip = quoted.quoted_lines(text)
    for i, line in enumerate(text.splitlines()):
        kept.append("" if (i in skip or COMMENT.match(line)) else line)
    return kept


# READ THE TREE THAT IS LEAVING, NOT THE ONE THAT HAPPENS TO BE OPEN
#
# Reported 10 December 2026 by Doms99. This file enumerated the working tree
# and read from disk, and the pre-push hook called it that way -- so pushing
# a branch or a tag whose commit carries a mining workflow was checked
# against whatever was checked out at the time, and passed with a clean bill
# if that tree was clean. git push --tags from main is the ordinary way to
# hit it; so is committing a bad workflow, fixing it in the working tree, and
# pushing the commit before committing the fix.
#
# With --ref, the question is asked of a commit: git ls-tree for the names
# and git show for the bytes. Nothing on disk is consulted, which is the
# point -- the tree being pushed may not be the one in front of us.
def ci_files(ref=None):
    cmd = (["git", "ls-tree", "-r", "--name-only", ref] if ref
           else ["git", "ls-files"])
    tracked = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    if tracked.returncode != 0:
        return None
    have = {p.replace("\\", "/") for p in tracked.stdout.split()}
    out = []
    for pat in CI_GLOBS:
        out += [p for p in have if pathlib.PurePosixPath(p).match(pat)]
    return sorted(set(out))


def contents(rel, ref=None):
    """The file's bytes, from the commit if one was named."""
    if ref:
        got = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=str(ROOT),
                             capture_output=True, text=True,
                             errors="replace")
        return got.stdout if got.returncode == 0 else None
    try:
        return (ROOT / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def main():
    ref = None
    argv = sys.argv[1:]
    if argv and argv[0] == "--ref":
        if len(argv) < 2:
            print("  usage: check_ci_mining.py [--ref <commit>]")
            return 2
        ref = argv[1]

    print(f"\n{BLD}does anything of ours hash on somebody else's machine?{OFF}")
    if ref:
        print(f"  asking of {ref[:12]}, not of the working tree")

    files = ci_files(ref)
    if files is None:
        print(f"  {RED}FAIL{OFF}  git could not list the tree -- this proves nothing")
        print()
        return 2
    if not files:
        print(f"  {YLW}!!{OFF}    no CI definition in the tree -- nothing to check")
        print()
        return 0

    findings = []
    for rel in files:
        text = contents(rel, ref)
        if text is None:
            continue
        for n, line in enumerate(steps_only(text), 1):
            if not line.strip():
                continue
            for pat, why in HASHES:
                if re.search(pat, line):
                    findings.append((rel, n, line.strip(), why))
            if MINER.search(line) and not MINER_OK.search(line):
                findings.append((rel, n, line.strip(),
                                 "the miner runs here with neither --check "
                                 "nor --self-test"))
            for pat, why in NODE_FLAGS:
                if re.search(pat, line):
                    findings.append((rel, n, line.strip(), why))
            if NODE.search(line) and not NODE_OK.search(line):
                findings.append((rel, n, line.strip(),
                                 "a node starts here. On a runner it may be "
                                 "asked -version and nothing else"))
            elif NODE_DATADIR.search(line) and not NODE_DATADIR_OK.search(line):
                findings.append((rel, n, line.strip(),
                                 "-datadir= opens a chain, and no -regtest "
                                 "says which one. Whatever this binary is "
                                 "called, it is a node on the live network"))

    if findings:
        print(f"  {RED}FAIL{OFF}  {len(findings)} step(s) would compute proof of "
              f"work on a hosted runner")
        for rel, n, line, why in findings[:8]:
            print(f"          {rel}:{n}")
            print(f"            {line[:66]}")
            print(f"            -- {why}")
        if len(findings) > 8:
            print(f"          ... and {len(findings) - 8} more")
        print()
        print("        Three accounts have been lost, each to a different")
        print("        thing: the first to mining, the second to building")
        print("        the same thing over and over until it went green,")
        print("        the third to a node that reached the live network.")
        print("        The first cost two regtest blocks on 2026-09-24 and")
        print("        the account was gone within the hour -- the site and")
        print("        every download 404 on a release day.")
        print()
        print("        BUILD on CI. Everything that RUNS runs on hardware")
        print("        this project owns. scripts/test/test_platform_solo.sh")
        print("        is where hashing goes; a node goes on our machines.")
        print("        scripts/check_ci_reruns.py answers the second cause.")
        print()
        return 1

    print(f"  {GRN}ok{OFF}    {len(files)} CI definition(s), none of them hash")
    print()
    print(f"  {GRN}{BLD}CI builds; our own machines do the proof of work{OFF}\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(2)
