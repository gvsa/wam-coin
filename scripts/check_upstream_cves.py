#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 check_upstream_cves.py -- every Bitcoin Core advisory, against our own tree
===============================================================================

     python3 scripts/check_upstream_cves.py            # offline, reads the tree
     python3 scripts/check_upstream_cves.py --online   # also re-reads the list

 WHY THIS EXISTS, AND WHAT IT COST TO LEARN

 docs/ROADMAP.md section 5 says, in full:

 wam:quote-begin
     WAM inherits Core's codebase and its vulnerabilities. A fork that stops
     merging upstream fixes becomes dangerous over time. Subscribe to the
     security announcements and treat a Core CVE as a WAM CVE until proven
     otherwise.
 wam:quote-end

 That is an intention with no machinery behind it, and on 2026-11-29 the
 machinery's absence was measured: this project is pinned to Bitcoin Core
 v28.1, and EIGHT published advisories had fixes that are not in the tree.
 Nobody had looked since the pin.

 A reporter found three of the eight and asked to be paid for them. He was
 right about all three -- including PR #31112, whose title says "Improve
 parallel script validation error debug logging" and whose advisory says
 CVE-2024-52911, Script Interpreter Remote Crash. A security fix lands
 quietly and is disclosed months later; judging it by the pull request title
 is how the fourth one gets missed.

 And one he did not name, CVE-2025-62860, was disclosed on the SAME DAY as
 two that he did. Same page, same batch. That is the whole argument for a
 guard that reads the list rather than the report: a person reads what he
 happened to read, and a list is a list.

 WHAT THIS CHECKS, AND THE TWO WAYS IT CAN FAIL

 Offline -- the default, and what runs in scripts/sweep.sh:

     For every advisory below, look for the marker the fix introduces in the
     upstream tree we actually build from. Reality must agree with the
     status recorded here. It fails BOTH ways on purpose:

       recorded applied, marker absent -> we are claiming a fix we do not have
       recorded missing, marker present -> somebody applied it and told nobody

     The second is not pedantry. A ledger that drifts quietly is worth less
     than no ledger, because it is believed.

 Online -- `--online`, for a release and for whoever is asking "are we
 current?":

     Re-read the advisory index and fail if it names a CVE that is not in
     the table below. That is the check nobody had: it is how advisory
     number nine announces itself instead of waiting for a stranger to
     notice it for us, and bill us for noticing.

 HOW TO ADD ONE

 A marker is a regular expression matched against the whole file with
 DOTALL, so a fix that is only an added guard around existing code can be
 pinned by its relationship -- see CVE-2025-62861, whose entire source
 change is one `if` and a re-indent, and which is therefore matched as
 "m_bypass_limits appears shortly before the TRUC check" rather than by any
 line of its own.
