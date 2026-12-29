#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 check_bounty_rows.py -- one row per finding, and the rows agree with the
                         entries underneath them
===============================================================================

     python3 scripts/check_bounty_rows.py

 WHY THIS EXISTS

 SECURITY.md carries two records of the same thing: a summary table near the
 top, and a detailed entry for every finding further down. They drifted, and
 the drift was found by the founder reading the page rather than by anything
 here.

 It drifted in the way a summary always does. The prose said "1,950 to three
 people on 9 November, and 650 to two more on 13 November". The arithmetic
 was right and the sentence named nobody, so no reader could check one figure
 in it against one entry -- and a reporter asking what their own finding had
 been worth could not be answered from it at all.

 Worse, one entry carried TWO findings under one number: "10,250 WAM -- a
 broadcast payment paid a second time, and three more faults in the same
 accounting". Two findings at two rungs, which the reporter had himself
 named separately. Printed as a sum, neither could be priced, and the next
 person to report either one could not be told what the first had been worth.

 The founder's instruction, 19 November 2026: the table must match the
 entries, person by person and value by value, and two findings from one
 person are never one figure.

 WHAT THIS CHECKS

   every table row has an entry with the same amount    no row invented
   every entry appears as a table row                   no entry hidden
   the two agree on how many findings exist             no merging

 It compares MULTISETS of amounts, not sums. A sum hides exactly the fault
 this was written for: 10,000 + 250 and one row of 10,250 add to the same
 number, and that is the whole defect.

 AND THE SENTENCE THAT OPENS EACH SECTION

 On 2026-12-05 one rung in the unpaid section was lowered from 2,000 to 400.
 The table moved, the entry moved, every check above passed -- and the
 sentence at the head of the section still said "Thirty-eight findings from
 four people, 15,000 WAM", which is 1,600 more than the page owed. It was
 caught by the founder adding up the rows, which is exactly the reading this
 file exists to spare him.

 A total in prose is a claim about the rows underneath it, so it is checked
 against them: the amount AND the count, with the count written as a word
 because that is how the page writes it. Nothing is derived for the page; if
 the sentence is wrong this fails and says what the rows actually come to.

 EXIT CODES, this project's convention

     0  the table and the entries describe the same findings
     1  they do not
     2  SECURITY.md could not be read, so nothing was checked
