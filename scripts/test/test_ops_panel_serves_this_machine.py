#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_ops_panel_serves_this_machine.py
===============================================================================

     python3 scripts/test/test_ops_panel_serves_this_machine.py

 WHY THIS EXISTS

 ops/ops.py's own header says the panel needs no password, no TLS and no
 public address because "it is not on the internet at all. It binds to
 127.0.0.1, which no other machine can reach."

 That is true of every other machine and false of the operator's own
 browser. A page at a name the attacker controls resolves first to their
 server and then, seconds later, to 127.0.0.1 -- DNS rebinding -- and the
 browser treats the second answer as the same origin as the first. A plain
 fetch("/state.json") from that page reads everything this server knows.

 Which is what the same file says must never be published: which service is
 down, which machine is tight on memory, how old each backup is, every probe
 result per host -- "a map for anybody who wants to attack this network: it
 names the weak machine and the hour nobody is watching". And the panel is
 exactly what an operator leaves running, by a scheduled task this file
 describes, at login and every ten minutes.

 The handler also served the whole directory -- directory=HERE -- so the
 same request could fetch /ops.py, which carries the HOSTS table with the
 production servers' addresses.

 Reported by Satyhuu, 22 December 2026.

 WHAT IS CHECKED

 The real Handler, on a real socket, with the module's state left as the
 import leaves it. Nothing here reaches a production host: the collector
 threads are never started, so no ssh and no network call happens. The
 requests are made with a raw socket so the Host header can be set to a name
 a browser would send after a rebind, which no HTTP client library will do.
"""
from __future__ import annotations

import http.server
import importlib.util
import socket
import socketserver
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OPS = ROOT / "ops" / "ops.py"

GRN, RED, OFF = "\033[32m", "\033[31m", "\033[0m"
failures: list[str] = []
passes = 0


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


def load_ops():
    """Import ops.py without running its collectors.

    It guards its threads behind __main__, so importing it as a module gives
    the Handler and nothing that touches a server.
    """
    spec = importlib.util.spec_from_file_location("wam_ops_under_test", OPS)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def ask(port: int, path: str, host_header: str, method: str = "GET",
        extra: str = "") -> tuple[int, bytes]:
    """One request, with the Host header set to whatever we like.

    A raw socket because no HTTP library will send a Host that disagrees
    with the address it dialled -- and that disagreement IS the attack.
    """
    req = (f"{method} {path} HTTP/1.1\r\n"
           f"Host: {host_header}\r\n"
           f"{extra}"
           f"Connection: close\r\n\r\n").encode()
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(req)
        chunks = []
        while True:
            b = s.recv(65536)
            if not b:
                break
            chunks.append(b)
    raw = b"".join(chunks)
    status = int(raw.split(b" ", 2)[1]) if raw.startswith(b"HTTP/") else 0
    return status, raw


def main() -> int:
    print(f"\n\033[1m  the operator's panel answers the operator's machine{OFF}\n")

    if not OPS.is_file():
        print(f"  {RED}FAIL{OFF}  {OPS} is missing")
        return 1

    mod = load_ops()

    # A state with a recognisable secret in it, so a leak is visible rather
    # than inferred. Never a real host: this test must not learn one.
    with mod._lock:
        mod._state.clear()
        mod._state["canary"] = "THE-WEAK-MACHINE-AND-THE-HOUR"

    class Quiet(mod.Handler):
        def log_message(self, *a):            # one line per request, suppressed
            pass

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Quiet)
    srv.daemon_threads = True
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        # ---- the panel still works for the operator ----------------------
        for host in (f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}",
                     "127.0.0.1", "LOCALHOST"):
            st, body = ask(port, "/state.json", host)
            check(f"Host: {host} is served",
                  st == 200 and b"THE-WEAK-MACHINE-AND-THE-HOUR" in body,
                  f"status {st}; the panel refuses the operator, so the fix "
                  f"broke the thing it protects")

        st, body = ask(port, "/", f"127.0.0.1:{port}")
        check("and the dashboard page itself is served",
              st == 200 and b"<" in body, f"status {st}")

        # ---- and nobody else, under any name -----------------------------
        for host in ("attacker.example", "wam-ops.attacker.example",
                     "rebind.test:8080", "169.58.159.165", "example.com:80",
                     "[2001:db8::1]:9787", ""):
            st, body = ask(port, "/state.json", host)
            check(f"Host: {host or '(empty)'} is refused",
                  st == 403 and b"THE-WEAK-MACHINE-AND-THE-HOUR" not in body,
                  f"status {st} -- a page at that name, resolved to 127.0.0.1 "
                  f"by\n        its own DNS, reads this with an ordinary "
                  f"fetch(). The body carried the state: "
                  f"{b'THE-WEAK-MACHINE-AND-THE-HOUR' in body}")

        # HEAD is a separate method on this class, and the base class's own
        # walks the directory.
        st, _ = ask(port, "/ops.py", "attacker.example", method="HEAD")
        check("and a HEAD from elsewhere is refused too", st == 403,
              f"status {st}; SimpleHTTPRequestHandler.do_HEAD answers for "
              f"files whether or not do_GET does")

        # A cross-origin fetch carries Origin even when Host is loopback,
        # which is the case a rebind does not need but a misconfigured proxy
        # produces.
        st, body = ask(port, "/state.json", f"127.0.0.1:{port}",
                       extra="Origin: https://attacker.example\r\n")
        check("and a foreign Origin is refused",
              st == 403 and b"THE-WEAK-MACHINE-AND-THE-HOUR" not in body,
              f"status {st}")

        # ---- and the directory is not the site ---------------------------
        for path in ("/ops.py", "/README.md", "/start.cmd", "/state.json/../ops.py"):
            st, body = ask(port, path, f"127.0.0.1:{port}")
            leaked = b"HOSTS" in body or b"169.58" in body
            check(f"{path} is not served",
                  st == 404 and not leaked,
                  f"status {st}; ops.py carries the HOSTS table with the "
                  f"production\n        servers' addresses, and the same "
                  f"unauthenticated request fetched it. Leaked: {leaked}")
    finally:
        srv.shutdown()
        srv.server_close()

    print()
    if failures:
        print(f"{RED}\033[1m  {len(failures)} failed{OFF}")
        for f in failures:
            print(f"        {f}")
        return 1
    print(f"{GRN}\033[1m  {passes} passed: the loopback bind is not the whole "
          f"guard, and now it is not the only one{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
