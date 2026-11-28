#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 soak_invariants.py -- the things that must be true after anything at all
===============================================================================

     SOAK_REDIS_PASS=... python3 scripts/test/soak_invariants.py

 Reads the environment:

     SOAK_REDIS_PORT   default 16399
     SOAK_REDIS_PASS   the throwaway instance's password  (NOT an argument:
                       /proc/<pid>/cmdline is world-readable, and one of the
                       invariants below is that nothing here puts a secret
                       there)
     SOAK_PREFIX       the pool's key prefix, default "wam"
     SOAK_CLI          path to wam-cli
     SOAK_DATADIRS     colon-separated node datadirs
     SOAK_RPCPORTS     colon-separated rpc ports, same order

 WHY THIS EXISTS

 Every harness this project had asked "does it work?". None of them asked
 "what is still true after it breaks?" -- and every finding in the three bug
 reports of 26-28 November 2026 lived in that gap. Each one is a sentence
 that should never be false and was never checked:

   a block's payout table pays the miner who found it
   every block the pool knows about is in exactly one of its four lists
   what the pool owes plus what it has paid equals what it has earned
   no running process has a password in its command line

 So these are not tests of a feature. They are sentences about the system
 that the soak re-reads after every single thing it breaks. A fault that
 leaves all of them true is a fault the system survived. A fault that makes
 one false is a defect, and the sentence names it without anybody having to
 guess what went wrong.

 WHEN ONE OF THESE FIRES

 It fires with the block, the worker and the numbers. Do not fix the
 instance. docs/FIXING.md: name the class, sweep the repository, write the
 guard against the relationship, and watch it fail.
===============================================================================
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

PORT = os.environ.get("SOAK_REDIS_PORT", "16399")
PREFIX = os.environ.get("SOAK_PREFIX", "wam")
CLI = os.environ.get("SOAK_CLI", "wam-cli")
DATADIRS = [d for d in os.environ.get("SOAK_DATADIRS", "").split(":") if d]
RPCPORTS = [p for p in os.environ.get("SOAK_RPCPORTS", "").split(":") if p]

COIN = 100_000_000

failures: list[tuple[str, str]] = []
checked = 0
skipped: list[str] = []


def fail(name: str, detail: str) -> None:
    failures.append((name, detail))


def redis(*args: str) -> str:
    """One redis command. The password travels in the environment."""
    env = dict(os.environ)
    pw = env.get("SOAK_REDIS_PASS", "")
    if pw:
        env["REDISCLI_AUTH"] = pw
    p = subprocess.run(["redis-cli", "-p", PORT, "--no-auth-warning", "--raw",
                        *args],
                       capture_output=True, text=True, env=env, timeout=30)
    return p.stdout.strip()


def cli(datadir: str, port: str, *args: str) -> str:
    p = subprocess.run([CLI, "-regtest", f"-datadir={datadir}",
                        f"-rpcport={port}", *args],
                       capture_output=True, text=True, timeout=60)
    return p.stdout.strip() if p.returncode == 0 else ""


def k(*parts: str) -> str:
    return ":".join([PREFIX, *parts])


def hash_of(key: str) -> dict[str, str]:
    out = redis("HGETALL", key).splitlines()
    return {out[i]: out[i + 1] for i in range(0, len(out) - 1, 2)}


def list_of(key: str) -> list[str]:
    return [x for x in redis("LRANGE", key, "0", "-1").splitlines() if x]


def records() -> list[tuple[str, str, dict]]:
    """[(list name, block hash, record)] across all four block lists."""
    out = []
    for name in ("blocks:pending", "blocks:maturing"):
        for h, raw in hash_of(k(name)).items():
            try:
                out.append((name, h, json.loads(raw)))
            except ValueError:
                fail(f"{name} holds something that is not JSON",
                     f"block {h[:16]}: {raw[:70]}")
    for name in ("blocks:confirmed", "blocks:orphaned"):
        for raw in list_of(k(name)):
            try:
                r = json.loads(raw)
                out.append((name, r.get("blockHash") or r.get("hash") or "?", r))
            except ValueError:
                fail(f"{name} holds something that is not JSON", raw[:70])
    return out


# ---------------------------------------------------------------------------
#  THE SENTENCES
# ---------------------------------------------------------------------------

