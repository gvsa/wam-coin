#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_seed_lists.py -- our machines are one list, and every tool reads it
# ===========================================================================
#
#      python3 scripts/check_seed_lists.py
#
#  WHY THIS EXISTS
#
#  On 22 November 2026 the explorer said "1 of them a WAM seed" while its own
#  node was connected to two of ours: explorer/lib/network.js kept a copy of
#  the list, and nobody had added the third machine to it. That copy went, and
#  thirteen tools went on keeping theirs.
#
#  A copy is wrong twice. It is short on the day a machine joins. And on the
#  day a machine leaves it goes on knocking at an address that belongs to
#  somebody else by then.
#
#  WHAT IT CHECKS
#
#    deploy/machines.txt can be read             there is a list
#    the explorer names those machines exactly   it runs without this tree, so
#                                                it keeps a copy, compared here
#    no other code writes one of the addresses   there is no second list
#    an address that is gone is written nowhere  not in a page either
#    ssh is never told to skip the identity      an address that changed hands
#      check                                     must be refused, not entered
# ===========================================================================

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import machines  # noqa: E402
import quoted  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

GRN, RED, BLD, OFF = '\033[32m', '\033[31m', '\033[1m', '\033[0m'

LIST = 'deploy/machines.txt'
EXPLORER = 'explorer/lib/seeds.js'

# Places that carry an address of ours by design, and why.
CARRIES = {
    LIST: 'the list',
    EXPLORER: 'compared with the list below',
    'contrib/seeds/nodes_main.txt': 'compiled into the node; changes with a release',
    'contrib/seeds/nodes_test.txt': 'compiled into the node; changes with a release',
}

# Prose may name a machine that runs. Code may not: it reads the list.
PROSE = ('.md', '.txt', '.html')

SKIPS_IDENTITY = re.compile(
    r'StrictHostKeyChecking["\']?[=\s,"\']+no\b|'
    r'UserKnownHostsFile["\']?[=\s,"\']+/dev/null')

failures = []


def ok(msg):
    print(f'  {GRN}ok{OFF}    {msg}')


def bad(msg, lines=()):
    print(f'  {RED}FAIL{OFF}  {msg}')
    for line in lines:
        print(f'        {line}')
    failures.append(msg)


print()
print(f'{BLD}our machines are one list{OFF}')
print()

# ---- 1. the list -----------------------------------------------------------
try:
    runs = {address: place for place, address in machines.running(ROOT / LIST)}
    gone = {address: place for place, address in machines.gone(ROOT / LIST)}
except (OSError, ValueError) as e:
    bad(f'{LIST} cannot be read', [str(e)])
    sys.exit(1)
ok(f'{LIST} names ' + ', '.join(f'{p} ({a})' for a, p in runs.items()))

# ---- 2. the explorer's copy ------------------------------------------------
try:
    m = re.search(r'const\s+PLACES\s*=\s*\{(.*?)\};',
                  (ROOT / EXPLORER).read_text(encoding='utf-8'), re.S)
    places = dict(re.findall(r"'([0-9a-fA-F.:]+)'\s*:\s*'([^']+)'",
                             m.group(1))) if m else {}
except OSError:
    places = {}
if places == runs:
    ok('the explorer names exactly those')
else:
    bad(f'{EXPLORER} names other machines than the list does',
        [f'the list      {runs}', f'the explorer  {places}'])

# ---- 3. no second list, and nobody goes where we are gone from -------------
r = subprocess.run(['git', 'ls-files', '-z'], cwd=str(ROOT),
                   capture_output=True, text=True, encoding='utf-8')
if r.returncode != 0:
    print('  !!    git could not list the tree, so no file was read')
    sys.exit(2)

second, stale, blind = [], [], []
for rel in filter(None, r.stdout.split('\0')):
    try:
        text = quoted.strip_quoted((ROOT / rel).read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError):
        continue                                    # a picture, or gone
    for n, line in enumerate(text.splitlines(), 1):
        if SKIPS_IDENTITY.search(line):
            blind.append(f'{rel}:{n}  {line.strip()[:90]}')
        if rel in CARRIES:
            continue
        for address in {**runs, **gone}:
            if not re.search(rf'(?<![\d.]){re.escape(address)}(?![\d.]*\d)', line):
                continue
            if address in gone:
                stale.append(f'{rel}:{n}  {address} ({gone[address]})')
            elif not rel.endswith(PROSE):
                second.append(f'{rel}:{n}  {address} ({runs[address]})')

if second:
    bad(f'{len(second)} line(s) of code write the address of a machine by hand',
        second + ['', f'Read it from {LIST}: scripts/lib/machines.py or .sh.'])
else:
    ok('no code keeps a list of its own')

if stale:
    bad(f'{len(stale)} line(s) still name an address that is not ours any more',
        stale + ['', 'A tool must not go there, and a page must not send anybody.',
                 'A record of the past is quoted: scripts/lib/quoted.py.'])
else:
    ok('nothing names an address that is not ours any more')

# ---- 4. a machine that is not the one we knew is refused -------------------
if blind:
    bad(f'{len(blind)} line(s) tell ssh not to check which machine answered',
        blind + ['', 'StrictHostKeyChecking=accept-new takes a new machine and '
                 'refuses a changed one.'])
else:
    ok('ssh always checks which machine answered')

print()
if failures:
    print(f'{RED}{BLD}  {len(failures)} failed{OFF}')
    print()
    sys.exit(1)

print(f'{GRN}{BLD}  the machines are named in one place and read from it{OFF}')
print()
sys.exit(0)