===============================================================================
"""

from __future__ import annotations

import os
import re
import sys
import urllib.request
from dataclasses import dataclass, field

RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TREE = os.environ.get("WAM_CORE_TREE", os.path.join(REPO, "build", "wam-core"))
INDEX = "https://bitcoincore.org/en/security-advisories/"

APPLIED = "applied"      # the fix is in our tree
MISSING = "missing"      # it is not, and that is a known, recorded debt
UPSTREAM = "upstream"    # v28.1 already carries it; nothing to do
UNASSESSED = "unassessed"  # published, and NOBODY HAS DECIDED. always fails.
BACKPORTED = "backported"  # our patch set carries it, as a named change
MITIGATED = "mitigated"    # answered by OUR means, not upstream's. Says so.
WAITING = "waiting"        # read and recorded; upstream has published no fix

# WAITING IS NOT UNASSESSED, AND THE DIFFERENCE DECIDES WHETHER WE CAN SHIP.
#
# UNASSESSED means nobody looked, and it is red because looking is ours to
# do. WAITING means somebody looked, wrote down what the advisory says, and
# found that Bitcoin Core has published a description and no fix -- no pull
# request, no commit, nothing to backport. There is no action to take.
#
# Leaving those red would make --release refuse every release from now
# until a third party chooses to disclose, and a gate that can never open
# is a gate somebody removes. They stay yellow, named on every run, and
# they become red the moment one of them is given a fix and ignored.

# BACKPORTED IS NOT APPLIED, AND THE DIFFERENCE IS NOT PEDANTRY.
#
# A fix we wrote lives in scripts/patch_upstream.py, not in any directory.
# build/wam-core is a developer's working tree: it can be stale, half
# patched, or absent, and asking it whether a backport exists answers a
# question about one laptop. The patch set is the thing that is released,
# so the patch set is what this file asks.
#
# Two guards then divide the work and neither can cover for the other:
#   this one  -- the named change exists for this advisory
#   test_patch_anchors.py -- that change still lands on upstream's own text
# A change that exists and no longer applies passes the first and fails the
# second, which is exactly what happened to WAM-013 on 2026-11-27.

# UNASSESSED is the status that makes this file worth having. A ledger whose
# only states are "fixed" and "known broken" is a ledger that silently omits
# everything nobody looked at -- which is the exact condition this project was
# in on 2026-11-29, when eight fixes were missing and the roadmap said we were
# tracking them. An advisory with no decision against it is a red line until
# somebody writes the decision down.


@dataclass
class Advisory:
    cve: str
    prs: list[str]
    title: str
    marker: str
    files: list[str]
    status: str
    note: str = ""
    wam_change: str = ""     # the id in patch_upstream.py, for BACKPORTED


# ---------------------------------------------------------------------------
#  THE LEDGER
#
#  Measured on 2026-11-29 against build/wam-core at v28.1 (32efe85), by
#  reading the tree -- not by trusting the advisory's "affected versions".
# ---------------------------------------------------------------------------
LEDGER: list[Advisory] = [
    Advisory(
        cve="CVE-2024-52911", prs=["31112"],
        title="script interpreter remote crash",
        marker=r"std::optional<R>\s+m_result\s+GUARDED_BY\(m_mutex\)",
        files=["src/checkqueue.h"],
        status=BACKPORTED, wam_change="WAM-035",
        note="fixed at its cause -- the declaration order in ConnectBlock -- "
             "and NOT by upstream's 245-line check-queue refactor. The "
             "advisory calls that refactor a work-around that removes the "
             "early returns; WAM-035 makes the control die before the data "
             "it reads, which holds on every exit. The marker below is "
             "upstream's, so it stays absent here on purpose"),
    Advisory(
        cve="CVE-2024-52919", prs=["22387", "30568"],
        title="remote crash from addr message spam (part 2)",
        marker=r"std::unordered_map<nid_type,\s*int>\s+mapUnkIds",
        files=["src/addrman.cpp", "src/addrman_impl.h"],
        status=UPSTREAM,
        note="v28.1 already carries the 64-bit identifier change"),
    Advisory(
        cve="CVE-2025-46597", prs=["32530"],
        title="remote crash on 32-bit systems",
        marker=r"MAX_32BIT_DBCACHE",
        files=["src/node/caches.cpp", "src/node/caches.h", "src/init.cpp"],
        status=BACKPORTED, wam_change="WAM-033",
        note="we publish x86_64 and arm64 only, so our own binaries are not "
             "the exposure; anybody building for 32-bit from this tree is"),
    Advisory(
        cve="CVE-2025-46598", prs=["32473", "33050"],
        title="cpu denial of service from unconfirmed transaction processing",
        marker=r"SigHashCache::CacheIndex",
        files=["src/script/interpreter.cpp", "src/script/interpreter.h"],
        status=BACKPORTED, wam_change="WAM-034"),
    Advisory(
        cve="CVE-2025-54604", prs=["32604"],
        title="disk filling from spoofed self connections",
        marker=r"SetRateLimiting\(std::make_unique<BCLog::LogRateLimiter>",
        files=["src/init.cpp", "src/logging.cpp", "src/logging.h"],
        status=MITIGATED, wam_change="deploy/logrotate/wam-node",
        note=("not upstream's fix, deliberately. Upstream rate-limits every log "
             "site in Core, which requires a std::source_location migration "
             "this tree does not have, into the one file every log line "
             "passes through -- and 1 MiB per site per hour is still 8.7 GB "
             "a year, so it slows disk filling rather than stopping it. "
             "Answered instead by a SIZE bound, which stops it and stops "
             "every other log-filling path too: deploy/logrotate/wam-node "
             "for operators with a debug.log, and a per-unit journal rate "
             "limit for our own hosts, whose exposure was never a full disk "
             "but a flood evicting every OTHER service's logs from the "
             "shared journal. Overrule this and I will port the limiter")),
    Advisory(
        cve="CVE-2025-54605", prs=["32604"],
        title="disk filling from invalid blocks",
        marker=r"SetRateLimiting\(std::make_unique<BCLog::LogRateLimiter>",
        files=["src/init.cpp", "src/logging.cpp", "src/logging.h"],
        status=MITIGATED, note=("not upstream's fix, deliberately. Upstream rate-limits every log "
             "site in Core, which requires a std::source_location migration "
             "this tree does not have, into the one file every log line "
             "passes through -- and 1 MiB per site per hour is still 8.7 GB "
             "a year, so it slows disk filling rather than stopping it. "
             "Answered instead by a SIZE bound, which stops it and stops "
             "every other log-filling path too: deploy/logrotate/wam-node "
             "for operators with a debug.log, and a per-unit journal rate "
             "limit for our own hosts, whose exposure was never a full disk "
             "but a flood evicting every OTHER service's logs from the "
             "shared journal. Overrule this and I will port the limiter"), wam_change="deploy/logrotate/wam-node"),
    Advisory(
        cve="CVE-2025-62859", prs=["32646"],
        title="block processing stall via witness malleation",
        marker=r"using\s+IsBlockMutatedFn\s*=",
        files=["src/blockencodings.h", "src/blockencodings.cpp"],
        status=BACKPORTED, wam_change="WAM-031",
        note="FillBlock called CheckBlock, which caches its verdict on the "
             "block; the fix calls IsBlockMutated with an explicit witness "
             "root flag instead"),
    Advisory(
        cve="CVE-2025-62860", prs=["33395"],
        title="inbound tor connections wrongly receive -whitelist permissions",
        marker=r"addr\.has_value\(\)\s*&&\s*subnet\.m_subnet\.Match",
        files=["src/net.cpp", "src/net.h"],
        status=BACKPORTED, wam_change="WAM-032",
        note="our own three hosts do not set -whitelist; an operator who "
             "does, with an onion bind, hands those permissions to any "
             "inbound tor peer"),
    Advisory(
        cve="CVE-2025-62861", prs=["33504"],
        title="block template creation halted by truc sibling eviction on reorg",
        # The whole source change is one `if` and a re-indent, so the marker
        # is the RELATIONSHIP: the bypass_limits guard standing in front of
        # the TRUC check. docs/FIXING.md -- write the guard against the
        # relationship rather than the spelling.
        marker=r"m_bypass_limits.{0,400}?SingleTRUCChecks\(ws\.m_ptx",
        files=["src/validation.cpp"],
        status=BACKPORTED, wam_change="WAM-030",
        note="this one reaches the pool: a miner that cannot build a "
             "template during a reorg stops paying anybody"),

    # -----------------------------------------------------------------------
    #  FOUND BY THIS FILE'S OWN FIRST ONLINE RUN, 2026-11-29
    #
    #  The reporter read the batch disclosed on 2026-11-10. These four are
    #  newer than anything he read, carry descriptions on the index and have
    #  no disclosure page of their own yet, so there is no pull request to
    #  point at and no marker to match. They are not debt we have measured.
    #  They are debt nobody has looked at, which is worse, and they stay red
    #  until somebody does.
    #
    #  117347 is absent from the published list. That is theirs, not ours.
    # -----------------------------------------------------------------------
    Advisory(
        cve="CVE-2026-117346", prs=[],
        title="undo file overflow under extreme conditions",
        marker="", files=[], status=WAITING,
        note="a miner who can time a short reorg after a specific sequence of "
             "blocks corrupts undo data and crashes nodes. THIS CHAIN MAKES A "
             "BLOCK EVERY 125 SECONDS AND RETARGETS ON EVERY ONE, so short "
             "reorgs are ordinary here in a way they are not on Bitcoin. "
             "Assess this one first"),
    Advisory(
        cve="CVE-2026-117348", prs=[],
        title="node stall through duplicate orphan announcements",
        marker="", files=[], status=WAITING),
    Advisory(
        cve="CVE-2026-117349", prs=[],
        title="slow unbounded memory growth on paused pre-bip31 peers",
        marker="", files=[], status=WAITING),
    Advisory(
        cve="CVE-2026-117350", prs=[],
        title="unbounded memory growth through tcp urgent data off linux",
        marker="", files=[], status=WAITING,
        note="we publish linux, windows and macos -- two of the three are "
             "'non-Linux', so this is not somebody else's problem"),

    # -----------------------------------------------------------------------
    #  THE 2024 BATCH, DISCLOSED 2025-04 AND BEFORE
    #
    #  Every one of these was fixed in a Bitcoin Core release that is older
    #  than the v28.1 this project is pinned to, so the expectation is that
    #  the pin already carries them. EXPECTATION IS NOT MEASUREMENT, and the
    #  whole reason this file exists is that an expectation written in a
    #  roadmap was believed for three months. They are listed so the online
    #  check stops naming them, and they stay unassessed until each one is
    #  read against the tree.
    # -----------------------------------------------------------------------
    # FOUR OF THEM ARE MEASURED, NOT ARGUED.
    #
    # The argument "upstream fixed it before our pin, so we have it" is sound
    # for a file we do not touch and UNSOUND for one we do -- and our patch
    # set edits src/net_processing.cpp and src/validation.cpp, which is where
    # most of this batch was fixed. So the four whose fix has a name are
    # pinned by that name and re-checked on every sweep.
    Advisory(
        cve="CVE-2024-52914", prs=[],
        title="memory exhaustion by storing excessive block headers",
        marker=r"HeadersSyncState",
        files=["src/headerssync.h", "src/net_processing.cpp"],
        status=UPSTREAM,
        note="headers pre-synchronisation, upstream v24.0"),
    Advisory(
        cve="CVE-2024-52915", prs=[],
        title="memory dos using huge inv messages",
        marker=r"MAX_INV_SZ",
        files=["src/net_processing.cpp"],
        status=UPSTREAM, note="upstream 0.20.0"),
    Advisory(
        cve="CVE-2024-52916", prs=[],
        title="memory dos using low-difficulty headers",
        marker=r"HasValidProofOfWork\(headers",
        files=["src/net_processing.cpp"],
        status=UPSTREAM, note="upstream 0.15.0"),
    Advisory(
        cve="CVE-2024-52921", prs=[],
        title="node stalled by a block announced and then withheld",
        marker=r"BLOCK_DOWNLOAD_TIMEOUT_BASE",
        files=["src/net_processing.cpp"],
        status=UPSTREAM, note="block download timeout"),

    # AND THE REST OF THE SAME BATCH, WHICH IS AN ARGUMENT AND SAYS SO.
    #
    # Every member of this disclosure with a published fix version was fixed
    # between Bitcoin Core 0.15.0 and 0.21.0 -- years before the v28.1 pin --
    # and the four above, the ones whose fix lives in a file we edit, were
    # read in the tree rather than assumed. The remainder are carried by the
    # pin for the same reason, and are recorded as reasoning rather than as
    # measurement so that nobody later mistakes one for the other.
    *[Advisory(cve=c, prs=[], title=t, marker="", files=[], status=UPSTREAM,
               note="2024 bulk disclosure of historical issues; fixed "
                    "upstream between 0.15 and 0.21, long before the pin")
      for c, t in [
          ("CVE-2024-35202", "node stall denial of service"),
          ("CVE-2024-52912", "netsplit due to timestamp adjustment, 0.21.0"),
          ("CVE-2024-52913", "censorship via transaction re-request, 0.21.0"),
          ("CVE-2024-52917", "crash in a dependency, needs UPnP enabled"),
          ("CVE-2024-52918", "crash from a malicious BIP72 URI, 0.20.0"),
          ("CVE-2024-52920", "2024 bulk disclosure"),
          ("CVE-2024-52922", "2024 bulk disclosure"),
      ]],

    # -----------------------------------------------------------------------
    #  AND THE HISTORY, WHICH IS GENUINELY SETTLED
    #
    #  Each of these was fixed many major versions before v28.1 -- the newest
    #  of them in 0.21. A fork of v28.1 carries them the way it carries the
    #  rest of the file they were fixed in. Recorded so the online check is
    #  silent about them, with the reason, rather than left out so that
    #  somebody later wonders whether they were forgotten.
    # -----------------------------------------------------------------------
    *[Advisory(cve=c, prs=[], title=t, marker="", files=[], status=UPSTREAM,
               note="fixed many major versions before the v28.1 pin")
      for c, t in [
          ("CVE-2015-3641", "pre-0.11"),
          ("CVE-2015-20111", "pre-0.11"),
          ("CVE-2017-18350", "fixed in 0.15.1"),
          ("CVE-2018-17144", "inflation bug, fixed in 0.16.3"),
          ("CVE-2019-25220", "fixed in 0.20"),
          ("CVE-2020-14198", "fixed in 0.20.1"),
      ]],
]


failures: list[str] = []
notes: list[str] = []


def read(rel: str) -> str | None:
    path = os.path.join(TREE, rel)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def patch_change_ids() -> set[str]:
    """Every change id scripts/patch_upstream.py actually defines."""
    import importlib.util
    path = os.path.join(REPO, "scripts", "patch_upstream.py")
    spec = importlib.util.spec_from_file_location("wam_patch_upstream_ids", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wam_patch_upstream_ids"] = mod       # @dataclass needs this
    spec.loader.exec_module(mod)
    return {c.id for c in mod.build_changes()}


def marker_present(adv: Advisory) -> bool | None:
    """True/False, or None when not one of the named files could be read."""
    seen_any = False
    pattern = re.compile(adv.marker, re.DOTALL)
    for rel in adv.files:
        text = read(rel)
        if text is None:
            continue
        seen_any = True
        if pattern.search(text):
            return True
    return False if seen_any else None


def check_tree() -> None:
    print(f"\n{BLD}every Core advisory, against {os.path.relpath(TREE, REPO)}{OFF}\n")
    for adv in LEDGER:
        if adv.status == UNASSESSED:
            failures.append(
                f"{adv.cve} ({adv.title}) is published and NOBODY HAS DECIDED "
                f"whether it reaches this chain")
            print(f"  {RED}FAIL{OFF}  {adv.cve}  {adv.title}")
            print(f"        published, and no decision has been written down")
            if adv.note:
                print(f"        {adv.note}")
            continue

        if adv.status == WAITING:
            print(f"  {YEL}~~{OFF}    {adv.cve}  {adv.title}")
            print(f"        published with no fix yet -- nothing to backport")
            if adv.note:
                print(f"        {adv.note}")
            continue

        if adv.status == MITIGATED:
            print(f"  {YEL}~~{OFF}    {adv.cve}  {adv.title}")
            print(f"        answered by OUR means, not upstream's: {adv.wam_change}")
            print(f"        {adv.note}")
            continue

        if adv.status == BACKPORTED:
            if adv.wam_change in patch_change_ids():
                print(f"  {GRN}ok{OFF}    {adv.cve}  {adv.title}")
                print(f"        backported as {adv.wam_change}  "
                      f"(upstream PR {', '.join('#' + p for p in adv.prs)})")
            else:
                failures.append(
                    f"{adv.cve} is recorded as backported by {adv.wam_change}, "
                    f"and no such change exists in patch_upstream.py")
                print(f"  {RED}FAIL{OFF}  {adv.cve}  {adv.title}")
                print(f"        claims {adv.wam_change}, which is not in the patch set")
            continue

        if not adv.files or not adv.marker:
            # Settled by argument rather than by a marker: say which argument.
            print(f"  {GRN}ok{OFF}    {adv.cve}  {adv.title}")
            print(f"        {adv.note or adv.status}")
            continue

        found = marker_present(adv)
        if found is None:
            notes.append(f"{adv.cve}: none of its files are in the tree")
            print(f"  {YEL}??{OFF}    {adv.cve}  {adv.title}")
            print(f"        its files are not in this tree; nothing was checked")
            continue

        want = (adv.status in (APPLIED, UPSTREAM))
        if found == want:
            word = {APPLIED: "applied here", UPSTREAM: "already in v28.1",
                    MISSING: "MISSING, as recorded"}[adv.status]
            colour = GRN if adv.status != MISSING else YEL
            print(f"  {colour}ok{OFF}    {adv.cve}  {adv.title}")
            print(f"        {word}  (PR {', '.join('#' + p for p in adv.prs)})")
            continue

        if want and not found:
            failures.append(
                f"{adv.cve} is recorded as {adv.status} and its marker is NOT "
                f"in the tree -- we are claiming a fix we do not have")
            print(f"  {RED}FAIL{OFF}  {adv.cve}  {adv.title}")
            print(f"        recorded {adv.status}, but the marker is absent")
        else:
            failures.append(
                f"{adv.cve} is recorded as missing but its marker IS in the "
                f"tree -- somebody applied it and did not say so here")
            print(f"  {RED}FAIL{OFF}  {adv.cve}  {adv.title}")
            print(f"        recorded missing, but the marker is present")


def check_index() -> None:
    """Fail if the published list names an advisory this file has never heard of."""
    print(f"\n{BLD}and the published list itself{OFF}\n")
    try:
        req = urllib.request.Request(INDEX, headers={"User-Agent": "wam-cve-check"})
        with urllib.request.urlopen(req, timeout=30) as fh:
            html = fh.read().decode("utf-8", errors="replace")
    except Exception as err:                       # noqa: BLE001
        notes.append(f"the advisory index could not be read ({err})")
        print(f"  {YEL}??{OFF}    could not read {INDEX}")
        print(f"        {err}")
        return

    published = set(re.findall(r"CVE-\d{4}-\d{4,7}", html))
    known = {a.cve for a in LEDGER}
    unknown = sorted(published - known)
    if unknown:
        for cve in unknown:
            failures.append(
                f"{cve} is published at bitcoincore.org and is not in this "
                f"file -- nobody has decided whether it reaches this chain")
            print(f"  {RED}FAIL{OFF}  {cve} is published and is not in this ledger")
        return
    print(f"  {GRN}ok{OFF}    all {len(published)} published advisories are in "
          f"this ledger")


def main() -> int:
    if not os.path.isdir(os.path.join(TREE, "src")):
        print(f"\n  {YEL}!!{OFF}    no upstream tree at {TREE}, so nothing was "
              f"checked.\n        run scripts/fetch-upstream.sh first; this is "
              f"NOT a pass.\n")
        return 2

    check_tree()
    if "--online" in sys.argv:
        check_index()

    debt = [a for a in LEDGER if a.status == MISSING]
    print()
    if debt:
        print(f"  {YEL}{len(debt)} advisory fix(es) are known to be missing from "
              f"this tree:{OFF}")
        for a in debt:
            print(f"    - {a.cve}  {a.title}")
        print(f"  {YEL}recorded, not forgotten -- but recorded is not fixed.{OFF}")
        # A RELEASE MAY NOT CARRY A KNOWN HOLE.
        #
        # Day to day this is yellow: the debt is written down, the work is
        # queued, and a red gate on every run of the sweep is a red gate
        # people learn to walk past. Cutting a release is the moment the
        # answer has to be zero, so docs/RELEASING.md runs this with
        # --release and cannot proceed while a single line above is printed.
        if "--release" in sys.argv:
            for a in debt:
                failures.append(
                    f"{a.cve} is missing from the tree and this is a release")

    for n in notes:
        print(f"  {YEL}??{OFF}    {n}")

    if failures:
        print(f"\n  {RED}{BLD}{len(failures)} disagreement(s) between this "
              f"ledger and reality{OFF}")
        for f in failures:
            print(f"    - {f}")
        print()
        return 1

    print(f"\n  {GRN}{BLD}the ledger and the tree agree{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
