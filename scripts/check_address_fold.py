#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""One output script is one payee, at every door into the pool.

WHY THIS EXISTS
---------------
bech32 is case-insensitive. BIP-173 refuses a MIXED-case address and accepts
both all-lower and all-upper, so wam1q... and WAM1Q... are two strings and one
output script.

The pool keyed balances by the string a miner typed. A miner splitting his
hash rate across both spellings of his OWN address -- no attacker, no hostile
input -- accrued two balances, both crossed the payout threshold, both entered
one batch, and the node refused the batch:

    rpc/rawtransaction_util.cpp, ParseOutputs:
        CTxDestination destination{DecodeDestination(name_)};
        if (!destinations.insert(destination).second)
            throw ... "duplicated address: " + name_;

The set holds the decoded destination, not the text. The pool's definite-
refusal path leaves balances untouched by design, so the next run rebuilt the
identical batch and failed the same way -- for ever, taking every other miner
in that batch with it, up to maxPaymentRecipients of them, until an operator
merged the two keys in redis by hand.

Reported by Pixel, 16 December 2026, and by Rein, 22 December 2026.

WHAT A TEST CANNOT HOLD DOWN
----------------------------
pool/test/address-case-fold.test.js proves the fold works at the two doors it
can instantiate. StratumClient is not exported, so the line that actually puts
an identity into the PPLNS window cannot be driven from a test at all -- and
that line is the one a future edit is most likely to write back as

    this.address = address;

because that is the shorter, more obvious thing to type. This check reads the
source and says so. It is narrow on purpose: it asserts the exact shapes that
carry the fold, and refuses the exact shapes that lose it.

Every file is read through scripts/lib/quoted.py, so the prose above -- and
the comments in the pool that quote the old shape to explain why it was wrong
-- cannot fire the check that forbids it. Four checks in this repository were
fired by text that merely mentioned what they look for, within one day.
"""

from __future__ import annotations

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import quoted  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent

GRN, RED, YEL, BLD, OFF = "\033[32m", "\033[31m", "\033[33m", "\033[1m", "\033[0m"


def read(rel):
    """The file with its quotations blanked, line numbers intact."""
    p = ROOT / rel
    if not p.exists():
        return None
    return quoted.strip_quoted(p.read_text(encoding="utf-8", errors="replace"))


# Each entry: file, a name for the door, what must be there, what must not.
#
# REQUIRED is a regex that has to match somewhere in the file. FORBIDDEN is a
# regex that must not -- and both are matched against the quotation-stripped
# text, so an explanatory comment may spell either of them out.
DOORS = [
    (
        "pool/lib/util.js",
        "the decision: validateAddress hands back a canonical spelling",
        re.compile(r"canonical:\s*kind\s*===\s*['\"]bech32['\"]\s*\?\s*"
                   r"address\.toLowerCase\(\)\s*:\s*address"),
        None,
    ),
    (
        "pool/lib/stratumServer.js",
        "the miner gate: authorize stores the canonical spelling",
        re.compile(r"this\.address\s*=\s*check\.canonical\s*;"),
        re.compile(r"this\.address\s*=\s*address\s*;"),
    ),
    (
        "pool/lib/stratumServer.js",
        "the miner gate: workerName is built from the canonical spelling",
        re.compile(r"this\.workerName\s*=\s*label\s*\?\s*`\$\{check\.canonical\}"),
        re.compile(r"this\.workerName\s*=\s*label\s*\?\s*`\$\{address\}"),
    ),
    (
        "pool/lib/stratumServer.js",
        "the reserved list is compared fold to fold, not string to string",
        re.compile(r"reserved\.some\(\s*\(\s*r\s*\)\s*=>\s*fold\(r\)\s*===\s*ok\.canonical\s*\)"),
        re.compile(r"reserved\.includes\(\s*address\s*\)"),
    ),
    (
        "pool/lib/shareProcessor.js",
        "stored payout tables are folded as they become balances",
        re.compile(r"payouts\.push\(\s*this\._payee\(worker\)\s*,"),
        re.compile(r"payouts\.push\(\s*worker\.split\("),
    ),
    (
        "pool/lib/shareProcessor.js",
        "_payee folds by the string itself, and waits for no setting to do it",
        re.compile(r"_payee\(worker\)\s*\{[^}]*decodeBech32\(\s*bare\s*\)", re.S),
        re.compile(r"_payee\(worker\)\s*\{[^}]*netVersions", re.S),
    ),
    (
        "pool/lib/api.js",
        "the miner lookup asks for the canonical spelling",
        re.compile(r"getMinerStats\(\s*check\.canonical\s*\)"),
        re.compile(r"getMinerStats\(\s*bare\s*\)"),
    ),
]

# The repair, and the two suites that hold the rule down. A rule whose test
# has been deleted is a rule that is about to be deleted.
PRESENT = [
    ("pool/scripts/fold_address_balances.js",
     "the one-time repair for balances already split across two spellings"),
    ("pool/test/address-case-fold.test.js",
     "the suite that proves the fold at every door it can instantiate"),
    ("pool/test/fold-balances.test.js",
     "the suite that proves the repair cannot lose or double a balance"),
]


def main():
    print(f"\n{BLD}  one output script is one payee{OFF}\n")
    failures = []
    checked = 0

    seen = {}
    for rel, name, required, forbidden in DOORS:
        if rel not in seen:
            seen[rel] = read(rel)
        text = seen[rel]
        checked += 1
        if text is None:
            failures.append(f"{rel} is missing entirely -- {name}")
            print(f"  {RED}FAIL{OFF}  {name}\n        {rel} does not exist")
            continue

        if not required.search(text):
            failures.append(f"{rel}: {name}")
            print(f"  {RED}FAIL{OFF}  {name}\n"
                  f"        {rel} no longer carries the fold. Two spellings of "
                  f"one\n        address become two balance keys again, and the "
                  f"next payment\n        batch holding both is refused by the "
                  f"node for ever.")
            continue

        if forbidden is not None and forbidden.search(text):
            failures.append(f"{rel}: {name} (the unfolded shape is back)")
            print(f"  {RED}FAIL{OFF}  {name}\n"
                  f"        {rel} has the unfolded shape in it again. If this is "
                  f"a\n        comment explaining the old bug, mark it with "
                  f"wam:quote-line\n        or a wam:quote-begin/end region -- "
                  f"see scripts/lib/quoted.py.")
            continue

        print(f"  {GRN}ok{OFF}    {name}")

    for rel, why in PRESENT:
        checked += 1
        if (ROOT / rel).exists():
            print(f"  {GRN}ok{OFF}    {rel}")
        else:
            failures.append(f"{rel} is missing -- {why}")
            print(f"  {RED}FAIL{OFF}  {rel} is missing\n        {why}")

    print()
    if failures:
        print(f"{RED}{BLD}  {len(failures)} of {checked} checks failed{OFF}")
        for f in failures:
            print(f"    - {f}")
        print()
        return 1

    print(f"{GRN}{BLD}  {checked} checks: two spellings cannot become two payees{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
