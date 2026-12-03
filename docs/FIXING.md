# How a defect is fixed here

A report names one place. The place is never the unit of work. The class is.

This file exists because the project kept paying for the same hole.

---

## The rule

**1. Name the class in one sentence that does not contain the instance.**

Not "`sweep_pool_fee.py` passes the Redis password with `-a`".
That sentence is the instance and it is already fixed by reading it.

The class is: *"a secret reaches a command line, in any tool, by any flag."*
A sentence that still contains the reporter's spelling is not a class, and the
next instance will be written in a spelling nobody thought of.

**2. Sweep the whole repository for that class before the fix ships.**

Not the file. Not the directory. The repository. Write the sweep down so it
can be run again — a sweep that lives in somebody's shell history was never
run as far as anyone else is concerned.

**3. Fix every instance the sweep returns.**

**4. Write the guard against the relationship, not the spelling.**

A guard that matches a string matches that string. A guard that asks a
question — *does any command line here carry a value that could be a secret?*
— keeps working when somebody invents a new way to be wrong.

A guard may not carry a hand-written list of directories. A directory nobody
remembered to add is indistinguishable from a directory with nothing wrong in
it, and the summary line says "186 scripts scanned" either way.

**5. Watch the guard fail.**

Plant one live instance per class the guard claims to cover and require a
refusal for each, next to the shapes that must stay quiet. A guard that has
only ever been seen passing is a guard whose shape nobody knows.

**6. Nothing is called fixed until the sweep returns empty and the planted
instances are refused.**

"Fixed" means the class is empty, not that the reported line changed.

---

## What the sweep finds is ours

An instance found by our own sweep is fixed silently: no bounty, no
announcement, no row in the table. It was not reported; it was found. The
reporter is paid for the instance they sent and for nothing the sweep turns
up afterwards.

This is also the only defence against the economics. A reporter who finds one
instance of a class and is paid for it is a reporter doing their job. A
project that fixes that instance and leaves nine more standing has written
nine more invoices and signed all of them.

---

## Why this file exists

`scripts/check_rpc_secrets.py` was written on 13 November 2026 after two
scripts put the node's RPC password into `/proc/<pid>/cmdline`. It was then
widened **five times**, each time after somebody outside this project proved
it silent on a spelling its own header said it covered:

| | what was invisible | reported by |
|---|---|---|
| 2026-11-21 | `-rpcpassword "$P"` — the separated spelling | pre-release review |
| 2026-11-22 | `["-rpcpassword", p]` — the argv-list spelling | Warung Bunda Kanse Bunda |
| 2026-11-26 | `python3 - "$RPC_PASS"` — no flag at all | Radenlingga |
| 2026-11-26 | its own `--rpcpassword`, the parent's command line | mpit |
| 2026-11-27 | `redis-cli -a "$P"` — a different tool entirely | uxlinkfeb1 |

Five reports. Five patches. Each one added a **spelling**. Not one of them
asked the general question, and the general question is one line long.

Sweeping the class on 28 November 2026 — every tool this repository invokes
that takes a secret in argv, every directory — found three more that nobody
had reported:

- `deploy/wam-backup.sh`, on every scheduled backup, five call sites
- `bots/setup.sh`, and that one is the **node's** RPC password, not Redis's
- `deploy/systemd/wamd-testnet.service`, `-rpcuser=t -rpcpassword=t` on a
  live unit — while `deploy/systemd/laptop/README.md` says of a *different*
  unit "It carries no secret. The unit used to pass `-rpcuser=t
  -rpcpassword=t`". The same mistake was found once, fixed in the unit in
  front of the person who found it, and left standing in the one beside it.

`bots/` was not even in the list of directories the guard scanned.

The guard now reads 339 scripts in every directory, carries a catalogue of
eight tools rather than one flag, and
`scripts/test/test_argv_secret_catalogue.py` plants seventeen live command
lines and requires a refusal for each. That test found a real hole on its
first run: in a Python file an unquoted word in an argv list is a variable,
and the test for "could this be the real password" was looking for a shell
`$`.

---

## The same shape, elsewhere in this repository

This is not one bad file. It is the default failure mode of a guard written
in a hurry after a report:

- `scripts/check_android_miner.py` passed an invariant because the declaration
  it looked for survived in a **comment** after the function was renamed.
- `scripts/verify_release.sh` was bypassed by a filename whose second line was
  a listed name, because `grep -F` splits its pattern on newlines.
- A guard written to refuse a systemd unit that still passed `-rpcpassword`
  matched the **comment** in that unit explaining the flag it no longer
  passes, and refused to install the fix.

All three are the same question asked the same wrong way: *does this text
contain that string?* instead of *is this relationship true?*
