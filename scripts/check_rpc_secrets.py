#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 check_rpc_secrets.py -- no secret reaches any command line
===============================================================================

     python3 scripts/check_rpc_secrets.py

 THE NAME IS HISTORIC AND THE QUESTION IS NOT

 This file was called check_rpc_secrets.py because it was written about one
 flag, `-rpcpassword`. The name is kept because five other files cite it by
 name in comments that record who reported what and when, and rewriting those
 would falsify the record. What it asks has changed, and the reason it changed
 is the whole point of the file.

 WHY THIS EXISTS

 /proc/<pid>/cmdline is world-readable on Linux by default. Anything in argv
 is readable by every other account on the machine for as long as the process
 lives, and `ps` is how you read it.

 Two scripts in this repository put the node's RPC password there, and both
 were scripts about a key:

   scripts/import_founder_key.sh   its own header listed three precautions
                                   taken to keep the WIF out of argv, and
                                   then passed the password as an option on
                                   every call it made. Its error path printed
                                   the whole command line, password included,
                                   as a copy-this hint.

   scripts/treasury_spend.py       carried a long note about moving the
                                   private key out of the process list onto
                                   stdin -- two hundred lines below the
                                   function that appended the password to the
                                   same command.

 Reported 13 November 2026. scripts/show_vesting.py had it too, found while
 fixing those.

 Both were written by people who knew the rule. Knowing it is not the same as
 having it checked, which is the only reason this file exists.

 AND THEN IT WAS WIDENED FOUR TIMES, ONCE PER REPORT, AND NEVER ONCE ASKED
 THE GENERAL QUESTION

   2026-11-21   `-rpcpassword "$P"`, the separated spelling, was invisible.
                Found by this project's own pre-release review of v0.1.15,
                not reported from outside -- 0cc916e says of that review
                that none of its ten defects was reported by anyone, and
                this was one of the two in e8b75c6. It is named here with
                the others because the SPELLING belongs in this list; it is
                not a report and no bounty attaches to it. Writing it in a
                list headed "reports" is how it was once read as one.
   2026-11-22   `["-rpcpassword", p]`, the argv-list spelling, was invisible.
                Reported by Warung Bunda Kanse Bunda.
   2026-11-26   `python3 - "$RPC_PASS"`, a secret as a bare positional with
                no flag at all, was invisible. Reported by Radenlingga, who
                read it out of /proc/<pid>/cmdline of a live process.
   2026-11-26   this script's own argv -- a parent that offers --rpcpassword
                as its own option. Reported by mpit.

 Three reports and one review of our own, four patches, each adding one more
 SPELLING of one flag. On 2026-11-27 mpit sent `redis-cli -a "$P"` in
 scripts/sweep_pool_fee.py -- his second round, and the remediation he asked
 for was this file learning the OTHER tools rather than one more spelling --
 and this file passed the tree while it stood, because the string
 "rpcpassword" was not in it.

 Sweeping the class on 2026-11-28 -- every tool this repository invokes that
 takes a secret on its command line, not one flag -- found two more that
 nobody had reported:

   deploy/wam-backup.sh     redis-cli -a "$RP", on every scheduled backup
   bots/setup.sh            curl --user "$RPC_USER:$RPC_PASS", and that one
                            is the node's RPC password, not Redis's

 bots/ was not even in the list of directories this file scanned. A guard
 with a directory list has a second way to miss, and it used both.

 WHAT THIS DOES NOW

 It carries a catalogue of TOOLS AND THE FLAGS THAT TAKE A SECRET -- not a
 catalogue of spellings of one flag -- and it reads every script in the
 repository rather than a list of directories. The flag is only a secret flag
 for the tool it belongs to: `-a` is a password for redis-cli and is `--all`
 for half a dozen other programs, so the tool has to be on the line.

 A value that is a variable, a format slot or a concatenation can hold the
 real secret at run time and is refused. A bare literal in a file that only
 ever starts a throwaway regtest node is a fixture, not a secret.

 WHAT IT DOES NOT DO

 It does not know whether a secret reaches a terminal by some other route: an
 `echo` of an array, a log line, a shell trace. Those are real and this reads
 argv construction only. It is a floor, not a ceiling.

 THE SAFE FORM, PER TOOL

   wam-cli/wamd   pass nothing and let it read <datadir>/.cookie, which the
                  node writes mode 0600 and rewrites on every restart; or
                  -stdinrpcpass, which reads the password as the first line
                  of standard input.
   redis-cli      REDISCLI_AUTH=... in the environment. /proc/<pid>/environ
                  is readable by the process's own user and root, and by
                  nobody else.
   curl / wget    --netrc-file, or -K - and feed `user = a:b` on stdin.
   gpg            --passphrase-file or --passphrase-fd, never --passphrase.
   mysql/psql     a defaults file, or PGPASSWORD in the environment.
   openssl        -pass file:... or -pass fd:..., never -pass pass:...
   ssh            a key, or sshpass -f, never sshpass -p.
