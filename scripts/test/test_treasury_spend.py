#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_treasury_spend.py -- the first tests this script has ever had
===============================================================================

     python3 scripts/test/test_treasury_spend.py

 WHY THIS EXISTS

 scripts/treasury_spend.py moves more coin per run than anything else in this
 project, holds the treasury's private key in memory while it signs, and on
 2026-10-04 had no automated test of any kind. The mining pool has fourteen
 test files. The script that spends the treasury had none, and it is the only
 money path here that a person operates by hand, from two machines, with a
 file carried between them.

 It had already been wrong twice in a fortnight -- it selected outputs that an
 unconfirmed transaction had already spent, and it accepted a mistyped WIF
 because nothing checked the checksum -- and both were found by a person, in
 use, not by anything that runs.

 WHAT IS TESTED HERE, AND WHAT IS NOT

 Everything below is a pure function: no node, no network, no key. That is the
 half that can be tested without a chain, and it is also the half every one of
 the findings landed in -- reading a transaction, comparing it to a plan, and
 judging a private key.

 The three commands themselves need a node and an operator, and the regtest
 rehearsal in docs/REHEARSALS.md is what exercises those. This does not
 replace it; it makes the arithmetic and the refusals provable without it.
===============================================================================
"""

import contextlib
import hashlib
import http.server
import io
import json
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import treasury_spend as T  # noqa: E402

GRN = "\033[32m"; RED = "\033[31m"; BLD = "\033[1m"; OFF = "\033[0m"

passed = 0
failed = []


def check(name, fn):
    global passed
    try:
        fn()
        passed += 1
        print("  %sok%s    %s" % (GRN, OFF, name))
    except AssertionError as e:
        failed.append(name)
        print("  %sFAIL%s  %s\n        %s" % (RED, OFF, name, e))
    except SystemExit as e:
        # die() raises SystemExit, which is NOT an Exception and so was not
        # caught here. One refusal inside a check ended the entire run at
        # that line: the checks before it printed, the ones after it never
        # ran, and the output read like a short pass.
        failed.append(name)
        print("  %sFAIL%s  %s\n        it refused: %s" % (RED, OFF, name, e))
    except Exception as e:                       # noqa: BLE001
        failed.append(name)
        print("  %sFAIL%s  %s\n        unexpected %s: %s"
              % (RED, OFF, name, type(e).__name__, e))


def dies(fn, because="", says=""):
    """The script refuses by calling die(), which raises SystemExit.

    A refusal for another reason than the one a case is about is not the
    refusal it is asking for, so a case can name words of the one it means."""
    said = io.StringIO()
    try:
        with contextlib.redirect_stderr(said):
            fn()
    except SystemExit:
        assert says in said.getvalue(), \
            "it was refused for another reason: %s" % said.getvalue().strip()
        return
    raise AssertionError("it was accepted, and it should not have been. " + because)


def b58(payload: bytes) -> str:
    """base58check-encode, so a test key can be built rather than pasted."""
    raw = payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    n = int.from_bytes(raw, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = T._B58[r] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\x00"))) + out


def wif_for(scalar: int, version=T.WAM_WIF_VERSION, marker=1, width=32) -> str:
    body = bytes([version]) + scalar.to_bytes(width, "big")
    if marker is not None:
        body += bytes([marker])
    return b58(body)


# A key that is a key. Scalar 1 is the canonical throwaway: it is valid
# arithmetic and belongs to nobody's wallet here, which is the point -- this
# tests the parser, and a parser must never be tested with a real key.
GOOD_WIF = wif_for(1)




def accepts(name, fn):
    """It must go through without complaint."""
    def run():
        fn()
    check(name, run)


def refuses(name, fn, because="", says=""):
    """It must call die(), which raises SystemExit."""
    def run():
        dies(fn, because, says)
    check(name, run)


# ---------------------------------------------------------------------------
print()
print("%sa private key is checked before it is used%s" % (BLD, OFF))


def key_ok():
    why = T._wif_problem(GOOD_WIF)
    assert why is None, "a well-formed key was rejected: %s" % why


def key_bad(name, wif, expect=None):
    def run():
        why = T._wif_problem(wif)
        assert why is not None, "it was accepted"
        if expect:
            assert expect in why, "refused for the wrong reason: %s" % why
    check(name, run)


check("a well-formed WAM mainnet key is accepted", key_ok)

mistyped = GOOD_WIF[:-2] + ("A" if GOOD_WIF[-2] != "A" else "B") + GOOD_WIF[-1]
key_bad("one mistyped character is caught by the checksum", mistyped, "checksum")

# Bitcoin mainnet is 128; WAM is 190. A key with a perfect checksum for another
# chain used to pass every check here and fail at the node, after it had been
# typed by hand on the machine where retrying costs a walk to another room.
key_bad("a key for another network is refused, by its version byte",
        wif_for(1, version=128), "another network")
key_bad("a wrong compressed marker is refused", wif_for(1, marker=2), "marker")
key_bad("a zero scalar is refused", wif_for(0), "secp256k1")
key_bad("a scalar at the curve order is refused", wif_for(T.SECP256K1_N), "secp256k1")
key_bad("a payload of the wrong length is refused",
        wif_for(1, width=31, marker=None), "32")


# ---------------------------------------------------------------------------
print()
print("%smoney is whole numbers, or it is refused%s" % (BLD, OFF))


def atoms_exact():
    got = T._atoms("1248.75")
    assert got == 124875000000, "1248.75 became %d atoms" % got


def atoms_tenth():
    # The value binary floating point cannot hold. Decimal can.
    got = T._atoms("0.3")
    assert got == 30000000, "0.3 became %d atoms" % got


check("a plain coin value converts exactly", atoms_exact)
check("a value floating point cannot hold still converts exactly", atoms_tenth)
refuses("a ninth decimal is refused, not rounded away",
        lambda: T._atoms("1.000000001"))
refuses("a negative value is refused", lambda: T._atoms("-1.0"))
refuses("text that is not a number is refused", lambda: T._atoms("five hundred"))


# ---------------------------------------------------------------------------
print()
print("%sa transaction is compared to the plan, not to its own labels%s" % (BLD, OFF))

TO = "WcQCFiCzwikQTTmPeafn73e3asC32ofyLr"
TREASURY = T.TREASURY

PLAN = {
    "to": TO,
    "amount": "1000.00000000",
    "change": "248.00000000",
    "fee": "0.00400000",
    "inputTotal": "1248.00400000",
    "inputSet": [{"txid": "a" * 64, "vout": 0},
                 {"txid": "b" * 64, "vout": 1}],
}

GOOD_OUT = [(TO, "1000.00000000"), (TREASURY, "248.00000000")]


def tx_for(outs, ins=None):
    ins = PLAN["inputSet"] if ins is None else ins
    return {"vin": [dict(i) for i in ins],
            "vout": [{"value": v, "scriptPubKey": {"address": a}} for a, v in outs]}


def verify(plan=PLAN, tx=None):
    T._verify_against_plan(plan, tx if tx is not None else tx_for(GOOD_OUT), "test")


accepts("a transaction that matches the plan exactly is accepted", verify)

refuses("a changed destination is refused",
        lambda: verify(tx=tx_for([("WrOnGaDdReSs11111111111111111111111", "1000.00000000"),
                                  (TREASURY, "248.00000000")])))

refuses("a changed amount is refused",
        lambda: verify(tx=tx_for([(TO, "1000.00000001"),
                                  (TREASURY, "247.99999999")])))

refuses("an extra output nobody planned is refused",
        lambda: verify(tx=tx_for(GOOD_OUT +
                                 [("WsOmEoNeElSe1111111111111111111111", "1.0")])))

refuses("an output paying no address at all is refused, not skipped",
        lambda: verify(tx={
            "vin": [dict(i) for i in PLAN["inputSet"]],
            "vout": [{"value": "1000.00000000", "scriptPubKey": {"address": TO}},
                     {"value": "248.00000000", "scriptPubKey": {"asm": "OP_RETURN"}}]}))

# The count was all the broadcaster ever checked, and two inputs is two inputs
# however different they are.
refuses("different inputs with the same count are refused",
        lambda: verify(tx=tx_for(GOOD_OUT, ins=[{"txid": "c" * 64, "vout": 0},
                                                {"txid": "d" * 64, "vout": 1}])),
        "two entirely different inputs matched a count of two")

refuses("the approved inputs in a different order are refused",
        lambda: verify(tx=tx_for(GOOD_OUT, ins=list(reversed(PLAN["inputSet"])))))

refuses("the same input spent twice is refused",
        lambda: verify(tx=tx_for(GOOD_OUT,
                                 ins=[PLAN["inputSet"][0], PLAN["inputSet"][0]])))

refuses("a transaction that does not conserve value is refused",
        lambda: verify(plan=dict(PLAN, inputTotal="1248.40400000")),
        "0.4 WAM appeared from nowhere and nothing noticed")

refuses("a plan that does not name its inputs is refused",
        lambda: verify(plan={k: v for k, v in PLAN.items() if k != "inputSet"}),
        "a plan written by the old script was accepted")


# ---------------------------------------------------------------------------
print()
print("%swhat a coin is worth is read, and not believed%s" % (BLD, OFF))

# The plan is written by the machine this tool exists to distrust, so these are
# plans written by an attacker who has it. The transaction in each of them pays
# exactly whom and what the plan says; only the coins it spends are not worth
# what the plan says they are, and the difference would go to a miner.

OURS = "76a914a101cf17c209638136abe19e14dc4e1c9987370f88ac"
ANOTHER = "76a914" + "11" * 20 + "88ac"
WAM = 100000000

# The reward of block 70,700, as the chain holds it: 2.5 to the treasury, 47.5
# to the miner, and a witness, which its id does not cover.
REWARD = ("45244d2a420999c9be8119ae11bee7b90dc2ba5014ebb2f27e7f9b76362703e7",
          "01000000000101" + "00" * 32 + "ffffffff1e032c1401112f56534c6162732d57"
          "414d2d506f6f6c2f0000041a00000010ffffffff0380b2e60e000000001976a914a101"
          "cf17c209638136abe19e14dc4e1c9987370f88ac803f1f1b01000000160014a68df3ab"
          "5fa3a4cab0c8f9fe5e7875c091aaf1f50000000000000000266a24aa21a9ede2f61c3f"
          "71d1defd3fa999dfa36953755c690689799962b48bebd836974e8cf90120" + "00" * 32
          + "00000000")


def reward(n, atoms=250000000, script=OURS):
    """A transaction that makes one coin: its id, and its bytes."""
    raw = (b"\x01\0\0\0" + b"\x01" + b"\0" * 32 + b"\xff" * 4 + b"\x04"
           + n.to_bytes(4, "little") + b"\xff" * 4 + b"\x01"
           + atoms.to_bytes(8, "little") + b"\x19" + bytes.fromhex(script) + b"\0" * 4)
    return hashlib.sha256(hashlib.sha256(raw).digest()).digest()[::-1].hex(), raw.hex()


def spending(made, amount, change, fee, total=None, **more):
    """A plan that spends the first coin of each of these transactions."""
    return dict({"to": TO, "from": TREASURY, "amount": amount, "change": change,
                 "fee": fee, "inputs": len(made), "unsignedHex": "00",
                 "inputTotal": round(amount + change + fee, 8) if total is None else total,
                 "inputSet": [{"txid": i, "vout": 0} for i, _ in made],
                 "previous": dict(made), "reason": "a payment"}, **more)


def preflight(plan):
    """All that is asked of a plan before the key, with the node's part played."""
    kept = T._offline_decode
    T._offline_decode = lambda args, raw: tx_for(
        [(plan["to"], plan["amount"]), (TREASURY, plan["change"])], ins=plan["inputSet"])
    try:
        return T._sign_preflight(None, plan, "plan.json")
    finally:
        T._offline_decode = kept


