#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""A backup on the server it protects is not a second copy, and we say so.

Two things are held here.

pull_backups.sh brings the newest archives of EVERY network a server backs up.
Until v0.1.18 it brought one archive and stopped: ssh inside the loop read the
rest of the list from the loop's own standard input. On a server that backs up
two networks, the one it brought could be the one without the coins, and it
ended with "1 new archive(s)" and exit 0.

check_backups.py goes red when the newest copy on this machine is old or
missing, for each network by itself, and also when the server does not answer:
that is the day the question matters.
"""
import datetime
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_backups as cb  # noqa: E402

bad, seen = [], 0


def want(what, good, more=""):
    global seen
    seen += 1
    if not good:
        bad.append(f"{what}{': ' + more.strip()[-400:] if more else ''}")


def stamp(hours_ago):
    t = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours_ago)
    return t.strftime("%Y%m%d-%H%M%S")


# --- 1. the pull, against a server that is a folder ------------------------
SSH = r"""#!/bin/bash
# Reads its standard input as the real one does, unless it is told not to.
n=0; args=()
while [ $# -gt 0 ]; do case "$1" in -n) n=1; shift ;; -o) shift 2 ;; root@*) shift; args=("$@"); break ;; *) shift ;; esac; done
[ "$n" = 1 ] || cat >/dev/null
case "${args[*]}" in *--verify*) echo "ok    opens"; exit "${FAKE_VERIFY:-0}" ;; esac
[ "${args[*]}" = true ] && exit 0
exec bash -c "${args[*]}" </dev/null
"""
SCP = r"""#!/bin/bash
while [ $# -gt 2 ]; do case "$1" in -o) shift 2 ;; *) shift ;; esac; done
cp "${1#*:}" "$2"
"""


def pull(tree, archives, **env):
    """Run the real script against archives {name: hours ago}. Returns (exit code, text, names brought)."""
    far, here, tools = tree / "far", tree / "here", tree / "bin"
    for d in (far, here, tools):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    for name, text in (("ssh", SSH), ("scp", SCP)):
        (tools / name).write_bytes(text.encode())
        (tools / name).chmod(0o755)
    now = datetime.datetime.now().timestamp()
    for name, ago in archives.items():
        (far / name).write_bytes(name.encode())
        os.utime(far / name, (now - ago * 3600,) * 2)
    script = (f'export PATH="$PWD/bin:$PATH" WAM_BACKUP_DIR="$PWD/far" WAM_BACKUP_LOCAL="$PWD/here"; '
              f'bash "{(ROOT / "scripts/pull_backups.sh").as_posix()}" 192.0.2.1')
    p = subprocess.run([BASH, "-c", script], cwd=tree, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                       env=dict(os.environ, **env))
    got = here / "192.0.2.1"
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace"), sorted(os.listdir(got)) if got.is_dir() else []


def find_bash():
    """Git's own bash on Windows, where the first `bash` found is the one of WSL and cannot read C:/ paths."""
    if os.name != "nt":
        return "bash"
    git = shutil.which("git")
    for up in pathlib.Path(git).resolve().parents if git else ():
        if (up / "bin/bash.exe").is_file():
            return str(up / "bin/bash.exe")
    return "bash"


BASH = find_bash()
tree = pathlib.Path(tempfile.mkdtemp(prefix="wam-copies-"))
try:
    main_ = [f"wam-backup-mainnet-{stamp(24 * d + 5)}.tar.gz.gpg" for d in range(4)]
    test_ = [f"wam-backup-testnet-{stamp(24 * d + 4)}.tar.gz.gpg" for d in range(4)]
    both = {n: 24 * d + 5 for d, n in enumerate(main_)}
    both.update({n: 24 * d + 4 for d, n in enumerate(test_)})

    rc, out, got = pull(tree, both)
    want("the three newest of both networks are brought", rc == 0 and got == sorted(main_[:3] + test_[:3]), f"{rc} {got} {out}")

    # Mainnet's backup stopped a month ago and testnet's did not: the newest
    # files are all testnet's, and mainnet's last one is still brought.
    stopped = dict(both)
    for n in main_:
        del stopped[n]
    old = f"wam-backup-mainnet-{stamp(24 * 30)}.tar.gz.gpg"
    stopped[old] = 24 * 30
    rc, out, got = pull(tree, stopped)
    want("a network whose backup stopped is brought all the same", old in got, f"{rc} {got} {out}")

    before = "wam-backup-20260905-213545.tar.gz.gpg"
    rc, out, got = pull(tree, {before: 9})
    want("an archive from before the network was in the name is brought", got == [before] and rc == 0, f"{rc} {got} {out}")

    rc, out, got = pull(tree, {})
    want("a server with no archive is a failure", rc != 0 and not got, out)
    rc, out, got = pull(tree, both, FAKE_VERIFY="1")
    want("archives that do not open are not brought", rc != 0 and not got, out)

    # --- 2. the check, with a server that answers and one that does not ----
    HOST = "192.0.2.1"
    shelf = tree / "shelf"
    os.environ["WAM_BACKUP_LOCAL"] = str(shelf)

    def server(networks, alive=True):
        def answer(host, cmd, timeout=45):
            if not alive:
                return cb.UNREACHABLE, "connection timed out"
            if "list-units" in cmd:
                return 0, "\n".join(f"wam-backup@{n}.timer active" for n in networks)
            if "-p Result" in cmd:
                return 0, "success"
            net = next(n for n in networks if f"wam-backup-{n}-" in cmd)
            return 0, f"9 wam-backup-{net}-{stamp(9)}.tar.gz.gpg"
        return answer

    def check(networks, here, alive=True, empty=False):
        """Exit code of the check when this machine holds `here`: {network: hours ago}."""
        shutil.rmtree(shelf, ignore_errors=True)
        (shelf / HOST).mkdir(parents=True)
        for net, ago in here.items():
            (shelf / HOST / f"wam-backup-{net}-{stamp(ago)}.tar.gz.gpg").write_bytes(b"" if empty else b"x")
        cb._run = server(networks, alive)
        cb._fails.clear(); cb._warns.clear()
        sys.argv = ["check_backups.py", HOST]
        keep, sys.stdout = sys.stdout, open(os.devnull, "w", encoding="utf-8")
        try:
            code = cb.main()
        finally:
            sys.stdout.close(); sys.stdout = keep
        return code, " / ".join(cb._fails + cb._warns)

    two = ("mainnet", "testnet")
    for what, code, args in (
        ("both networks copied here last night", 0, (two, {"mainnet": 10, "testnet": 10})),
        ("nothing was ever copied here", 1, (two, {})),
        ("only the network without the coins is here", 1, (two, {"testnet": 10})),
        ("the copy here is 112 days old", 1, (two, {"mainnet": 24 * 112, "testnet": 10})),
        ("a server that backs up one network", 0, (("testnet",), {"testnet": 10})),
        ("the server is down and its copy here is fresh", 2, (two, {"mainnet": 10, "testnet": 10}, False)),
        ("the server is down and its copy here is old", 1, (two, {"testnet": 24 * 112}, False)),
        ("the server is down and nothing of it is here", 1, (two, {}, False)),
        ("the file here is empty", 1, (two, {"mainnet": 10, "testnet": 10}, True, True)),
    ):
        got, text = check(*args)
        want(f"{what} (wanted {code}, got {got})", got == code, text)
    _, text = check(two, {"testnet": 10}, False)
    want("a server that is down, with no mainnet copy here, is said by name", "mainnet" in text, text)
finally:
    shutil.rmtree(tree, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))

for b in bad:
    print(f"  FAIL  {b}")
if bad:
    sys.exit(1)
print(f"  ok    {seen} cases: every network is brought, and a missing or old copy here is red")