===============================================================================
"""

from __future__ import annotations

import pathlib
import re
import sys

import pathlib as _pathlib
import sys as _sys
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent / "lib"))
import quoted  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent

RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

# EVERY SCRIPT, NOT A LIST OF DIRECTORIES.
#
# The list this file used to carry named eleven globs and did not name bots/,
# which is where the node's RPC password was sitting on a curl command line.
# A directory that nobody remembered to add is indistinguishable from a
# directory with nothing wrong in it, and the summary said 186 scripts
# scanned either way.
SUFFIXES = {".sh", ".bash", ".py", ".js", ".mjs", ".cjs", ".yml", ".yaml",
            ".ps1", ".bat", ".service", ".timer"}

# Not ours to fix, or not a command line.
SKIP_DIRS = {".git", "build", "out", "node_modules", "__pycache__", "patches",
             "depends", "venv", ".venv", "dist"}

# A SECRET FLAG BELONGS TO A TOOL.
#
# (name, tool pattern, flag pattern, the safe form)
#
# The flag pattern must not match the safe spelling of itself: --passphrase
# is a secret and --passphrase-file is the fix, so the boundary is explicit.
# wam:quote-begin
CATALOGUE = [
    ("wam-cli / wamd",
     r"wam-cli|wamd|bitcoin-cli|bitcoind",
     r"-{1,2}rpcpassword",
     "let it read the .cookie file, or use -stdinrpcpass"),

    ("redis-cli",
     r"redis-cli",
     r"-a(?![-\w])|--pass(?![-\w])",
     "REDISCLI_AUTH=... in the environment"),

    ("curl / wget",
     r"\bcurl\b|\bwget\b",
     r"-u(?![-\w])|--user(?![-\w])|--password(?![-\w])",
     "--netrc-file, or -K - with the credentials on stdin"),

    ("gpg",
     r"\bgpg\b|\bgpg2\b",
     r"--passphrase(?![-\w])",
     "--passphrase-file or --passphrase-fd"),

    ("mysql / psql",
     r"\bmysql\b|\bmysqladmin\b|\bmysqldump\b|\bpsql\b",
     r"-p(?=[\"'$])|--password(?![-\w])",
     "a defaults file, or PGPASSWORD in the environment"),

    ("openssl",
     r"\bopenssl\b",
     r"-pass(?:in|out)?\s+pass:",
     "-pass file:... or -pass fd:..."),

    ("sshpass",
     r"\bsshpass\b",
     r"-p(?![-\w])",
     "a key, or sshpass -f with the password in a file"),

    # Nobody's tool in particular. A flag spelled this way takes a secret
    # whatever program reads it, and the value test is what keeps it quiet.
    ("any program",
     r".",
     r"--token(?![-\w])|--api-key(?![-\w])|--apikey(?![-\w])"
     r"|--secret(?![-\w])|--auth-token(?![-\w])|--access-key(?![-\w])",
     "read it from the environment or from a file"),
]

# install.sh invoked `python3 - <path> "$RPC_PASS" ...`: an interpreter
# reading its program from stdin, handed a secret as a positional argument.
# No flag, so no catalogue entry could see it. A bare value cannot be
# recognised by its shape, so what is recognised is the VARIABLE: an
# expansion whose name says password or secret, as an argument to a command.
BARE_SECRET_ARG = re.compile(
    r"\b(?:python3?|perl|ruby|bash|sh)\s+-(?:\s|s\b)[^\n|;]*"
    r"\"\$\{?([A-Z_]*(?:PASS|PASSWORD|SECRET|WIF)[A-Z_]*)"
)
# wam:quote-end

# The value sitting after the flag: `=v`, ` v`, or `", v` in an argv list.
# Returns (value, was_it_quoted), because in a Python or JavaScript file an
# UNQUOTED token is the one thing that is certainly not a literal.
def value_after(line: str, end: int):
    rest = line[end:]
    for form, pat in (("eq",     r"\s*=\s*([\"']?)([^\s;|&)\"']+)"),
                      ("list",   r"[\"']?\s*,\s*([\"']?)([^\s\"',\])]+)"),
                      ("space",  r"\s+(?!-)([\"']?)([^\s;|&)\"']+)"),
                      ("joined", r"([\"']?)([^\s;|&)\"']+)")):
        m = re.match(pat, rest)
        if m:
            return m.group(2), bool(m.group(1)), form
    return None, False, None


# A value that is a variable, a format slot, or a concatenation. Anything in
# here can hold the real password at run time; a bare literal cannot.
INTERPOLATED = re.compile(r"[$]|%s|%\(|\{|\}|\+\s*\w|`")

# AN UNQUOTED WORD MEANS OPPOSITE THINGS IN A SHELL AND IN PYTHON.
#
# In a shell, `-rpcpassword=t` is the letter t. In Python,
# `["-rpcpassword", pw]` is a VARIABLE named pw, and it holds whatever the
# operator typed. The old test for "could this be the real password" looked
# for a `$`, which is a shell question asked of every language, so the argv
# list form -- the shape the original treasury_spend.py bug was written in
# -- was read as a harmless literal even after the pattern was widened to
# match it. Found on 2026-11-28 by scripts/test/test_argv_secret_catalogue.py
# on its first run, which is what that file is for.
# AND ONLY IN THE ARGV-LIST POSITION.
#
# A .py file holds both kinds of text. `["-rpcpassword", pw]` is Python, and
# pw is a variable. `'wam-cli -regtest -rpcpassword=t'` is a SHELL command
# inside a Python string, and t is the letter t. The first version of this
# rule read both as Python and refused the second -- a guard that cries on a
# regtest fixture is one that gets switched off within the week.
CODE_SUFFIX = (".py", ".js", ".mjs", ".cjs")
IDENTIFIER = re.compile(r"^[A-Za-z_]\w*$")


def could_be_real(value: str, was_quoted: bool, form: str, rel: str) -> bool:
    if INTERPOLATED.search(value):
        return True
    if (form == "list" and rel.endswith(CODE_SUFFIX)
            and not was_quoted and IDENTIFIER.match(value)):
        return True            # a bare name in an argv list is a variable
    return False

# A FIXTURE IS A PROPERTY OF THE FILE, NOT OF THE LINE.
#
# The first version looked for "regtest" on the same line as the option and
# found it on neither of check_fresh_sync.sh's three calls nor on
# psbt_rehearsal.sh's two -- all five of them throwaway nodes, started a few
# lines above with a mktemp datadir. Seven permanent warnings is how a
# project teaches itself to scroll past warnings, which is the opposite of
# what this is for.
FIXTURE = re.compile(r"-regtest\b|regtest|mktemp|TMPDIR|throwaway", re.I)

# A COMMAND THAT HIDES BEHIND A BACKSLASH IS STILL ONE COMMAND.
#
# `curl -sS -m 15 --user "$U:$P" \` wraps onto the next line in bots/setup.sh.
# A scanner that reads physical lines sees a tool with no flag and a flag with
# no tool, and reports neither.
CONTINUED = re.compile(r"\\\s*$")


def logical_lines(text: str):
    """[(first physical line number, joined text)] with \\-continuations joined."""
    out, buf, start = [], "", 0
    for n, line in enumerate(text.splitlines(), 1):
        if not buf:
            start = n
        if CONTINUED.search(line):
            buf += CONTINUED.sub(" ", line)
            continue
        out.append((start, buf + line))
        buf = ""
    if buf:
        out.append((start, buf))
    return out


def files():
    # PRUNE ON THE WAY DOWN, NOT ON THE WAY OUT.
    #
    # rglob("*") walks into build/ before anything can skip it, and the
    # patched Core tree carries libtool archives that Windows refuses to
    # stat -- WinError 1920 on a .la file, and the guard dies rather than
    # reporting. A guard that crashes is a guard that gets commented out.
    import os
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            p = pathlib.Path(dirpath) / fn
            if p.suffix not in SUFFIXES:
                continue
            out.append(p.relative_to(ROOT).as_posix())
    return sorted(set(out))


# A DOCSTRING IS A COMMENT THAT DOES NOT START WITH A HASH.
#
# Every documentary header in this repository is a triple-quoted string, and
# the good ones quote the exact bad command line they exist to prevent. The
# line-level comment skip above sees `#` and `//` and nothing else, so a
# header that says `redis-cli -a "$P"  -- a different tool entirely` was read
# as a command and refused. The guard excluded ITSELF from the scan, so its
# own header never showed this, and the first file to prove it was the test
# written to prove the guard could fail.
#
# ast is exact: every bare string statement is a docstring or a block
# comment, and nothing else in a Python file is. A file that does not parse
# keeps all its lines, because an unparseable file is one this cannot reason
# about at all.
def strip_docstrings(raw: str, rel: str) -> str:
    if not rel.endswith(".py"):
        return raw
    import ast
    try:
        tree = ast.parse(raw)
    except SyntaxError:
        return raw
    lines = raw.splitlines()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            for n in range(node.lineno - 1, (node.end_lineno or node.lineno)):
                if 0 <= n < len(lines):
                    lines[n] = ""
    return "\n".join(lines)


def findings_in(raw: str, rel: str = "<text>"):
    """(fails, fixtures) for one file's text.

    Separated from main() so that scripts/test/test_argv_secret_catalogue.py
    can plant one command line per catalogue entry and prove this refuses it.
    A guard nobody has watched fail is a guard nobody knows the shape of:
    four of this file's five widenings were made after a reporter proved it
    silent on a spelling its own header claimed it covered.
    """
    fails, fixtures = [], []
    is_fixture_file = bool(FIXTURE.search(raw))
    text = strip_docstrings(raw, rel)
    text = quoted.strip_quoted(text)
    for i, line in logical_lines(text):
        # A COMMENT DESCRIBING THE FLAG IS NOT A COMMAND LINE.
        if line.lstrip().startswith(("#", "//", "*")):
            continue
        # An argparse DECLARATION names an option so a caller can pass
        # one; the value beside it is argparse's own keyword.
        if "add_argument" in line:
            continue

        bare = BARE_SECRET_ARG.search(line)
        if bare:
            fails.append((rel, i, bare.group(1), line.strip()[:110],
                          "a secret as a bare positional argument",
                          "read it from the environment or from stdin"))
            continue

        for name, tool, flag, safe in CATALOGUE:
            if not re.search(tool, line):
                continue
            for m in re.finditer(flag, line):
                value, was_quoted, form = value_after(line, m.end())
                if value is None:
                    continue
                if could_be_real(value, was_quoted, form, rel):
                    fails.append((rel, i, value, line.strip()[:110],
                                  name, safe))
                else:
                    fixtures.append((rel, i, value, is_fixture_file))
    return fails, fixtures


def main() -> int:
    scanned = files()
    if not scanned:
        print(f"\n  {RED}FAIL{OFF}  no script was found -- this proves nothing\n")
        return 2

    fails, fixtures = [], []
    for rel in scanned:
        if rel == "scripts/check_rpc_secrets.py":
            continue                       # its own catalogue is not a command
        raw = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        f, x = findings_in(raw, rel)
        fails += f
        fixtures += x

    print()
    print(f"{BLD}no secret reaches any command line{OFF}")
    print(f"  scanned   : {len(scanned)} script(s), every directory")
    print(f"  catalogue : {len(CATALOGUE)} tool(s) that take a secret in argv")
    print(f"  fixtures  : {len(fixtures)} literal value(s) on throwaway nodes")
    print()

    for rel, i, value, line, name, safe in fails:
        print(f"  {RED}FAIL{OFF}  {rel}:{i} gives {name} a secret in argv as "
              f"[{value}], and that value comes from a variable")
        print(f"          {line}")
        print(f"          Any other account on the machine can read it from "
              f"/proc/<pid>/cmdline while this runs.")
        print(f"          Instead: {safe}.")

    loose = [(r, i, v) for r, i, v, is_fixture in fixtures if not is_fixture]
    for rel, i, value in loose:
        print(f"  {YEL}!!{OFF}    {rel}:{i} passes a literal [{value}] in a "
              f"file that never starts a throwaway node. Harmless if that "
              f"node is one, worth a look if not.")

    # ---- AND THE OTHER DIRECTION: THIS SCRIPT'S OWN COMMAND LINE ----------
    #
    # Everything above is about what we pass to a CHILD. The 13 November 2026
    # fix moved the password out of wam-cli's argv and onto its stdin.
    #
    # It said nothing about the parent. scripts/import_founder_key.sh and
    # scripts/treasury_spend.py both accept --rpcpassword as their own
    # option, so whatever the operator types sits in THIS process's
    # /proc/<pid>/cmdline -- world-readable -- for as long as a founder-key
    # import or a treasury spend runs. Reported by mpit, 26 November 2026.
    #
    # The flag is not taken away, because a written-down command has to keep
    # working. What is required is an alternative that does not need the
    # command line.
    parent_opt = []
    for path in sorted(ROOT.glob("scripts/*.sh")) + sorted(ROOT.glob("scripts/*.py")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel == "scripts/check_rpc_secrets.py":
            continue
        declares = ('--rpcpassword)' in text
                    or 'add_argument("--rpcpassword"' in text
                    or "add_argument('--rpcpassword'" in text)
        if declares and "WAM_RPCPASSWORD" not in text:
            parent_opt.append(rel)

    for rel in parent_opt:
        print(f"  {RED}FAIL{OFF}  {rel} takes the RPC password as its own "
              f"command-line option and offers no WAM_RPCPASSWORD")
        print(f"          so the only way to give it one is the way that "
              f"puts it in /proc/<pid>/cmdline, where every account on the "
              f"machine can read it.")
        fails.append((rel, 0, "parent argv", "", "this script", "the environment"))

    print()
    if fails:
        print(f"  {RED}{len(fails)} command line(s) carry a secret that could "
              f"be the real one{OFF}\n")
        return 1
    if loose:
        print(f"  {YEL}nothing interpolated; {len(loose)} literal(s) worth a "
              f"human reading{OFF}\n")
        return 0
    print(f"  {GRN}{BLD}no secret is built into any command line{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
