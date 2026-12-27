#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_signing_stays_on_this_machine.py
===============================================================================

     python3 scripts/test/test_signing_stays_on_this_machine.py

 WHY THIS EXISTS

 treasury_spend.py sign is described in its own help as "sign it where the
 key is (offline)". The whole design is a plan that crosses removable media
 to a machine that has never been on a network.

 --rpcconnect defaulted to 127.0.0.1 and accepted anything. signing calls
 signrawtransactionwithkey, which sends the WIF to whatever node it reaches,
 over HTTP, with no transport encryption. So one wrong word on the command
 line -- a host copied from the `plan` step, which legitimately talks to a
 remote node, or a tab-complete out of shell history -- posts the treasury
 private key to another machine. Nothing reports it, because the remote node
 signs correctly and returns a valid transaction. The key has simply been
 somewhere else, which for this key is the entire threat model.

 Reported by mpit, 10 December 2026.

 WHAT IS CHECKED

 That a remote --rpcconnect is refused BEFORE the key is asked for, and that
 loopback still gets past the check. Driven through the real script: a
 rewrite that reaches the same guarantee another way passes.

 The plan file is deliberately absent, so a run that gets past the host
 check dies on the missing file -- which is how this test tells "the host
 was accepted" from "the host was refused" without ever holding a key.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "treasury_spend.py"

GRN, RED, OFF = "\033[32m", "\033[31m", "\033[0m"
failures: list[str] = []
passes = 0

# Addresses that are not this machine. Documentation ranges and private
# ranges both: a container bridge is the realistic mistake, and a key that
# crosses a bridge has crossed a network.
REMOTE = ["203.0.113.9", "198.51.100.4", "10.0.0.5", "192.168.1.50",
          "172.17.0.2", "2001:db8::1", "example.com", "node.internal",
          "0.0.0.0", "169.58.159.165"]

LOCAL = ["127.0.0.1", "127.0.0.53", "::1", "[::1]", "localhost", "LOCALHOST"]


def check(name: str, condition: bool, detail: str = "") -> None:
    global passes
    if condition:
        passes += 1
        print(f"  {GRN}ok{OFF}    {name}")
    else:
        failures.append(name)
        print(f"  {RED}FAIL{OFF}  {name}")
        if detail:
            for line in detail.strip().splitlines():
                print(f"        {line}")


def run(host: str, plan: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "sign",
         "--rpcconnect", host, "--in", str(plan)],
        cwd=str(ROOT), capture_output=True, text=True, timeout=60)


def main() -> int:
    print(f"\n\033[1m  the key is signed with, not sent somewhere{OFF}\n")

    with tempfile.TemporaryDirectory() as tmp:
        missing = Path(tmp) / "no-such-plan.json"

        for host in REMOTE:
            r = run(host, missing)
            said = (r.stdout + r.stderr)
            refused = ("NOT this machine" in said
                       or "will not resolve" in said)
            check(f"{host} is refused",
                  r.returncode != 0 and refused,
                  f"exit {r.returncode}; it said:\n{said.strip()[:300]}\n"
                  f"The treasury private key would be posted to that host.")

        for host in LOCAL:
            r = run(host, missing)
            said = (r.stdout + r.stderr)
            check(f"{host} gets past the host check",
                  "NOT this machine" not in said and "will not resolve" not in said,
                  f"loopback was refused, so the tool cannot sign at all:\n"
                  f"{said.strip()[:300]}")

        # The refusal must land before anything asks for a key. The plan file
        # does not exist, so a tool that checked the host late would report
        # the missing file instead -- and would have read the plan, printed
        # the preflight, and prompted, in that order, on a real plan.
        r = run("203.0.113.9", missing)
        check("and the refusal comes before the plan is even read",
              "no-such-plan" not in (r.stdout + r.stderr),
              "the host was checked after the plan was read, which on a real "
              "plan means\n        after the preflight and at the key prompt")

    print()
    if failures:
        print(f"{RED}\033[1m  {len(failures)} failed{OFF}")
        for f in failures:
            print(f"        {f}")
        return 1
    print(f"{GRN}\033[1m  {passes} passed: the key does not leave the machine "
          f"it is typed on{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