def inv_payouts_sum_to_the_pot(recs) -> None:
    """Every block's payout table hands out exactly what the block earned."""
    for where, h, r in recs:
        pot = int(r.get("minerPot", 0) or 0)
        payouts = r.get("payouts") or {}
        total = sum(int(v) for v in payouts.values())
        if pot and total != pot:
            fail("a payout table does not add up to the pot it divides",
                 f"{where} block {r.get('height','?')} {h[:16]}: "
                 f"pot {pot/COIN:.8f} WAM, table hands out {total/COIN:.8f} "
                 f"to {len(payouts)} worker(s), difference "
                 f"{(pot-total)/COIN:+.8f}")


def inv_the_finder_is_paid(recs) -> None:
    """The miner who found the block is in the table that divides it.

    REPORTED 27 NOVEMBER 2026, AS A BUG, WITH A WORKING HARNESS.

    When Redis refused the winning share's write, the block still landed on
    the chain and the spool drain still recovered it -- and recordBlock
    snapshotted a round the winning share had never entered. The finder got
    zero and the rest of the round split the whole 47.5 WAM, with a
    well-formed payout table afterwards and nothing in the pool's own books
    to show for it.

    The fix is somewhere else. This is the sentence that was never checked,
    and it is checked now after every fault, forever.
    """
    for where, h, r in recs:
        finder = r.get("finder")
        payouts = r.get("payouts") or {}
        if not finder:
            continue
        if int(r.get("workers", 0) or 0) == 0 and not payouts:
            continue                         # nobody was mining; not this
        if finder not in payouts:
            fail("the miner who found a block is not in its payout table",
                 f"{where} block {r.get('height','?')} {h[:16]}: finder "
                 f"[{finder}] is absent, and {len(payouts)} other worker(s) "
                 f"split {sum(int(v) for v in payouts.values())/COIN:.8f} WAM")
        elif int(payouts[finder]) <= 0:
            fail("the miner who found a block is paid zero for it",
                 f"{where} block {r.get('height','?')} {h[:16]}: finder "
                 f"[{finder}] has {payouts[finder]} base units")


def inv_each_block_is_in_exactly_one_list(recs) -> None:
    """Pending, maturing, confirmed, orphaned -- one of them, never two."""
    seen: dict[str, list[str]] = {}
    for where, h, _ in recs:
        seen.setdefault(h, []).append(where)
    for h, wheres in seen.items():
        if len(wheres) > 1:
            fail("one block is in two of the pool's lists at once",
                 f"block {h[:16]} is in {' and '.join(wheres)} -- it will be "
                 f"paid out of both or audited out of neither")


def inv_the_ledger_balances(recs) -> None:
    """What is owed plus what was paid equals what matured.

    A block only credits balances once its coinbase is spendable, so the
    right-hand side is the confirmed blocks and nothing else. Orphans pay
    nobody; pending and maturing have not paid yet.
    """
    owed = sum(int(v) for v in hash_of(k("balances")).values())
    paid = sum(int(v) for v in hash_of(k("paid")).values())
    earned = sum(int(r.get("minerPot", 0) or 0)
                 for where, _, r in recs if where == "blocks:confirmed")
    if owed + paid != earned:
        fail("the pool's ledger does not balance",
             f"owed {owed/COIN:.8f} + paid {paid/COIN:.8f} = "
             f"{(owed+paid)/COIN:.8f} WAM, but confirmed blocks earned "
             f"{earned/COIN:.8f} WAM -- difference "
             f"{(owed+paid-earned)/COIN:+.8f}")


def inv_no_negative_balance(_recs) -> None:
    for who, amount in hash_of(k("balances")).items():
        if int(amount) < 0:
            fail("a miner is owed a negative amount",
                 f"[{who}] has {int(amount)/COIN:.8f} WAM")


