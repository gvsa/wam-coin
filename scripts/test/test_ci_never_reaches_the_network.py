#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""Can anything a hosted runner executes reach the WAM network, or mine?

The rule is one sentence:

    NOTHING OF OURS TOUCHES THE NETWORK FROM A MACHINE WE DO NOT OWN.
    No miner. No node on a live network. No peer-to-peer. No chain.

"Never mine there" is not enough of a rule, because a node is not a miner and
that sentence does not cover it.

What may run there is what tests the file that was just built: a node or a
wallet on an empty private chain, started with -networkactive=0, so that it
makes no connection and accepts none. That is how a packaged node is shown to
accept a packaged miner's block. Started without that flag it is refused here,
on a private chain too.

WHAT THIS CHECKS

It reads every workflow, collects every `run:` block, follows the local
scripts those blocks invoke (and the scripts those invoke, to depth 3), and
refuses:

  * any named file that must never run on a runner -- the chain gate, the
    isolated network, the soak, the solo prover -- reached from a workflow at
    any depth;
  * any CI-reachable line that starts a node on a live network, dials a peer,
    or names one of our own hosts;
  * any CI-reachable line that starts a node or a wallet, on any chain,
    without -networkactive=0;
  * any CI-reachable line that computes proof of work;
  * a forbidden file that has lost its own CI refusal, because this check and
    that refusal are two halves.

    exit 0  nothing a runner executes can reach the network or mine
    exit 1  something can
    exit 2  the check could not run