COINS = [reward(n) for n in range(600)]
HONEST = spending(COINS[:201], 500.0, 2.4940348, 0.0059652)


def honest_is_signed():
    coins, worth = preflight(HONEST)
    assert worth == 502.5 * WAM, worth
    assert coins[0] == {"txid": COINS[0][0], "vout": 0, "scriptPubKey": OURS,
                        "amount": "2.50000000"}, coins[0]


def real_reward():
    assert T._outputs_of(REWARD[1], REWARD[0], "test")[:2] == [
        (250000000, OURS), (4750000000, "0014a68df3ab5fa3a4cab0c8f9fe5e7875c091aaf1f5")]


check("an honest plan is signed, with what the coins are worth", honest_is_signed)
check("a reward of the live chain is read out of its own bytes", real_reward)

REPORTED = spending(COINS, 500.0, 2.0, 0.004)
refuses("600 coins under a label that says 502 are refused",
        lambda: preflight(REPORTED),
        "998 WAM would have gone to a miner, and the screen said 0.004",
        says="worth 1500.00000000 WAM, and it says 502.00400000")
refuses("and when the amounts are changed to add up to the label",
        lambda: preflight(dict(REPORTED, previous={
            i: raw.replace((250000000).to_bytes(8, "little").hex(),
                           (83667333).to_bytes(8, "little").hex()) for i, raw in COINS})),
        "the amounts beside the coins are as much the attacker's as the label",
        says="that are not that transaction")