===============================================================================
"""

from __future__ import annotations

import collections
import difflib
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import quoted  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SECURITY = ROOT / "SECURITY.md"

RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

# | who | reported | finding | amount | paid |
#
# THE DATE IS A COLUMN AND NOT A COURTESY.
#
# Until 2026-12-07 the only date in this table was the day the money left.
# A reader asking "what did this person report, and when" could answer the
# first half from the table and had to go down to the entry for the second,
# and the thirty-eight unpaid rows carried no date at all -- so a person who
# reports in two different releases read as one undated block. The day the
# finding ARRIVED is now a column, lifted from the entry that records it,
# and this check holds the two in agreement.
ROW = re.compile(r"^\|\s*([^|]{2,40}?)\s*\|\s*(\d{1,2}\s+\w{3}\s+\d{4})\s*\|"
                 r"\s*([^|]+?)\s*\|\s*([\d,]+)\s*\|\s*([^|]+?)\s*\|\s*$")

MONTH = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April",
         "May": "May", "Jun": "June", "Jul": "July", "Aug": "August",
         "Sep": "September", "Oct": "October", "Nov": "November",
         "Dec": "December"}

# **N WAM — ... accepted DATE, STATUS.**
#
# `accepted\s` and not `accepted `: SECURITY.md is hard-wrapped, so the date
# lands on the next line about a third of the time. Written with a literal
# space this read 11 entries out of 17 and accused the table of inventing
# six findings -- a check that cries wolf about money is worse than no check,
# because the next real drift is read as another parsing bug.
ENTRY = re.compile(r"^\*\*([\d,]+) WAM\s*[—–-]\s*(.+?),\s*accepted\s"
                   r"+(\d{1,2})\s+(\w+)\s+(\d{4})", re.S)


def amount(text: str) -> int:
    return int(text.replace(",", ""))


# Written as words on the page -- "Thirty-eight findings from four people" --
# so the check reads words. Digits are accepted too, because a later editor
# may well write them.
ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
        "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
        "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
        "seventy": 70, "eighty": 80, "ninety": 90}


def spelled(word: str) -> int | None:
    """"thirty-eight" -> 38. None when it is not a number at all."""
    w = word.strip().lower().replace("–", "-").replace("—", "-")
    if w.replace(",", "").isdigit():
        return int(w.replace(",", ""))
    if w in ONES:
        return ONES[w]
    if w in TENS:
        return TENS[w]
    if "-" in w:
        a, _, b = w.partition("-")
        if a in TENS and b in ONES:
            return TENS[a] + ONES[b]
    return None


# "Thirty-eight findings from four people, **15,000 WAM**, ..."
#            ^^^^^ count                      ^^^^^^ total
#
# TWO PROBES AND NOT ONE PATTERN, BECAUSE ONE PATTERN WENT QUIET.
#
# This was a single regex requiring the count and the total side by side with
# no full stop between them. The 2026-12-05 wording it was written against
# -- "Thirty-eight findings from four people, **15,000 WAM**" -- was then
# rewritten into two sentences, and the regex stopped matching: no match
# meant the section was skipped, so the check that exists to hold a section's
# prose to its rows passed by not reading them. A guard that goes silent when
# the sentence is rephrased is worse than no guard, because the silence looks
# like a pass.
#
# The count and the total are read separately now, each checked if the
# section states it, and a section with entries that states NEITHER fails.
# That also brought the round above under the check for the first time: it
# says "Thirty-one findings" and names no total, which the one pattern could
# never have read.
COUNT = re.compile(r"([A-Za-z-]+|[\d,]+)\s+findings?\b", re.S)
TOTAL = re.compile(r"\*\*([\d,]+)\s*WAM\*\*", re.S)


def section_claims(text: str) -> list[tuple[str, int | None, int | None,
                                            list[int]]]:
    """Each `### ` section with entries: what its opening paragraph claims."""
    out = []
    parts = re.split(r"^(### .*)$", text, flags=re.M)
    for head, body in zip(parts[1::2], parts[2::2]):
        paras = re.split(r"\n\s*\n", body)
        found = [amount(e.group(1))
                 for para in paras
                 if (e := ENTRY.match(para.strip()))]
        if not found:
            continue                  # prose only: nothing to be wrong about
        # The claim is in the paragraph that opens the section. A figure
        # further down belongs to one entry and is checked by the multiset.
        first = next((p for p in paras if p.strip()), "")
        c = COUNT.search(first)
        t = TOTAL.search(first)
        out.append((head[4:].strip(),
                    spelled(c.group(1)) if c else None,
                    amount(t.group(1)) if t else None,
                    found))
    return out


def main() -> int:
    print(f"\n{BLD}one row per finding, and the rows match the entries{OFF}\n")

    # THIS FILE QUOTES ITS OWN HEADINGS, SO THE MARKS ARE HONOURED.
    #
    # SECURITY.md explains its own corrections in prose, and explaining a
    # merged entry means printing the merged heading. A line that quotes
    # `**10,250 WAM — ...` is a sentence ABOUT a row, not a row, and
    # scripts/lib/quoted.py is how this project draws that line everywhere
    # else. Without it this check would count the apology for the old entry
    # as an eighteenth finding.
    try:
        text = quoted.strip_quoted(SECURITY.read_text(encoding="utf-8"))
    except OSError as e:
        print(f"  {YEL}could not read {SECURITY.name} ({e}) -- nothing was "
              f"checked{OFF}\n")
        return 2

    rows = []
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        who, when, finding, amt, paid = m.groups()
        if who.lower() in ("who", "---") or set(who) <= set("-: "):
            continue
        d, mon, y = when.split()
        rows.append((who, finding, amount(amt), paid,
                     "%d %s %s" % (int(d), MONTH.get(mon, mon), y)))

    # Entries are paragraphs that OPEN with the bolded amount.
    entries = []
    for para in re.split(r"\n\s*\n", text):
        m = ENTRY.match(para.strip())
        if m:
            entries.append((amount(m.group(1)), m.group(2).strip(),
                            "%d %s %s" % (int(m.group(3)), m.group(4),
                                          m.group(5))))

    if not rows:
        print(f"  {RED}FAIL{OFF}  the summary table is gone from SECURITY.md")
        print("          It is what a reporter reads to price their own "
              "finding.\n")
        return 1
    if not entries:
        print(f"  {YEL}no bounty entries were found -- nothing to compare{OFF}\n")
        return 2

    print(f"  {len(rows)} row(s) in the table, {len(entries)} entry(ies) below\n")

    bad = False

    # MULTISETS, NOT SUMS.
    #
    # 10,000 + 250 and a single 10,250 have the same total. Only the
    # multiset tells them apart, and telling them apart is the point.
    want = collections.Counter(r[2] for r in rows)
    have = collections.Counter(e[0] for e in entries)

    for amt in sorted(set(want) | set(have), reverse=True):
        if want[amt] == have[amt]:
            continue
        bad = True
        if want[amt] > have[amt]:
            print(f"  {RED}FAIL{OFF}  {amt:,} WAM appears {want[amt]} time(s) in "
                  f"the table and {have[amt]} below")
            print("          A row with no entry is a figure a reader cannot "
                  "check.")
        else:
            print(f"  {RED}FAIL{OFF}  {amt:,} WAM appears {have[amt]} time(s) "
                  f"below and {want[amt]} in the table")
            print("          An entry with no row is a finding the summary "
                  "hides, which")
            print("          is how the last drift happened: the prose said "
                  '"three people".')

    # THE ROW'S DATE AND ITS ENTRY'S DATE ARE THE SAME DATE.
    #
    # Each is paired with the entry at its amount whose description it most
    # resembles, which is how the column was filled in the first place. A
    # drift here means the table and the detail disagree about when somebody
    # reported, and the reporter is the one who would notice.
    pool = list(entries)
    for who, finding, amt, paid, when in rows:
        cands = [e for e in pool if e[0] == amt]
        if not cands:
            continue                      # already reported as a count drift
        best = max(cands, key=lambda e: difflib.SequenceMatcher(
            None, finding.lower(), e[1].lower()).ratio())
        pool.remove(best)
        if when != best[2]:
            bad = True
            print(f"  {RED}FAIL{OFF}  {who}: the table says reported {when}, "
                  f"its entry says {best[2]}")
            print("          One of the two is wrong about a date somebody "
                  "else remembers.")

    # THE SENTENCE AT THE HEAD OF EACH SECTION IS A CLAIM ABOUT ITS ROWS.
    for name, said_n, said_total, found in section_claims(text):
        real_total, real_n = sum(found), len(found)
        if said_n is None and said_total is None:
            bad = True
            print(f"  {RED}FAIL{OFF}  \"{name}\" opens with no count and no "
                  f"total, and holds {real_n} entry(ies)")
            print("          A section of money has to state what it comes to, "
                  "or nothing")
            print("          here can tell whether it is still true. It is "
                  f"{real_n} findings and "
                  f"{real_total:,} WAM.")
            continue
        if said_total is not None and said_total != real_total:
            bad = True
            print(f"  {RED}FAIL{OFF}  \"{name}\" says {said_total:,} WAM; its "
                  f"entries come to {real_total:,}")
            print("          A total in prose is a claim about the rows under "
                  "it. This one")
            print("          is the figure a reporter quotes back and the "
                  "founder pays from.")
        if said_n is not None and said_n != real_n:
            bad = True
            print(f"  {RED}FAIL{OFF}  \"{name}\" says {said_n} finding(s); "
                  f"{real_n} entry(ies) are in it")

    if len(rows) != len(entries):
        bad = True
        print(f"  {RED}FAIL{OFF}  {len(rows)} row(s) against {len(entries)} "
              f"entry(ies)")
        print("          One finding, one row, one entry. Two findings from "
              "one person")
        print("          are two of each, even when one transaction paid "
              "both.")

    if bad:
        print(f"\n  {RED}{BLD}the table and the entries do not describe the "
              f"same findings{OFF}\n")
        return 1

    print(f"  {GRN}ok{OFF}    every finding has one row and one entry, at the "
          f"same amount")
    print(f"\n{GRN}{BLD}  a reporter can price their own finding from this "
          f"page{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
