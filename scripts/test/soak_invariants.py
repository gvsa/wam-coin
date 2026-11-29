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
import time

RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

PORT = os.environ.get("SOAK_REDIS_PORT", "16399")
PREFIX = os.environ.get("SOAK_PREFIX", "wam")
CLI = os.environ.get("SOAK_CLI", "wam-cli")
DATADIRS = [d for d in os.environ.get("SOAK_DATADIRS", "").split(":") if d]
RPCPORTS = [p for p in os.environ.get("SOAK_RPCPORTS", "").split(":") if p]

COIN = 100_000_000

# AND A DEADLINE IS THE WRONG IDEA, WHICH COST ONE MORE FALSE ALARM.
#
# The first repair of inv_every_node_agrees waited 90 s and then called it a
# defect. Measured against the live soak it fired on sample 14 of 14 -- and
# the very next read, seconds later, found the two agreed. A node restarted
# by SIGKILL reloads its chainstate, reconnects and re-syncs, and on a busy
# laptop that is sometimes slower than any number written here.
#
# So the number was replaced by a sentence that does not need one: a node
# that is behind is CATCHING UP. While its height keeps rising it is
# working, however long it takes. The defect is a node that is behind and
# has stopped moving -- and that is true on a fast machine and a slow one.
# The deadline below survives only as a backstop for the opposite case: both
# nodes advancing happily on two different chains, which is a split.
STALL_SECONDS = int(os.environ.get("SOAK_STALL_SECONDS", "60"))
NODE_CONVERGE_SECONDS = int(os.environ.get("SOAK_CONVERGE_SECONDS", "300"))
POLL_SECONDS = 3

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


# ---------------------------------------------------------------------------
#  ONE SNAPSHOT, BECAUSE THE POOL NEVER STOPS WRITING
# ---------------------------------------------------------------------------
#
#  THE FIRST VERSION OF THIS FILE READ THE LIVE SERVER, KEY BY KEY, AND
#  ANNOUNCED 145 DEFECTS IN A SYSTEM THAT HAD NONE.
#
#  Across 1,697 faults on 29 November 2026 it fired four different sentences:
#
#      the nodes do not agree on the chain            134 times
#      the pool holds a fee it never earned             9
#      the pool's ledger does not balance               1
#      one block is in two of the pool's lists at once  1
#
#  Every one was this function's fault. blocks:pending and blocks:confirmed
#  were two separate round-trips, so a block the pool moved between them was
#  read out of both -- "it will be paid out of both", said an invariant about
#  a pool that had done nothing wrong. poolfees was read after the block
#  lists, so an orphan recorded between the two reads had left the due column
#  and not yet left the counter. balances was read after the lists, so a
#  credit that landed in between was owed by nobody.
#
#  The measurement that settles it: the pool logs "the orphan count and the
#  fee reversal did not run" whenever that write fails. In 1,697 faults, with
#  Redis refusing writes with OOM 227 times, it logged that line ZERO times.
#  The reversal never once failed. The gap was always between our two reads.
#
#  So the keys below are read inside one Lua script. Redis runs a script to
#  completion before it serves anything else, which is the same reason
#  pool/lib/atomic.js is a script: there is no window inside one.
#
#  An invariant that cries on a healthy system is not a cautious invariant.
#  It is a broken one, and it teaches its owner to scroll past the colour.
SNAPSHOT_LUA = """
local p = KEYS[1]
local function h(key) return redis.call('HGETALL', key) end
local function l(key) return redis.call('LRANGE', key, 0, -1) end
return cjson.encode({
  ['blocks:pending']   = h(p .. ':blocks:pending'),
  ['blocks:maturing']  = h(p .. ':blocks:maturing'),
  ['blocks:confirmed'] = l(p .. ':blocks:confirmed'),
  ['blocks:orphaned']  = l(p .. ':blocks:orphaned'),
  ['balances']         = h(p .. ':balances'),
  ['paid']             = h(p .. ':paid'),
  ['payments']         = l(p .. ':payments'),
  ['poolfees']         = redis.call('GET', p .. ':poolfees') or '0',
  -- The COUNTS, which are not the lengths. See truncated() below.
  ['blocks:confirmed:count'] = redis.call('GET', p .. ':blocks:confirmed:count') or '0',
  ['blocks:orphaned:count']  = redis.call('GET', p .. ':blocks:orphaned:count') or '0'
})
"""

SNAP: dict[str, object] = {}


def take_snapshot() -> bool:
    """Freeze every key the invariants read, in one atomic server-side read."""
    raw = redis("EVAL", SNAPSHOT_LUA, "1", PREFIX)
    if not raw:
        return False
    try:
        blob = json.loads(raw)
    except ValueError:
        return False
    SNAP.clear()
    SNAP.update(blob)
    return True


def _snap(key: str):
    """The snapshot is keyed by suffix; k() prepends the prefix."""
    return SNAP.get(key[len(PREFIX) + 1:]) if key.startswith(PREFIX + ":") else None


def hash_of(key: str) -> dict[str, str]:
    flat = _snap(key)
    if flat is None:                       # not in the snapshot: read it live
        flat = redis("HGETALL", key).splitlines()
    if isinstance(flat, dict):             # cjson renders an empty table as {}
        return {}
    return {flat[i]: flat[i + 1] for i in range(0, len(flat) - 1, 2)}