refuses("a fee nobody would pay is refused, although every number is true",
        lambda: preflight(spending(COINS, 500.0, 2.0, 998.0)),
        says="this tool pays 0.01778106 at most")
refuses("a coin with no transaction beside it is refused",
        lambda: preflight(dict(HONEST, previous=dict(COINS[1:201]))),
        says="does not carry the transaction")
refuses("one whose transaction is another coin's is refused",
        lambda: preflight(dict(HONEST, previous={
            i: COINS[0][1] for i, _ in COINS[:201]})),
        says="that are not that transaction")
refuses("one whose transaction is cut short is refused",
        lambda: T._outputs_of(REWARD[1][:-2], REWARD[0], "test"),
        says="it is cut short")
refuses("or has something after it",
        lambda: T._outputs_of(REWARD[1] + "00", REWARD[0], "test"),
        says="something follows it")
refuses("or is not a transaction",
        lambda: T._outputs_of("ff" * 40, REWARD[0], "test"),
        says="cannot be read")
refuses("an output that transaction does not have is refused",
        lambda: preflight(dict(HONEST, inputSet=[
            {"txid": i, "vout": 1} for i, _ in COINS[:201]])),
        says="has no such output")
refuses("a coin that is not the treasury's is refused",
        lambda: preflight(spending(COINS[:200] + [reward(9, script=ANOTHER)],
                                   500.0, 2.4940348, 0.0059652)),
        says="not the treasury's")
