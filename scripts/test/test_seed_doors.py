#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""A seed name is judged by the node behind it, and one of them stays ours.

    python3 scripts/test/test_seed_doors.py

Everything here is on loopback: the nodes knocked on are a few lines each,
listening on 127.0.0.1, and no name is looked up outside this machine.

Two checks are held. scripts/check_seed_doors.py must tell a door that opens
from one that is shut, silent, somebody else's or far behind, must not take
one lost packet for a stopped node, and must never print another operator's
address. scripts/check_dnssec.py must accept a seed carried by another
operator, whose zone we do not sign, and refuse the day none is left that is
ours and signed.
"""

import contextlib
import importlib
import io
import os
import pathlib
import re
import socket
import struct
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "lib")]
import check_dnssec as dnssec      # noqa: E402
import check_seed_doors as doors   # noqa: E402
import machines                    # noqa: E402
import quoted                      # noqa: E402
import seed_door as door           # noqa: E402

MARK = bytes.fromhex("57414d21")
failed = []


def case(name, held, seen=""):
    print(f"  {'ok  ' if held else 'FAIL'}  {name}" + ("" if held else f"\n        {seen}"))
    if not held:
        failed.append(name)


class Node:
    """The far side of a door. `plays` gets each connection in turn."""

    def __init__(self, *plays):
        self.at = socket.create_server(("127.0.0.1", 0))
        self.port = self.at.getsockname()[1]
        self.visits = 0
        threading.Thread(target=self.serve, args=(plays,), daemon=True).start()

    def serve(self, plays):
        while True:
            try:
                s, _ = self.at.accept()
            except OSError:
                return
            play = plays[min(self.visits, len(plays) - 1)]
            self.visits += 1
            with s, contextlib.suppress(OSError):
                play(s)


def version(height, mark=MARK):
    agent = b"/WAM:0.1.17/"
    return door.frame(mark, "version", struct.pack("<iQq", 70016, 9, 0) + b"\0" * 60
                      + bytes([len(agent)]) + agent + struct.pack("<i", height) + b"\1")


def heard(s, command):
    """Read until the visitor says `command`."""
    buf = b""
    while command.ljust(12, b"\0") not in buf:
        piece = s.recv(4096)
        if not piece:
            return
        buf += piece


def healthy(s):
    heard(s, b"version")
    s.sendall(version(500) + door.frame(MARK, "verack"))
    heard(s, b"getaddr")
    s.sendall(door.frame(MARK, "addr", bytes([5]) + b"\0" * 150))
    time.sleep(0.2)


def slow_to_share(s):
    heard(s, b"version")
    s.sendall(version(500) + door.frame(MARK, "verack"))
    time.sleep(1.5)


def silent(s): time.sleep(1.5)
def hangs_up(s): pass


def elsewhere(s):
    s.sendall(version(500, bytes.fromhex("f9beb4d9")))
    time.sleep(0.2)


def flood(s):
    s.sendall(MARK + b"version\0\0\0\0\0" + struct.pack("<I", 2**31) + b"\0" * 4)
    time.sleep(0.2)


def nonsense(s):
    s.sendall(door.frame(MARK, "version", b"\0" * 20))
    time.sleep(0.2)


def go(*plays, **how):
    node = Node(*plays)
    t = time.monotonic()
    met = door.visit("127.0.0.1", node.port, MARK,
                     **{"seconds": 1, "linger": 0.5, "tries": 1, **how})
    return met, node, time.monotonic() - t


print("\nthe knock")
met, _, _ = go(healthy)
case("a node of ours lets a newcomer in", met["ok"] and met["height"] == 500
     and met["agent"] == "/WAM:0.1.17/" and met["gave"] == 5, met)
met, _, took = go(slow_to_share)
case("a node that has not sent its addresses yet is open all the same",
     met["ok"] and met["gave"] is None and took < 1.4, (met, took))
for play, why in ((silent, "opens and says nothing"), (hangs_up, "hangs up"),
                  (elsewhere, "belongs to another network"),
                  (flood, "does not speak our protocol"),
                  (nonsense, "breaks off")):
    met, _, took = go(play)
    case(f"a door that {why} is shut", not met["ok"] and why in met["why"]
         and took < 1.8, (met, took))
with socket.create_server(("127.0.0.1", 0)) as spare:
    free = spare.getsockname()[1]
met = door.visit("127.0.0.1", free, MARK, seconds=3, tries=1)
case("a closed port is shut", not met["ok"] and met["why"] in
     ("refuses the connection", "does not answer"), met)
met, node, _ = go(silent, healthy, tries=3)
case("one bad knock is not a stopped node", met["ok"] and met["dropped"] == 0
     and node.visits == 3, met)
met, node, _ = go(silent, tries=3)
case("three are", not met["ok"] and node.visits == 3, (met, node.visits))
met, node, _ = go(healthy, hangs_up, healthy, tries=3)
case("a door that opens and then drops the next visitor is known for it",
     met["ok"] and met["gave"] == 5 and met["dropped"] == 1, met)
node = Node(healthy)
found = door.look("127.0.0.1", node.port, MARK, 1)
case("a name is reported with what is behind it", found["alias"] is None
     and [d["address"] for d in found["doors"]] == ["127.0.0.1"]
     and found["doors"][0]["ok"], found)


def at(address, height=500, ok=True, why=None):
    return {"address": address, "ok": ok, "why": why, "agent": "/WAM:0.1.17/",
            "height": height if ok else None, "gave": 9 if ok else None}


def name(n, *behind, alias=None):
    return {"name": f"x9.seed{n}.wamcoin.org", "alias": alias, "doors": list(behind)}


def full(door_, dropped):
    return dict(door_, dropped=dropped, knocks=3)


def judged(*seen):
    said = doors.judge(list(seen))
    return ([l for l, _ in said].count("bad"), [l for l, _ in said].count("warn"),
            "\n".join(s for _, s in said))


OURS, OURS2, THEIRS = "192.0.2.1", "192.0.2.2", "198.51.100.7"
other = name(2, at(THEIRS), alias="node.example")

print("\nthe judgement")
bad, warn, said = judged(name(1, at(OURS), at(OURS2)), other)
case("two operators, all open: nothing to say", (bad, warn) == (0, 0), said)
bad, warn, said = judged(name(1, at(OURS), at(OURS2, ok=False, why="does not answer")), other)
case("one of our machines off is said, not failed", (bad, warn) == (0, 1)
     and OURS2 in said, said)
bad, _, said = judged(name(1, at(OURS)), name(
    2, at(THEIRS, ok=False, why="does not answer"), alias="node.example"), name(3, at(OURS2)))
case("a seed whose node stopped is a finding, by its host name", bad == 1
     and "node.example" in said, said)
case("and never by its address", THEIRS not in said, said)
_, _, said = judged(name(1, at(OURS)), name(
    2, at(THEIRS), at("198.51.100.8", ok=False, why="does not answer"), alias="node.example"))
case("nor when one of two is off", "198.51.100" not in said, said)
bad, _, said = judged(name(1, at(OURS)), name(2), name(3, at(OURS2)))
case("a name that does not resolve is a finding", bad == 1, said)
bad, _, said = judged(name(1, at(OURS)), name(2, at(OURS)), name(3, at(OURS)))
case("three names on one machine is a finding", bad == 1 and "one machine" in said, said)
bad, _, said = judged(name(1, at(OURS)), name(2, at(THEIRS, 300), alias="node.example"))
case("a door that opens on an old chain is a finding", bad == 1 and "200 blocks" in said, said)
bad, _, said = judged(name(1, at(OURS)), name(2, at(THEIRS, 497), alias="node.example"))
case("a few blocks behind is not", bad == 0, said)

bad, _, said = judged(name(1, full(at(OURS), 0)), name(2, full(at(THEIRS), 0), alias="node.example"))
case("a door that took every knock is not full", bad == 0, said)
bad, _, said = judged(name(1, full(at(OURS), 1)), other)
case("a node with no seat left is a finding", bad == 1 and "full" in said
     and OURS in said, said)
bad, _, said = judged(name(1, at(OURS)), name(2, full(at(THEIRS), 2), alias="node.example"))
case("another operator's too, by its host name", bad == 1 and "node.example is full" in said
     and THEIRS not in said, said)



def written(*parts):
    """A file of ours without the author's quotations of what it used to say."""
    return quoted.strip_quoted(
        HERE.parent.parent.joinpath(*parts).read_text(encoding="utf-8"))


