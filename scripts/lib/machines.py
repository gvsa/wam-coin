# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""machines.py -- the machines this project runs, read from the one list of
them, deploy/machines.txt.

    running()      [("Singapore", "192.0.2.1"), ...], in the order of the list
    addresses()    their addresses alone
    first()        one of them, for a question that needs one node to answer it
    gone()         [(place, address), ...] that were ours, and belong to
                   somebody else now
    others()       running(), without the machine this is run on
    here()         the address of the machine this is run on, or None when it
                   is not one of the list

A line that cannot be read raises ValueError, and so does a list that names no
machine: half a list looks exactly like a whole one.
"""
import ipaddress
import pathlib
import subprocess

FILE = pathlib.Path(__file__).resolve().parents[2] / "deploy" / "machines.txt"


def read(path=FILE):
    path = pathlib.Path(path)
    out, seen = [], set()
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        field = line.split("#", 1)[0].split()
        if not field:
            continue
        where = f"{path.name}, line {n}"
        if len(field) != 3 or field[2] not in ("runs", "gone"):
            raise ValueError(f"{where}: {line.strip()!r} is not "
                             f"`address place runs` or `address place gone`")
        address, place, state = field
        ipaddress.ip_address(address)
        if address in seen:
            raise ValueError(f"{where}: {address} is there twice")
        seen.add(address)
        out.append((address, place, state))
    if not any(state == "runs" for _, _, state in out):
        raise ValueError(f"{path.name} names no machine that runs")
    return out


def running(path=FILE):
    return [(place, address) for address, place, state in read(path)
            if state == "runs"]


def gone(path=FILE):
    return [(place, address) for address, place, state in read(path)
            if state == "gone"]


def addresses(path=FILE):
    return [address for _, address in running(path)]


def first(path=FILE):
    return addresses(path)[0]


def here(path=FILE):
    try:
        own = subprocess.run(["hostname", "-I"], capture_output=True,
                             text=True, timeout=10).stdout.split()
    except (OSError, subprocess.SubprocessError):
        own = []
    return next((a for a in addresses(path) if a in own), None)


def others(path=FILE):
    me = here(path)
    return [(place, address) for place, address in running(path)
            if address != me]
