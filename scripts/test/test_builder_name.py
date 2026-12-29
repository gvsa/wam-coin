#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""test_builder_name.py -- a release that names somebody is refused

    python scripts/test/test_builder_name.py

Hands check_builder_name.py small archives with one name planted in each, in
every place a build leaves one, and one that holds none.
"""

import io
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import quoted  # noqa: E402

CLEAN = b"\x7fELF /opt/wam-release/v9.9.9/build/x.cpp\0"


def tar(path, body, owner=""):
    with tarfile.open(path, "w:gz") as t:
        m = tarfile.TarInfo("wam/bin/wamd")
        m.size, m.uname, m.gname = len(body), owner, owner
        t.addfile(m, io.BytesIO(body))


def zip_(path, body):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("wam/wam-miner.exe", body)


def main():
    failed = 0
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        tar(d / "clean.tar.gz", CLEAN, "root")
        zip_(d / "clean.zip", CLEAN)
        tar(d / "hosted.tar.gz", b"/home/runner/work/x.cpp\0", "runner")
        zip_(d / "help.zip", b"e.g. /Users/you/Downloads/hwi.py\0")
        tar(d / "linux.tar.gz", CLEAN + b"/home/alice/build/x.cpp\0")
        tar(d / "mac.tar.gz", CLEAN + b"/Users/alice/build/x.cpp\0")
        tar(d / "owner.tar.gz", CLEAN, "alice")
        zip_(d / "windows.zip", CLEAN + b"C:\\Users\\alice\\build\\x.cpp\0")
        zip_(d / "wide.zip", CLEAN + "C:\\Users\\alice\\x".encode("utf-16-le"))
        zip_(d / "mounted.zip", CLEAN + b"/mnt/c/Users/alice/x.cpp\0")
        (d / "cut.tar.gz").write_bytes(b"\x1f\x8b\x08\x00 not an archive")
        (d / "empty").mkdir()
        (d / "program").write_bytes(CLEAN + b"/home/alice/x\0")
        cases = [
            ("a clean archive", "clean.tar.gz", 0, "nobody is named"),
            ("a clean .zip", "clean.zip", 0, "nobody is named"),
            ("a hosted machine is nobody", "hosted.tar.gz", 0, "nobody is named"),
            ("Core's own help text is nobody", "help.zip", 0, "nobody is named"),
            ("a home on Linux", "linux.tar.gz", 1, "the home of alice"),
            ("a home on a Mac", "mac.tar.gz", 1, "the home of alice"),
            ("a home on Windows", "windows.zip", 1, "the home of alice"),
            ("the same in wide letters", "wide.zip", 1, "the home of alice"),
            ("a Windows home seen from Linux", "mounted.zip", 1, "the home of alice"),
            ("the owner tar wrote down", "owner.tar.gz", 1, "owned by alice"),
            ("a program by itself", "program", 1, "the home of alice"),
            ("an archive that does not open", "cut.tar.gz", 2, "??"),
            ("an empty folder", "empty", 2, "no file in it"),
            ("a file that is not there", "absent.zip", 2, "??"),
        ]
        for what, name, want, words in cases:
            r = subprocess.run([sys.executable, str(ROOT / "scripts/check_builder_name.py"),
                                str(d / name)], capture_output=True, text=True)
            ok = r.returncode == want and words in r.stdout
            failed += not ok
            print(f"  {'ok  ' if ok else 'FAIL'}  {what}"
                  + ("" if ok else f"\n        exit {r.returncode}: {r.stdout}{r.stderr}"))

    # And it is asked before anything is signed.
    for script in ("package_release.sh", "package_platform.sh", "sign_release.sh"):
        text = quoted.strip_quoted((ROOT / "scripts" / script).read_text(encoding="utf-8"))
        ok = any("check_builder_name.py" in line.split("#")[0] for line in text.splitlines())
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {script} asks it")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