floor = re.search(r'"\$conn" -lt (\d+) *\] && conn=(\d+)',
                  written("scripts", "apply_host_limits.sh"))
laptop = re.search(r"^maxconnections=(\d+)$", written("install.sh"), re.M)
case("no seed of ours is given fewer seats than a stranger's laptop",
     bool(floor and laptop) and floor[1] == floor[2] and int(floor[1]) >= int(laptop[1]),
     (floor and floor.groups(), laptop and laptop.groups()))

names, mark, port = doors.mainnet()
case("the names, the mark and the port come out of the program",
     len(names) >= 3 and all(n.startswith("seed") for n in names)
     and mark == "57414d21" and port == 9555, (names, mark, port))


print("\nthe signature")


def signed_check(answers):
    """check_dnssec.main() over a zone we describe, with no network."""
    module = importlib.reload(dnssec)
    module.seeds_from_chainparams = lambda: sorted(answers)

    def query(_base, asked, rrtype):
        if rrtype == "DS":
            return {"AD": True, "Answer": [{"type": 43}]}
        if rrtype == "DNSKEY":
            return {"AD": True, "Answer": [{"type": 48}, {"type": 46}]}
        return answers[asked[len(module.SEED_PREFIX):]]
    module.query = query
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = module.main()
    return rc, out.getvalue()


