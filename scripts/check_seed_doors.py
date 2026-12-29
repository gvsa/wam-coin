#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_seed_doors.py -- does a newcomer get in through every seed name?
# ===========================================================================
#
#      python3 scripts/check_seed_doors.py
#      python3 scripts/check_seed_doors.py --from <one of our servers>
#
#  WHY THIS EXISTS
#
#  check_dns_seeds.sh asks whether the seed names resolve, and a name goes on
#  resolving to a machine that was switched off a month ago. And since
#  December 2026 a seed name may be carried by another operator's node, which
#  no other check of ours ever looks at: if it stopped, nothing here would say
#  so, and the day we needed it would be the day we learned.
#
#  So this does at each door what a new node does. It opens the connection,
#  shakes hands, and asks for other nodes.
#
#  WHAT IS A FINDING
#
#    a seed name behind which no node answers
#    a node with no seat left, which takes the connection and drops it
#    a door that opens on another network, or stands far behind the others
#    every open door leading to one single machine
#
#  A machine that is off while another behind the same name answers is said,
#  in yellow, and is not a failure: that is what several addresses are for.
#
#  FROM A SERVER, NEVER FROM HERE
#
#  What matters is what the internet sees, and a developer's own address has
#  no business in other people's node logs. The knocking is done by
#  scripts/lib/seed_door.py on whichever of our servers answers first.
#
#  An address in our own zone is ours and is printed. Another operator is
#  named by the host name they gave us and never by address.
# ===========================================================================

import argparse
import concurrent.futures
import json
import os
import pathlib
import re
import shlex
import socket
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(HERE / "lib")]
import quoted  # noqa: E402
from wamssh import run as ask_server, UNREACHABLE  # noqa: E402

# What a new node puts before a seed name: NODE_NETWORK | NODE_WITNESS.
PREFIX = "x9."

# Forty minutes of blocks. A healthy node is never this far behind another,
# and one that is hands every newcomer an old chain to start from.
FAR_BEHIND = 20

GRN, RED, YLW, BLD, OFF = "\033[32m", "\033[31m", "\033[33m", "\033[1m", "\033[0m"


def source(*parts):
    return quoted.strip_quoted(
        ROOT.joinpath(*parts).read_text(encoding="utf-8", errors="replace"))


def mainnet():
    """The seed names, the network's mark and its port, out of the program."""
    text = source("src", "wam", "chainparams.cpp")
    # Mainnet is written first, and testnet begins where the mark is set again.
    main = text[:text.index("pchMessageStart[0]",
                            text.index("pchMessageStart[3]"))]
    names = [n.rstrip(".") for n in
             re.findall(r'vSeeds\.emplace_back\("([^"]+)"\)', main)]
    mark = "".join(b for _, b in sorted(re.findall(
        r"pchMessageStart\[(\d)\]\s*=\s*0x([0-9a-fA-F]{2})", main)))
    port = re.search(r"WAM_MAINNET_P2P_PORT\s*=\s*(\d+)",
                     source("src", "wam", "wam-params.h"))
    if not names or len(mark) != 8 or not port:
        raise ValueError("the seeds could not be read out of the program")
    return names, mark, int(port.group(1))


def servers():
    """The same list deploy.sh and the borrowed-tool checks use."""
    said = os.environ.get("WAM_TOOL_HOSTS") or re.search(
        r'WAM_TOOL_HOSTS:-([^}]+)\}',
        (HERE / "lib" / "elsewhere.sh").read_text(encoding="utf-8")).group(1)
    return said.split()


def awake(hosts):
    """Those of them that take an SSH connection, in the order given."""
    def up(host):
        try:
            socket.create_connection((host, 22), 6).close()
            return True
        except OSError:
            return False
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        return [h for h, yes in zip(hosts, pool.map(up, hosts)) if yes]


def judge(seen):
    """[(level, sentence)], level one of ok, warn, bad."""
    said = []
    heights = [d["height"] for s in seen for d in s["doors"] if d["ok"]]
    best = max(heights, default=0)
    machines = {d["address"] for s in seen for d in s["doors"] if d["ok"]}

    for s in seen:
        carried = f", carried by {s['alias']}" if s["alias"] else ""
        name = s["name"][len(PREFIX):] if s["name"].startswith(PREFIX) else s["name"]
        opened = [d for d in s["doors"] if d["ok"]]
        shut = [d for d in s["doors"] if not d["ok"]]

        if not s["doors"]:
            said.append(("bad", f"{name} does not resolve: nobody new comes in by it"))
            continue
        if not opened:
            why = ", ".join(sorted({d["why"] for d in shut}))
            said.append(("bad", f"{name}{carried}: no node answers behind it ({why})"))
            continue

        late = [d for d in opened if best - d["height"] > FAR_BEHIND]
        for d in late:
            said.append(("bad", f"{name}{carried}: a node behind it is "
                                f"{best - d['height']} blocks behind the others"))
        if len(late) < len(opened):
            top = max(opened, key=lambda d: d["height"])
            gave = max(d["gave"] or 0 for d in opened)
            said.append(("ok", f"{name}{carried}: {len(opened)} of "
                               f"{len(s['doors'])} open, {top['agent']} at "
                               f"{top['height']}"
                               + (f", hands out {gave} other nodes"
                                  if gave > 1 else "")))
        for d in opened:
            if d.get("dropped"):
                said.append(("bad", f"{name}: {s['alias'] or d['address']} is full, it "
                                    f"dropped {d['dropped']} of {d['knocks']} knocks. "
                                    f"Raise maxconnections there"))
        for d in shut:
            who = s["alias"] or d["address"]
            said.append(("warn", f"{name}: {who} {d['why']}"))

    if len(machines) == 1 and len(seen) > 1:
        said.append(("bad", "every open door leads to one machine: if it stops, "
                            "nobody new can join the network"))
    return said


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="host", action="append",
                    help="the server to knock from; may be given again")
    args = ap.parse_args()

    print(f"\n{BLD}a newcomer gets in through every seed name{OFF}")
    names, mark, port = mainnet()
    spec = json.dumps({"magic": mark, "seconds": 6,
                       "names": [[PREFIX + n, port] for n in names]})
    knock = (HERE / "lib" / "seed_door.py").read_text(encoding="utf-8")

    seen, last = None, "none of our servers takes an SSH connection"
    for host in awake(args.host or servers()):
        rc, out = ask_server(host, f"python3 -I - {shlex.quote(spec)} "
                                   f"<<'END_OF_KNOCK'\n{knock}\nEND_OF_KNOCK\n",
                             timeout=60)
        if rc == 0:
            seen = json.loads(out)
            print(f"  asked from {host}")
            break
        last = f"{host}: {out.strip()[:120] if rc == UNREACHABLE else f'exit {rc}'}"
    if seen is None:
        # Exit 2: the question could not be put. Not a finding about a seed.
        print(f"  {YLW}!!{OFF}    could not ask: {last}\n")
        return 2

    said = judge(seen)
    for level, sentence in said:
        mark_ = {"ok": f"{GRN}ok{OFF}  ", "warn": f"{YLW}!!{OFF}  ",
                 "bad": f"{RED}FAIL{OFF}"}[level]
        print(f"  {mark_}  {sentence}")
    print()
    return 1 if any(level == "bad" for level, _ in said) else 0


if __name__ == "__main__":
    sys.exit(main())
