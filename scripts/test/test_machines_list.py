#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_machines_list.py -- the one list of our machines is read, and guarded
===============================================================================

     python3 scripts/test/test_machines_list.py

 deploy/machines.txt has two readers, scripts/lib/machines.py and machines.sh,
 and they have to give the same answer about every list, a broken one too. The
 guard, scripts/check_seed_lists.py, is run here over a small tree of its own,
 whole first and then with one fault at a time.

 Addresses here are from the ranges that exist to be written down (RFC 5737).
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import machines  # noqa: E402

GRN, RED, OFF = "\033[32m", "\033[31m", "\033[0m"
passes, failures = 0, []


def check(name, good, detail=""):
    global passes
    if good:
        passes += 1
        print(f"  {GRN}ok{OFF}    {name}")
    else:
        failures.append(name)
        print(f"  {RED}FAIL{OFF}  {name}")
        for line in str(detail).splitlines()[-6:]:
            print(f"        {line}")


def bash():
    """The bash of the person at the keyboard; on Windows never the WSL one."""
    for p in (r"C:\Program Files\Git\bin\bash.exe",
              r"C:\Program Files (x86)\Git\bin\bash.exe"):
        if os.name == "nt" and os.path.isfile(p):
            return p
    return shutil.which("bash") or "bash"


def in_shell(path):
    """What machines.sh says about a list: its addresses, or None if it refuses."""
    r = subprocess.run(
        [bash(), "-c", '. "$1"; wam_machines', "_",
         (ROOT / "scripts/lib/machines.sh").as_posix()],
        env={**os.environ, "WAM_MACHINES_FILE": pathlib.Path(path).as_posix()},
        capture_output=True, text=True, timeout=60)
    return r.stdout.split() if r.returncode == 0 else None


def in_python(path):
    try:
        return machines.addresses(path)
    except (ValueError, OSError):
        return None


WHOLE = """\
# a comment
203.0.113.11     Here       runs      # and one after the line
198.51.100.7     There      gone

203.0.113.12     Elsewhere  runs
"""
LISTS = [
    ("a list with a machine that is gone", WHOLE, ["203.0.113.11", "203.0.113.12"]),
    ("the same, saved on Windows", WHOLE.replace("\n", "\r\n"),
     ["203.0.113.11", "203.0.113.12"]),
    ("no newline at the end", "203.0.113.11 Here runs", ["203.0.113.11"]),
    ("a word that is neither runs nor gone", "203.0.113.11 Here run\n", None),
    ("a line with a word missing", "203.0.113.11 runs\n", None),
    ("a name where an address belongs", "pool.example Here runs\n", None),
    ("one address twice", "203.0.113.11 Here runs\n203.0.113.11 There gone\n", None),
    ("nobody runs", "203.0.113.11 Here gone\n", None),
    ("an empty list", "# nothing\n", None),
]

SEEDS_JS = "const PLACES = {\n    '203.0.113.11': 'Here',\n    '203.0.113.12': 'Elsewhere'\n};\n"
TOOL = "#!/bin/bash\n. scripts/lib/machines.sh\nssh -o StrictHostKeyChecking=accept-new root@$(wam_machines)\n"


def tree(where, **changed):
    """A repository just big enough for the guard, with `changed` on top."""
    files = {
        "deploy/machines.txt": WHOLE,
        "explorer/lib/seeds.js": SEEDS_JS,
        "tools/tool.sh": TOOL,
        "notes/HISTORY.md": "On that day 203.0.113.11 answered.\n",
        **changed,
    }
    for rel in ("scripts/check_seed_lists.py", "scripts/lib/machines.py",
                "scripts/lib/quoted.py"):
        files.setdefault(rel, (ROOT / rel).read_text(encoding="utf-8"))
    for rel, text in files.items():
        p = where / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
    subprocess.run(["git", "init", "-q", "."], cwd=where, check=True)
    subprocess.run(["git", "-c", "core.safecrlf=false", "add", "-A"], cwd=where,
                   check=True, capture_output=True)


def guard(**changed):
    d = pathlib.Path(tempfile.mkdtemp(prefix="wam-machines-"))
    try:
        tree(d, **changed)
        r = subprocess.run([sys.executable, "-X", "utf8", "-B",
                            "scripts/check_seed_lists.py"], cwd=d,
                           capture_output=True, text=True, encoding="utf-8",
                           timeout=60)
        return r.returncode, r.stdout + r.stderr
    finally:
        shutil.rmtree(d, ignore_errors=True)


FAULTS = [
    ("a tool that keeps a list of its own",
     {"tools/other.py": "HOSTS = ['203.0.113.12']\n"}, "tools/other.py:1"),
    ("a tool without a suffix does",
     {"deploy/send": "#!/bin/bash\nPEERS=203.0.113.11\n"}, "deploy/send:2"),
    ("a tool still goes to a machine that is gone",
     {"tools/other.sh": "ssh root@198.51.100.7 true\n"}, "tools/other.sh:1"),
    ("a page still sends people there",
     {"site/index.html": "<p>addnode=198.51.100.7</p>\n"}, "site/index.html:1"),
    ("the explorer lacks a machine",
     {"explorer/lib/seeds.js": "const PLACES = {\n    '203.0.113.11': 'Here'\n};\n"},
     "seeds.js names other machines"),
    ("the explorer still names one that is gone",
     {"explorer/lib/seeds.js": SEEDS_JS.replace("};", "    ,'198.51.100.7': 'There'\n};")},
     "seeds.js names other machines"),
    ("ssh is told not to look who answered",
     {"tools/other.sh": "ssh -o StrictHostKeyChecking=no root@host\n"},  # wam:quote-line
     "tools/other.sh:1"),
    ("the same, spelled as a list of arguments",
     {"tools/other.py": 'A = ["-o", "UserKnownHostsFile=/dev/null"]\n'},  # wam:quote-line
     "tools/other.py:1"),
    ("the list itself is broken",
     {"deploy/machines.txt": "203.0.113.11 Here\n"}, "cannot be read"),
]


def main():
    print("\n=== the two readers say the same ===\n")
    with tempfile.TemporaryDirectory(prefix="wam-machines-") as d:
        path = pathlib.Path(d) / "machines.txt"
        for name, text, want in LISTS:
            path.write_bytes(text.encode())
            py, sh = in_python(path), in_shell(path)
            check(f"{name}: {'refused' if want is None else 'read'}",
                  py == want and sh == want, f"Python {py}, shell {sh}, wanted {want}")
        missing = path.with_name("not-there.txt")
        check("a list that is not there: refused",
              in_python(missing) is None and in_shell(missing) is None)
    check("and they agree about our own list",
          in_shell(machines.FILE) == machines.addresses())

    print("\n=== the guard ===\n")
    rc, out = guard()
    check("a tree with one list passes", rc == 0, out)
    rc, out = guard(**{"notes/HISTORY.md": "198.51.100.7 was ours.  <!-- wam:quote-line -->\n"})
    check("a quoted record of the past passes", rc == 0, out)
    for name, change, says in FAULTS:
        rc, out = guard(**change)
        check(f"refused: {name}", rc == 1 and says in out, f"exit {rc}\n{out}")

    print()
    if failures:
        print(f"{RED}  {len(failures)} failed{OFF}, {passes} passed\n")
        return 1
    print(f"{GRN}  {passes} passed: one list, read the same by all, and guarded{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