refuses("a plan from before this is refused, and not signed on trust",
        lambda: preflight({k: v for k, v in HONEST.items() if k != "previous"}),
        says="older version")


def read_back(plan):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "plan.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(plan, f)
        return T._read_plan(path, "Nothing was signed.")


check("a plan comes back from its file as it went in",
      lambda: read_back(dict(HONEST, reason="Bounty to a — ب, 2 of 9")))
refuses("a reason that writes over the fee on the screen is refused",
        lambda: read_back(dict(HONEST, reason="a payment\x1b[A\r  fee   0.004 WAM")),
        says="command a terminal")
refuses("a transaction that is two arguments to the node is refused",
        lambda: read_back(dict(HONEST, unsignedHex="00\n00")),
        says="command a terminal")
refuses("a file that is not a plan is refused", lambda: read_back([HONEST]),
        says="is not a plan")


# ---------------------------------------------------------------------------
print()
print("%sone payment in parts, and no coin offered twice%s" % (BLD, OFF))


class FakeRpc:
    """A node that builds a transaction, and hands out the ones coins came from.

    _plan_part asks for nothing else and needs no chain, so the selection and
    the fee arithmetic are testable without one."""

    def __init__(self, made=None):
        self.calls, self.made = 0, made or {}

    def call(self, method, params=None):
        if method == "getrawtransaction":
            return self.made.get(params[0]) or MADE[params[0]]
        assert method == "createrawtransaction", method
        self.calls += 1
        return "00" * 10


MADE = dict(reward(n) for n in range(4200))


def treasury_pool(n, start_height=1):
    """n of the 2.5 WAM coinbase outputs the treasury is actually made of."""
    return [{"txid": txid, "vout": 0, "amount": 2.5, "height": start_height + i,
             "blockhash": "%064x" % i, "scriptPubKey": OURS}
            for i, txid in enumerate(list(MADE)[:n])]


def a_plan_is_fit_to_sign():
    plan = T._plan_part(FakeRpc(), treasury_pool(4200), 1248.75, TO, "r", 100, 1, 1)
    coins, worth = preflight(plan)
    assert len(coins) == plan["inputs"] == len(plan["previous"]), len(coins)
    assert worth == round(plan["inputTotal"] * WAM), worth


check("a plan carries all that the signer will ask of it", a_plan_is_fit_to_sign)
refuses("a node that hands out the wrong transaction stops the plan",
        lambda: T._plan_part(FakeRpc({next(iter(MADE)): REWARD[1]}),
                             treasury_pool(4200), 1248.75, TO, "r", 100, 1, 1),
        says="that are not that transaction")