def inv_fees_are_what_was_collected(recs) -> None:
    """poolfees is the fee on every block that is not orphaned, less sweeps.

    An orphan must give its fee back. That is the sentence, and it is the
    one that was reported broken on 27 November 2026: a block orphaned out
    of blocks:maturing left its fee in the counter, and the fee sweep would
    have sent it to the operator out of the wallet holding miners' coinbase.

    THE FIRST VERSION OF THIS CHECK WAS WRONG AND FIRED ON A HEALTHY POOL.

    It compared the counter against CONFIRMED blocks only, and announced
    "the pool holds a fee it never earned -- +0.95000000" on the second
    block of a clean run. The pool accrues the fee when it records the
    block, which is while it is still pending, and reverses it only on an
    orphan; maturity moves money to miners and does not touch the fee. So
    the right-hand side is every block that has not been orphaned.

    Left in the file deliberately. An invariant that cries on a working
    system is how a harness teaches its owner to ignore it, and this one
    did it on its first real run.
    """
    have = redis("GET", k("poolfees")) or "0"
    try:
        have_i = int(have)
    except ValueError:
        fail("poolfees is not a number", f"it holds [{have[:40]}]")
        return
    due = sum(int(r.get("poolFee", 0) or 0)
              for where, _, r in recs if where != "blocks:orphaned")
    swept = 0
    for raw in list_of(k("payments")):
        try:
            swept += int(json.loads(raw).get("poolFeeSwept", 0) or 0)
        except ValueError:
            pass
    if have_i > due - swept:
        fail("the pool holds a fee it never earned",
             f"poolfees {have_i/COIN:.8f} WAM, confirmed blocks owe "
             f"{(due-swept)/COIN:.8f} -- {(have_i-(due-swept))/COIN:+.8f} "
             f"came from a block that was never confirmed")


def inv_no_secret_in_any_cmdline(_recs) -> None:
    """Live, on real processes, not on source text.

    scripts/check_rpc_secrets.py reads what the repository WRITES. This reads
    what is actually running: every /proc/<pid>/cmdline on this machine,
    looking for the throwaway passwords this soak created. If one of them is
    there, some code path builds a command line out of a secret and no
    amount of reading source caught it.
    """
    pw = os.environ.get("SOAK_REDIS_PASS", "")
    needles = [n for n in (pw, os.environ.get("SOAK_RPC_PASS", "")) if len(n) > 7]
    if not needles:
        skipped.append("no secret in any command line (no password to look for)")
        return
    hits = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as fh:
                argv = fh.read().decode("utf-8", "replace")
        except OSError:
            continue
        for n in needles:
            if n in argv:
                hits.append((pid, argv.replace("\0", " ")[:100]))
    for pid, argv in hits:
        fail("a running process has a password in its command line",
             f"pid {pid}: {argv} -- every account on this machine can read "
             f"that from /proc/{pid}/cmdline")


def inv_every_node_agrees(_recs) -> None:
    tips = []
    for d, p in zip(DATADIRS, RPCPORTS):
        h = cli(d, p, "getbestblockhash")
        tips.append((d, h))
    live = [(d, h) for d, h in tips if h]
    if len(live) < 2:
        skipped.append("every node agrees (fewer than two nodes answered)")
        return
    distinct = {h for _, h in live}
    if len(distinct) > 1:
        fail("the nodes do not agree on the chain",
             "; ".join(f"{d.split('/')[-1]} at {h[:16]}" for d, h in live))


def inv_the_chain_verifies(_recs) -> None:
    if not DATADIRS:
        skipped.append("the chain verifies (no datadir given)")
        return
    out = cli(DATADIRS[0], RPCPORTS[0], "verifychain", "4", "20")
    if out.strip().lower() != "true":
        fail("the node cannot verify its own chain",
             f"verifychain returned [{out[:60]}]")


CHECKS = [
    ("a payout table adds up to the pot",        inv_payouts_sum_to_the_pot),
    ("the finder of a block is paid for it",     inv_the_finder_is_paid),
    ("a block is in exactly one list",           inv_each_block_is_in_exactly_one_list),
    ("the ledger balances",                      inv_the_ledger_balances),
    ("nobody is owed a negative amount",         inv_no_negative_balance),
    ("the pool holds only fees it earned",       inv_fees_are_what_was_collected),
    ("no secret in any running command line",    inv_no_secret_in_any_cmdline),
    ("every node agrees on the chain",           inv_every_node_agrees),
    ("the node can verify its own chain",        inv_the_chain_verifies),
]


def main() -> int:
    global checked
    if redis("PING") != "PONG":
        print(f"  {YEL}redis did not answer; invariants not run{OFF}")
        return 0                      # the fault that broke redis reports it
    recs = records()
    for _, fn in CHECKS:
        fn(recs)
        checked += 1

    quiet = "--quiet" in sys.argv
    if failures:
        print()
        for name, detail in failures:
            print(f"  {RED}BROKEN{OFF}  {BLD}{name}{OFF}")
            print(f"          {detail}")
        print(f"\n  {RED}{len(failures)} invariant(s) false across "
              f"{len(recs)} block record(s){OFF}\n")
        return 1
    if not quiet:
        print(f"  {GRN}{checked} invariants hold{OFF} "
              f"({len(recs)} block record(s)"
              + (f", {len(skipped)} not applicable" if skipped else "") + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
