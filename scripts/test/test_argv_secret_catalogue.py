#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_argv_secret_catalogue.py -- the secret guard can fail, on every tool
===============================================================================

     python3 scripts/test/test_argv_secret_catalogue.py

 WHY THIS EXISTS

 scripts/check_rpc_secrets.py was widened five times, each time after
 somebody outside this project proved it silent on a spelling its own header
 said it covered:

   2026-11-21  -rpcpassword "$P"          the separated spelling
   2026-11-22  ["-rpcpassword", p]        the argv-list spelling
   2026-11-26  python3 - "$RPC_PASS"      no flag at all
   2026-11-26  its own --rpcpassword      the parent's command line
   2026-11-27  redis-cli -a "$P"          a different tool entirely

 Every one of those was found by running the guard against a line it had
 never been run against. Nobody here had ever watched it fail. A guard that
 has only ever been seen passing is a guard whose shape nobody knows.

 So this plants one command line per catalogue entry, in both the joined and
 the separated spelling, and in a line continued with a backslash, and
 requires a refusal for each. It also plants the shapes that must NOT be
 refused, because a guard that cries on `ls -a` is a guard that gets
 switched off.

 Add a tool to the catalogue and this fails until it is listed here with a
 line that proves the new entry bites.
===============================================================================
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import importlib.util

spec = importlib.util.spec_from_file_location(
    "guard", pathlib.Path(__file__).resolve().parent.parent / "check_rpc_secrets.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

RED = "\033[31m"; GRN = "\033[32m"; BLD = "\033[1m"; OFF = "\033[0m"

# One live command line per catalogue entry. If the catalogue grows and this
# does not, the count check at the bottom fails.
#
# These are quotations, not commands: a file whose job is to carry twenty
# bad command lines is read by the guard as twenty bad command lines. That
# is this repository's own mention-is-not-use rule, and scripts/lib/quoted.py
# is how a writer says so.
# wam:quote-begin
MUST_REFUSE = [
    ("wam-cli / wamd",  'wam-cli -rpcpassword=$PASS getblockcount'),
    ("wam-cli / wamd",  'wam-cli -rpcpassword "$PASS" getblockcount'),
    ("wam-cli / wamd",  'subprocess.run(["wam-cli", "-rpcpassword", pw, "x"])'),
    ("redis-cli",       'redis-cli -a "$RP" --raw dbsize'),
    ("redis-cli",       'redis-cli --pass "$RP" ping'),
    ("curl / wget",     'curl -sS --user "$U:$P" http://127.0.0.1:9554/'),
    ("curl / wget",     'curl -u "$U:$P" http://127.0.0.1:9554/'),
    ("curl / wget",     'wget --password="$P" https://example.invalid/x'),
    ("gpg",             'gpg --passphrase "$PP" --decrypt secrets.gpg'),
    ("mysql / psql",    'mysql -p"$DBPASS" -e "select 1"'),
    ("mysql / psql",    'psql --password "$DBPASS" -c "select 1"'),
    ("openssl",         'openssl enc -d -aes-256-cbc -pass pass:"$KEYPASS" -in x'),
    ("sshpass",         'sshpass -p "$SSHPASS" ssh root@host true'),
    ("any program",     'some-tool --token "$API_TOKEN" push'),
    ("any program",     'some-tool --api-key="$KEY" push'),
    # The bare positional, which has no flag to find.
    ("bare positional", 'python3 - "$RPC_PASS" </opt/x.py'),
    # The backslash continuation: the tool on one physical line, the flag on
    # the next. bots/setup.sh was written exactly this way.
    ("continued line",  'curl -sS -m 15 \\\n        --user "$RPC_USER:$RPC_PASS" \\\n        http://127.0.0.1:9554/'),
]

# A guard that fires on these is a guard that gets commented out.
MUST_ALLOW = [
    ("ls -a is not a password",        'ls -a /opt/wam'),
    ("grep -a is not a password",      'grep -a needle "$FILE"'),
    ("a miner address is not a pass",  'wam-miner --solo -u "$ADDR" --rpc 127.0.0.1:9554'),
    ("an argparse declaration",        'p.add_argument("--rpcpassword", default="")'),
    ("a comment about the flag",       '# never pass -rpcpassword "$P" on a command line'),
    ("the safe redis form",            'REDISCLI_AUTH="$RP" redis-cli --no-auth-warning dbsize'),
    ("the safe gpg form",              'gpg --passphrase-file "$PASSFILE" --decrypt x.gpg'),
    ("the safe curl form",             'printf "user = %s\\n" "$C" | curl -K - http://x/'),
    ("the safe openssl form",          'openssl enc -d -pass file:"$PASSFILE" -in x'),
    ("a literal on a regtest node",    'wam-cli -regtest -rpcpassword=t getblockcount'),
    ("a quoted literal in code",       'cmd = ["wam-cli", "-regtest", "-rpcpassword", "t"]'),
]
# wam:quote-end


def main() -> int:
    bad = 0

    print()
    print(f"{BLD}the secret guard refuses every tool in its catalogue{OFF}")
    print()
    for label, line in MUST_REFUSE:
        # The planted line is named .py when it is Python, because an
        # unquoted word is a variable there and a literal in a shell.
        rel = "<planted>.py" if "subprocess" in line or "python3 -" in line \
              else "<planted>.sh"
        fails, _ = guard.findings_in(line, rel)
        if fails:
            print(f"  {GRN}refused{OFF}  {label:22s} {line.splitlines()[0][:66]}")
        else:
            print(f"  {RED}SILENT {OFF}  {label:22s} {line.splitlines()[0][:66]}")
            print(f"           this command line puts a secret in "
                  f"/proc/<pid>/cmdline and the guard passed it")
            bad += 1

    print()
    print(f"{BLD}and stays quiet on what is not a secret{OFF}")
    print()
    for label, line in MUST_ALLOW:
        fails, _ = guard.findings_in(line, "<planted>")
        if not fails:
            print(f"  {GRN}quiet  {OFF}  {label:30s}")
        else:
            print(f"  {RED}CRIED  {OFF}  {label:30s} {line[:60]}")
            print(f"           a guard that cries this often gets switched off")
            bad += 1

    # EVERY CATALOGUE ENTRY IS PROVEN, OR THIS IS NOT A PROOF.
    covered = {label for label, _ in MUST_REFUSE}
    missing = [name for name, _, _, _ in guard.CATALOGUE if name not in covered]
    print()
    if missing:
        for name in missing:
            print(f"  {RED}UNPROVEN{OFF}  catalogue entry [{name}] has no "
                  f"planted line here, so nobody has seen it bite")
        bad += len(missing)

    if bad:
        print(f"\n  {RED}{bad} case(s) wrong{OFF}\n")
        return 1
    print(f"  {GRN}{BLD}{len(MUST_REFUSE)} refused, {len(MUST_ALLOW)} quiet, "
          f"{len(guard.CATALOGUE)} catalogue entries all proven{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