mine = {"AD": True, "Answer": [{"type": 1, "data": OURS}]}
unsigned = dict(mine, AD=False)
away = {"AD": False, "Answer": [{"type": 5, "data": "node.example."},
                                {"type": 1, "data": THEIRS}]}
rc, out = signed_check({"seed1.wamcoin.org": mine, "seed2.wamcoin.org": away})
case("a seed another operator carries is no complaint", rc == 0 and "!!" not in out
     and "node.example" in out and THEIRS not in out, out)
rc, out = signed_check({"seed1.wamcoin.org": away, "seed2.wamcoin.org": away})
case("none left that is ours and signed is a finding", rc == 1, out)
rc, out = signed_check({"seed1.wamcoin.org": mine, "seed2.wamcoin.org": unsigned})
case("our own name answering unsigned is still said", "!!" in out
     and "seed2" in out, out)
rc, out = signed_check({"seed1.wamcoin.org": mine, "seed2.wamcoin.org": {
    "AD": False, "Answer": [{"type": 5, "data": "www.wamcoin.org."},
                            {"type": 1, "data": OURS}]}})
case("an alias inside our own zone is not another operator", "!!" in out, out)

# ---- who it knocks from ----------------------------------------------------
os.environ.pop("WAM_TOOL_HOSTS", None)
case("it knocks from the machines of the one list",
     doors.servers() == machines.addresses(), doors.servers())
os.environ["WAM_TOOL_HOSTS"] = "192.0.2.7 192.0.2.8"
case("or from the ones it is told",
     doors.servers() == ["192.0.2.7", "192.0.2.8"], doors.servers())
del os.environ["WAM_TOOL_HOSTS"]

print(f"\n  {len(failed)} failed\n" if failed else "\n  every case holds\n")
sys.exit(1 if failed else 0)