class Refusing(http.server.BaseHTTPRequestHandler):
    """A node that will not do what it is asked, in the way a node says so."""

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        body = json.dumps({"result": None, "id": "treasury", "error": {
            "code": -8, "message": "duplicated address"}}).encode()
        self.send_response(500)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def ask_a_node_that_refuses():
    node = http.server.HTTPServer(("127.0.0.1", 0), Refusing)
    threading.Thread(target=node.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as d:
        conf = os.path.join(d, "wam.conf")
        with open(conf, "w", encoding="utf-8") as f:
            f.write("rpcuser=u\nrpcpassword=p\n")
        try:
            T.Rpc(conf, port=node.server_port).call("createrawtransaction")
        finally:
            node.shutdown()
            node.server_close()


refuses("what the node answers is passed on, and not only that it refused",
        ask_a_node_that_refuses, says="duplicated address")


def outpoints(plan):
    return {(i["txid"], i["vout"]) for i in plan["inputSet"]}


def parts_are_disjoint():
    pool = treasury_pool(4200)
    rpc = FakeRpc()
    built = [T._plan_part(rpc, pool, 1248.75, TO, "r", 100, i, 8)
             for i in range(1, 9)]
    assert rpc.calls == 8, rpc.calls
    seen = set()
    for plan in built:
        here = outpoints(plan)
        assert not (here & seen), "two parts spend the same output"
        seen |= here
    assert len(seen) == sum(p["inputs"] for p in built)


def pool_is_consumed():
    pool = treasury_pool(4200)
    before = len(pool)
    plan = T._plan_part(FakeRpc(), pool, 1248.75, TO, "r", 100, 1, 8)
    assert len(pool) == before - plan["inputs"], (len(pool), plan["inputs"])


def every_part_pays_its_amount():
    pool = treasury_pool(4200)
    rpc = FakeRpc()
    for i in range(1, 9):
        plan = T._plan_part(rpc, pool, 1248.75, TO, "r", 100, i, 8)
        assert plan["amount"] == 1248.75, plan["amount"]
        assert plan["to"] == TO
        # value is conserved: what came in is what went out, plus the fee
        total = round(plan["amount"] + plan["change"] + plan["fee"], 8)
        assert total == round(plan["inputTotal"], 8), (total, plan["inputTotal"])


def a_short_pool_is_refused():
    # eight parts of 1248.75 need about 4,000 outputs; 600 is one part's worth
    pool = treasury_pool(600)
    rpc = FakeRpc()
    T._plan_part(rpc, pool, 1248.75, TO, "r", 100, 1, 8)
    dies(lambda: T._plan_part(rpc, pool, 1248.75, TO, "r", 100, 2, 8),
         "the second part was planned out of coins that are not there")


check("eight parts cut from one scan share no output", parts_are_disjoint)
check("a part removes what it spends from the pool", pool_is_consumed)
check("every part pays its amount and conserves value",
      every_part_pays_its_amount)
check("a part that cannot be funded is refused, not shrunk",
      a_short_pool_is_refused)


def named(i, n):
    return T._part_name("treasury-plan.json", i, n)


def parts_are_named():
    assert named(2, 8) == "treasury-plan-2of8.json", named(2, 8)
    assert named(8, 8) == "treasury-plan-8of8.json", named(8, 8)
    assert T._part_name("x", 1, 2) == "x-1of2.json", T._part_name("x", 1, 2)


check("the parts are named so a person can see which is which",
      parts_are_named)


# --- the signer will not use one key on two different payments -------------

def plan_with(to=TO, ins=None, n=0):
    return {"to": to, "amount": 1248.75,
            "inputSet": ins if ins is not None
            else [{"txid": "%064x" % (n * 10 + k), "vout": 0} for k in range(3)]}


def batch_ok():
    assert T._batch_problem(["a.json", "b.json"],
                            [plan_with(n=1), plan_with(n=2)]) is None


def batch_two_destinations():
    why = T._batch_problem(["a.json", "b.json"],
                           [plan_with(n=1),
                            plan_with(to=TREASURY, n=2)])
    assert why and "different addresses" in why, why


def batch_shared_outpoint():
    shared = [{"txid": "c" * 64, "vout": 0}]
    why = T._batch_problem(["a.json", "b.json"],
                           [plan_with(ins=shared), plan_with(ins=shared)])
    assert why and "both spend" in why, why


def batch_nameless_inputs():
    why = T._batch_problem(["a.json", "b.json"],
                           [plan_with(n=1), {"to": TO}])
    assert why and "does not name the outputs" in why, why


check("two parts to one address with distinct coins are one payment", batch_ok)
check("two parts to different addresses are refused as one signing",
      batch_two_destinations)
check("two parts spending the same coin are refused before the key is asked",
      batch_shared_outpoint)
check("a part that names no inputs is refused, not skipped",
      batch_nameless_inputs)

# ---------------------------------------------------------------------------
print()
print("=" * 66)
if not failed:
    print("  %s%s%d checks passed%s" % (GRN, BLD, passed, OFF))
else:
    print("  %s%s%d failed%s, %d passed" % (RED, BLD, len(failed), OFF, passed))
    for f in failed:
        print("    - %s" % f)
print("=" * 66)
print()
sys.exit(1 if failed else 0)
