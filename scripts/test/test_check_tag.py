#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""check_tag.py, asked about tags in a repository made here."""
import pathlib
import shutil
import subprocess
import sys
import tempfile

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent
ROOT = SCRIPTS.parent
NOTE = "WAM Coin v0.1.18\n\nWhat is new, in one paragraph.\n\n\n    # a line of code\n# not kept by git\nThe end.  \n"
failed = []


def git(d, *args, text=None):
    return subprocess.run(
        ["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", "-c", "core.autocrlf=false", *args],
        check=True, capture_output=True, input=text).stdout.decode().strip()


def commit(d, files):
    for name, body in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body.encode())
    git(d, "add", "-A")
    git(d, "commit", "-q", "--allow-empty", "-m", "a commit")


def case(name, want, says=None, note=NOTE, message=None, version="0.1.18", params=None,
         tag="v0.1.18", light=False, file=True):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        d = pathlib.Path(tmp)
        git(d, "init", "-q")
        (d / "scripts" / "lib").mkdir(parents=True)
        for f in ("check_tag.py", "consensus_floor.py", "lib/releases.py", "lib/cpp_text.py"):
            shutil.copy(SCRIPTS / f, d / "scripts" / f)
        chain = {f: (ROOT / f).read_text(encoding="utf-8")
                 for f in ("src/wam/chainparams.cpp", "src/wam/wam-params.h")}
        commit(d, {**chain, "scripts/patch_upstream.py": 'WAM_CLIENT_VERSION = "0.1.17"\n'})
        git(d, "tag", "-a", "v0.1.17", "-m", "before")
        files = {"scripts/patch_upstream.py": f'WAM_CLIENT_VERSION = "{version}"\n'}
        if file:
            files["posts/v0.1.18/TAG_MESSAGE.txt"] = note
        if params:
            old, new = params
            assert old in chain["src/wam/wam-params.h"], old
            files["src/wam/wam-params.h"] = chain["src/wam/wam-params.h"].replace(old, new, 1)
        commit(d, files)
        if tag and light:
            git(d, "tag", tag)
        elif tag:
            git(d, "tag", "-a", tag, "-F", "-", text=(message or note).encode())
        r = subprocess.run([sys.executable, str(d / "scripts" / "check_tag.py"), "v0.1.18"],
                           capture_output=True)
        out = (r.stdout + r.stderr).decode("utf-8", "replace")
        good = r.returncode == want and (says is None or says in out)
        print(f"  {'ok' if good else 'FAIL'}    {name}")
        if not good:
            failed.append(name)
            print(f"        exit {r.returncode}, wanted {want}\n        " + out.strip().replace("\n", "\n        "))


# A number every node enforces, and a comment beside it.
RULE = next(l for l in (ROOT / "src/wam/wam-params.h").read_text(encoding="utf-8").split("\n")
            if l.startswith("static constexpr") and "=" in l and l.rstrip().endswith(";"))
CHANGED = RULE[:RULE.index("=")] + "= 7;"
MUST = NOTE.replace("\n\nWhat", "\n\nMANDATORY: a rule moved\n\nWhat", 1)

print("\na tag is read before it leaves\n")
case("the message that was read, on the commit that builds it", 0)
case("a light tag", 1, "not an annotated tag", light=True)
case("a commit that builds another version", 1, "its commit builds v0.1.17", version="0.1.17")
case("a message nobody read", 1, "not the one in posts/", message=NOTE + "And more.\n")
case("no message in the commit", 1, "nobody read the message", file=False)
case("a rule moved and nothing says so", 1, "no line says MANDATORY", params=(RULE, CHANGED))
case("a rule moved and the first line says so", 0, note=MUST, params=(RULE, CHANGED))
case("MANDATORY and nothing moved", 1, "no consensus value changed", note=MUST)
case("a wrapped sentence that begins a line with it", 1, "no consensus value changed",
     note=NOTE + "\nThere is no line that reads\nMANDATORY: in this one.\n")
case("no tag at all", 2, "there is no tag", tag=None)

if failed:
    print(f"\n  {len(failed)} failed")
    sys.exit(1)
print("\n  all passed")