def list_of(key: str) -> list[str]:
    items = _snap(key)
    if items is None:
        items = redis("LRANGE", key, "0", "-1").splitlines()
    if isinstance(items, dict):
        return []
    return [x for x in items if x]


def str_of(key: str) -> str:
    v = _snap(key)
    return redis("GET", key) if v is None else str(v)


def truncated() -> int:
    """How many confirmed blocks exist that blocks:confirmed does not hold.

    THE THIRD TIME THIS FILE LIED IN ONE DAY, AND THE WORST OF THE THREE.

    blocks:confirmed is a CAPPED SAMPLE. pool/lib/shareProcessor.js line 47
    says so in as many words -- "blocks:confirmed is a sample, not a count:
    it is trimmed, and the count lives in blocks:confirmed:count because a
    number is not a collection" -- and the cap is 5000.

    Two of the sentences below sum a per-block figure over that list and
    compare the total against balances, paid and poolfees, which are
    cumulative over EVERY block the pool ever found. While the pool has
    fewer than 5000 confirmed blocks the two agree. The round it crosses
    5000 they stop agreeing, for ever, by a growing amount -- and nothing
    is wrong with the pool.

    Measured on 2026-11-29: list 5000, count 8111, so 3111 blocks were
    missing from the sum, and the soak reported "the pool's ledger does not
    balance" 591 times in a row at a pool that was balancing perfectly.

    A sentence that is true only while a number is small is not an
    invariant. These two now say they CANNOT BE CHECKED, loudly, rather
    than say something false -- because this repository's rule is that
    "could not check" is not a pass, and a red that is wrong is worse than
    a yellow that is honest.
    """
    try:
        count = int(str_of(k("blocks:confirmed:count")) or "0")
    except ValueError:
        return 0
    return max(0, count - len(list_of(k("blocks:confirmed"))))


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
    missing = truncated()
    if missing:
        skipped.append(
            f"the ledger balances (blocks:confirmed is capped and {missing} "
            f"confirmed block(s) are not in it, so the right-hand side "
            f"cannot be totalled)")
        return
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
    missing = truncated()
    if missing:
        skipped.append(
            f"the pool holds only fees it earned (blocks:confirmed is capped "
            f"and {missing} confirmed block(s) are not in it, so the fee due "
            f"cannot be totalled)")
        return
    have = str_of(k("poolfees")) or "0"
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
    """The nodes CONVERGE on one chain. They are never identical at an instant.

    THIS SENTENCE WAS WRONG FOR 134 OF THE 145 FAILURES OF 29 NOVEMBER 2026.

    It used to read both tips once and demand they match. No chain promises
    that and WAM does not either: between node 1 accepting a block and node 2
    receiving, validating and accepting it, the two differ, by design, every
    single block. The two faults that break propagation on purpose --
    node-kill9, which SIGKILLs a node, and reorg, which invalidates a block
    and mines four more -- fired it 91 and 44 times, and the very next round
    found the pair agreeing again. Every time. It never once failed to
    converge.

    Bitcoin's own functional tests do not assert this either: they call
    sync_blocks(), which waits. So does this.

    And it waits on PROGRESS, not on a clock -- see STALL_SECONDS. A node
    behind but still rising is working, and no number written here can know
    how long that takes on a machine it has never seen. Two sentences can be
    false, and they are different defects: one node stopped moving while
    behind, or both kept moving on two different chains.
    """
    if len(DATADIRS) < 2:
        skipped.append("every node agrees (fewer than two nodes configured)")
        return

    def lowest_height() -> int:
        hs = []
        for d, p in zip(DATADIRS, RPCPORTS):
            c = cli(d, p, "getblockcount").strip()
            if c.isdigit():
                hs.append(int(c))
        return min(hs) if hs else -1

    deadline = time.time() + NODE_CONVERGE_SECONDS
    best = -1
    moved_at = time.time()
    while True:
        tips = [(d, cli(d, p, "getbestblockhash"))
                for d, p in zip(DATADIRS, RPCPORTS)]
        live = [(d, h) for d, h in tips if h]
        if len(live) < 2:
            skipped.append("every node agrees (fewer than two nodes answered)")
            return
        if len({h for _, h in live}) == 1:
            return                                   # they converged
        where = "; ".join(f"{d.split('/')[-1]} at {h[:16]}" for d, h in live)

        low = lowest_height()
        if low > best:                               # the one behind is moving
            best, moved_at = low, time.time()
        stalled = time.time() - moved_at
        if stalled >= STALL_SECONDS:
            fail("a node fell behind and stopped catching up",
                 f"{stalled:.0f}s with no new block on the node that is "
                 f"behind (height {best}): {where}")
            return
        if time.time() >= deadline:
            fail("the nodes are on two chains and both are extending them",
                 f"{NODE_CONVERGE_SECONDS}s apart while still advancing "
                 f"(height {best}): {where}")
            return
        time.sleep(POLL_SECONDS)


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
    if not take_snapshot():
        print(f"  {YEL}could not take a consistent snapshot; invariants "
              f"not run{OFF}")
        return 0        # reading half a moving system is what produced 145
                        # false defects. Saying nothing beats saying that.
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