"""

from __future__ import annotations

import os
import re
import shlex
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    print("  !!    PyYAML is not installed, so the workflows cannot be read")
    sys.exit(2)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts", "lib"))
import machines  # noqa: E402

WORKFLOWS = os.path.join(ROOT, ".github", "workflows")

GRN, RED, YLW, DIM, OFF = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m"
if not sys.stdout.isatty():
    GRN = RED = YLW = DIM = OFF = ""

# Files that talk to the live network or compute proof of work. None of them
# may be reachable from a workflow, at any depth.
FORBIDDEN_FILES = {
    "scripts/test/test_platform_consensus.sh":
        "starts wamd -testnet and syncs from our seeds",
    "scripts/test/isolated_network.sh":
        "mines regtest blocks, which is still mining on their hardware",
    "scripts/test/soak.sh":
        "runs a pool and a miner for hours",
    "scripts/test/test_platform_solo.sh":
        "computes proof of work",
}

# The env var each forbidden file uses for its own refusal, so this check can
# confirm the other half is still there.
REFUSAL_VAR = {
    "scripts/test/test_platform_consensus.sh": "WAM_ALLOW_CI_NETWORK",
    "scripts/test/isolated_network.sh": "WAM_ALLOW_CI_MINING",
    "scripts/test/soak.sh": None,            # it is long-running, not networked
    "scripts/test/test_platform_solo.sh": "WAM_ALLOW_CI_MINING",
}

OUR_HOSTS = (*(address for address, _, _ in machines.read()),
             "pool.wamcoin.org", "seed.wamcoin.org", "explorer.wamcoin.org")

# A node reaching off the machine.
NETWORK_LINE = [
    (re.compile(r"\bsetnetworkactive\s+(true|1)\b"),
                                          "switches a node's network on"),
    (re.compile(r"-addnode[= ]"),        "dials a peer with -addnode"),
    (re.compile(r"-seednode[= ]"),       "dials a peer with -seednode"),
    (re.compile(r"-connect=(?!0\b)"),    "dials a peer with -connect"),
    (re.compile(r"-dnsseed=1\b"),        "asks DNS for peers"),
    (re.compile(r"\bwamd(\.exe)?\b(?![^\n]*-regtest)[^\n]*-testnet"),
                                          "starts a node on testnet"),
    (re.compile(r"\bwamd(\.exe)?\b(?![^\n]*(-regtest|-version|-help))"
                r"[^\n]*(-listen=1|-port=)"),
                                          "starts a node that listens"),
]

# WHAT STARTS A NODE. Two ways to see one, because either alone is walked past:
# by the name of the program, which catches `wamd &` with no option at all, and
# by an option only a node takes, which catches it under a variable of any name.
NODE_WORD = re.compile(
    r"(^|[/\\}])(wamd|wam-qt|bitcoind|bitcoin-qt)(\.exe)?$"
    r"|^\$\{?(WAMD|QT|NODE|node|node_bin|wamd|qt)\}?$")
NODE_OPTION = re.compile(
    r"(?<![\w-])--?(regtest|testnet|testnet4|signet|datadir|conf|daemon|server)\b")
ASKS_ONLY = re.compile(r"(?<![\w-])--?(version|help|h|\?)(?![\w-])")
NOT_A_NODE = re.compile(r"(CLI|cli|MINER|miner|wam-tx|wam-util|wam-wallet)")
NETWORK_OFF = re.compile(r"(?<![\w-])--?networkactive=0\b")

MINING_LINE = [
    (re.compile(r"--solo\b"),            "mines with --solo"),
    (re.compile(r"\bgeneratetoaddress\b"), "mines with generatetoaddress"),
    (re.compile(r"\bgeneratetodescriptor\b"), "mines with generatetodescriptor"),
    (re.compile(r"\bGrindProofOfWork\b"), "computes proof of work"),
]

# How a run block or a script names another local file.
INVOKES = re.compile(
    r"(?:bash|sh|python3?|node|\./)\s+"
    r"((?:scripts|pool|miner|explorer|bots|contrib)/[A-Za-z0-9_./-]+"
    r"|[A-Za-z0-9_.-]+\.(?:sh|py|js))")

findings: list[tuple[str, str, str, int, str]] = []
notes: list[str] = []


def read(rel: str) -> str | None:
    p = os.path.join(ROOT, rel)
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


# A line that PRINTS "wamd -testnet" is a README telling a human what to run
# on their own machine; a line that RUNS it is the thing that cost an account.
# The first version of this check could not tell them apart and reported
# three instruction blocks -- build_windows.sh's closing advice and the
# RELEASE.txt the packager writes -- as a runner reaching the network. A
# check that cries about text teaches people to ignore it.
PRINTS = re.compile(r"^\s*(echo|printf|cat|say|note|warn|ok|bad|step|print)\b")
HEREDOC = re.compile(r"<<-?\s*[\"']?([A-Za-z_][A-Za-z0-9_]*)[\"']?")


def code_lines(text: str):
    """Yield (lineno, line) for lines that are executed, not printed."""
    closing = None
    for n, line in enumerate(text.splitlines(), 1):
        if closing is not None:
            if line.strip() == closing:
                closing = None
            continue                      # inside a heredoc: it is text
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("//") or s.startswith("*"):
            continue
        m = HEREDOC.search(line)
        if m:
            closing = m.group(1)
            # The line carrying the << may still execute something before it.
        if PRINTS.match(line):
            continue
        yield n, line


def commands(text: str):
    """The same lines with a backslash at the end joined to the next, so that a
    command is read with all of its options and not only its first row."""
    held, first = "", 0
    for n, line in code_lines(text):
        first = first or n
        if line.rstrip().endswith("\\"):
            held += line.rstrip()[:-1] + " "
            continue
        yield first, held + line
        held, first = "", 0
    if held:
        yield first, held


def starts_a_node(command: str) -> bool:
    """Is one of the programs in this line a node being started?"""
    command = re.sub(r"^\s*[^\s()]+\)", "", command)      # a label of a `case`
    for part in re.split(r"\|\||&&|;|\||\$\(|\bthen\b|\bdo\b", command):
        try:                            # a quoted value is one word, not several
            words = shlex.split(part, comments=True)
        except ValueError:              # a quote that closes on another line
            words = [w.strip("\"'") for w in part.split()]
        while words and (words[0] in ("if", "!", "(", "{", "while", "until",
                                      "exec", "nohup", "timeout", "time", "env")
                         or re.match(r"^[A-Za-z_]\w*=", words[0])
                         or words[0].isdigit()):
            words.pop(0)
        if not words or ASKS_ONLY.search(part):
            continue
        # The first word is what runs. A copy, a listing or a `for` names the
        # file further along and starts nothing.
        if NODE_WORD.search(words[0]):
            return True
        if NODE_OPTION.search(part) and re.match(r"\$|\./|/", words[0]) \
                and not NOT_A_NODE.search(words[0]):
            return True
    return False


def scan(rel: str, text: str, chain: str) -> None:
    for n, command in commands(text):
        if starts_a_node(command) and not NETWORK_OFF.search(command):
            findings.append(("network", rel, chain, n,
                             "starts a node without -networkactive=0"))
    for n, line in code_lines(text):
        for rx, why in NETWORK_LINE:
            if rx.search(line):
                findings.append(("network", rel, chain, n, why))
        for rx, why in MINING_LINE:
            if rx.search(line):
                findings.append(("mining", rel, chain, n, why))
        for host in OUR_HOSTS:
            if host in line:
                findings.append(("network", rel, chain, n,
                                 f"names one of our own hosts ({host})"))


def follow(rel: str, chain: str, depth: int, seen: set[str]) -> None:
    if depth <= 0 or rel in seen:
        return
    seen.add(rel)

    norm = rel.replace("\\", "/").lstrip("./")
    if norm in FORBIDDEN_FILES:
        findings.append(("forbidden", norm, chain, 0, FORBIDDEN_FILES[norm]))
        return          # no need to scan it: being reachable is the finding

    text = read(rel)
    if text is None:
        return
    scan(rel, text, chain)
    for m in INVOKES.finditer(text):
        nxt = m.group(1)
        if nxt.endswith((".sh", ".py", ".js")) and "/" not in nxt:
            nxt = os.path.join(os.path.dirname(rel), nxt).replace("\\", "/")
        follow(nxt, f"{chain} -> {rel}", depth - 1, seen)


def main() -> int:
    if not os.path.isdir(WORKFLOWS):
        print(f"  !!    no {WORKFLOWS}")
        return 2

    files = sorted(f for f in os.listdir(WORKFLOWS) if f.endswith((".yml", ".yaml")))
    if not files:
        print("  !!    no workflows to read")
        return 2

    for wf in files:
        path = os.path.join(WORKFLOWS, wf)
        try:
            with open(path, encoding="utf-8") as fh:
                doc = yaml.safe_load(fh)
        except Exception as exc:                      # noqa: BLE001
            print(f"  {RED}FAIL{OFF}  {wf} does not parse: {exc}")
            return 2
        if not isinstance(doc, dict):
            continue
        for job in (doc.get("jobs") or {}).values():
            if not isinstance(job, dict):
                continue
            for step in job.get("steps") or []:
                if not isinstance(step, dict):
                    continue
                run = step.get("run")
                if not isinstance(run, str):
                    continue
                where = f".github/workflows/{wf}"
                scan(where, run, where)
                seen: set[str] = set()
                for m in INVOKES.finditer(run):
                    follow(m.group(1), where, 3, seen)

    # The other half: each forbidden file must still refuse CI on its own.
    for rel, var in REFUSAL_VAR.items():
        if var is None:
            continue
        text = read(rel)
        if text is None:
            notes.append(f"{rel} is gone -- nothing to refuse, and nothing to trust")
            continue
        has_var = var in text
        has_ci = "GITHUB_ACTIONS" in text or "${CI:-}" in text
        if not (has_var and has_ci):
            findings.append(("refusal", rel, "its own header", 0,
                             "lost its CI refusal: this check and that refusal "
                             "are two halves"))

    print()
    print(f"{DIM}can anything a hosted runner executes reach the network, "
          f"or mine{OFF}")
    print()

    if not findings:
        print(f"  {GRN}ok{OFF}    no workflow reaches a node on a live network")
        print(f"  {GRN}ok{OFF}    every node a workflow starts has its network off")
        print(f"  {GRN}ok{OFF}    no workflow computes proof of work")
        print(f"  {GRN}ok{OFF}    every file that does still refuses to start "
              f"under CI")
        for note in notes:
            print(f"  {YLW}!!{OFF}    {note}")
        print()
        print("  nothing of ours touches the network from a machine we do not own\n")
        return 0

    for kind, rel, chain, line, why in findings:
        at = f"{rel}:{line}" if line else rel
        print(f"  {RED}FAIL{OFF}  {at} -- {why}")
        if chain and chain != rel:
            print(f"        reached from {chain}")
    print()
    print(f"  {RED}a hosted runner would touch the network, or mine, from this "
          f"tree. Nothing is pushed or started until this is empty.{OFF}\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
