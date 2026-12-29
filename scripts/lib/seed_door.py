#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  seed_door.py -- knock on a node's door the way a new node does
# ===========================================================================
#
#      python3 seed_door.py '{"magic": "57414d21", "seconds": 6,
#                             "names": [["x9.seed1.wamcoin.org", 9555]]}'
#
#  Not run by hand: scripts/check_seed_doors.py sends this file's text to one
#  of our servers and reads what it prints. So it is one file, standard
#  library only, and it judges nothing. For every name it says what the name
#  resolves to, and at each address whether a node of this network shakes
#  hands, how high it stands and how many other nodes it hands out.
# ===========================================================================

import concurrent.futures
import hashlib
import json
import os
import socket
import struct
import sys
import time

# Larger than any message a node may send. A length above it is somebody
# else's protocol, or somebody trying to fill this machine's memory.
LONGEST = 4_000_000


def frame(magic, command, payload=b""):
    digest = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return (magic + command.encode().ljust(12, b"\0")
            + struct.pack("<I", len(payload)) + digest + payload)


def varint(buf, at):
    first = buf[at]
    if first < 253:
        return first, at + 1
    if first == 253:
        return struct.unpack_from("<H", buf, at + 1)[0], at + 3
    return struct.unpack_from("<I", buf, at + 1)[0], at + 5


def hello():
    nowhere = struct.pack("<Q", 0) + b"\0" * 10 + b"\xff\xff" + b"\0" * 6
    agent = b"/wam-seed-check:1/"
    return (struct.pack("<iQq", 70016, 0, int(time.time())) + nowhere + nowhere
            + os.urandom(8) + bytes([len(agent)]) + agent
            + struct.pack("<i", 0) + b"\0")


def knock(host, port, magic, seconds, linger):
    """One knock. Never raises, and is over in about `seconds`."""
    end = time.monotonic() + seconds
    met = {"ok": False, "why": "does not answer", "agent": None,
           "height": None, "gave": None}
    try:
        with socket.create_connection((host, port), seconds) as s:
            met["why"] = "opens and says nothing"
            s.sendall(frame(magic, "version", hello()))
            buf = b""
            while time.monotonic() < end and (met["gave"] or 0) < 2:
                s.settimeout(max(0.1, end - time.monotonic()))
                piece = s.recv(65536)
                if not piece:
                    if not met["ok"]:
                        met["why"] = "hangs up"
                    break
                buf += piece
                while len(buf) >= 24:
                    if buf[:4] != magic:
                        return dict(met, ok=False, why="belongs to another network")
                    size = struct.unpack_from("<I", buf, 16)[0]
                    if size > LONGEST:
                        return dict(met, ok=False, why="does not speak our protocol")
                    if len(buf) < 24 + size:
                        break
                    command = buf[4:16].rstrip(b"\0")
                    body, buf = buf[24:24 + size], buf[24 + size:]
                    if command == b"version":
                        n, at = varint(body, 80)
                        met["agent"] = body[at:at + n].decode("utf-8", "replace")
                        met["height"] = struct.unpack_from("<i", body, at + n)[0]
                        s.sendall(frame(magic, "verack"))
                    elif command == b"verack" and met["height"] is not None:
                        # In. What is left is a courtesy: a node sends its
                        # addresses when its own timer says, at once or a
                        # minute later, so not having them yet means nothing.
                        met.update(ok=True, why=None)
                        end = min(end, time.monotonic() + linger)
                        s.sendall(frame(magic, "getaddr"))
                    elif command == b"ping":
                        s.sendall(frame(magic, "pong", body))
                    elif command == b"addr":
                        met["gave"] = max(met["gave"] or 0, varint(body, 0)[0])
    except socket.timeout:
        pass
    except ConnectionRefusedError:
        met["why"] = "refuses the connection"
    except ConnectionError:
        if not met["ok"]:
            met["why"] = "hangs up"
    except (OSError, struct.error, IndexError) as e:
        if not met["ok"]:
            met["why"] = ("cannot be reached" if met["why"] == "does not answer"
                          else f"breaks off ({type(e).__name__})")
    return met


def visit(host, port, magic, seconds=6, linger=3, tries=3):
    """One door, knocked on `tries` times whatever the first one says.

    A packet lost between two continents is not a node that stopped, so one
    knock never calls a door shut. Nor does one call it open: a node with no
    seat left takes the connection and drops it, lets the next one in when
    somebody leaves, and a check that stopped at the first good answer would
    report a door that turns half its visitors away as a healthy one.
    """
    best, dropped = None, 0
    for turn in range(tries):
        if turn:
            time.sleep(1)
        inside = best is not None and best["ok"]
        met = knock(host, port, magic, seconds, 0 if inside else linger)
        dropped += met["why"] == "hangs up"
        if best is None or (met["ok"] and not inside):
            best = met
    return dict(best, dropped=dropped, knocks=tries)


def look(name, port, magic, seconds):
    """Everything behind one name."""
    try:
        real, _, addresses = socket.gethostbyname_ex(name)
    except OSError:
        return {"name": name, "alias": None, "doors": []}
    real = real.rstrip(".")
    seen = {"name": name, "doors": [],
            "alias": real if real.lower() != name.lower() else None}
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for address, met in zip(addresses, pool.map(
                lambda a: visit(a, port, magic, seconds), addresses)):
            seen["doors"].append(dict(met, address=address))
    return seen


def main():
    ask = json.loads(sys.argv[1])
    magic = bytes.fromhex(ask["magic"])
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        print(json.dumps(list(pool.map(
            lambda n: look(n[0], n[1], magic, ask.get("seconds", 6)),
            ask["names"]))))


if __name__ == "__main__":
    main()
