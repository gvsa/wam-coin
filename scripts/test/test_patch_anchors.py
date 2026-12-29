#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 test_patch_anchors.py -- every anchor still matches, exactly once
===============================================================================

     python3 scripts/test/test_patch_anchors.py

 WHY THIS EXISTS

 scripts/patch_upstream.py holds every change this project makes to Bitcoin
 Core as an anchored transformation: find this exact text, put that exact
 text in its place. The design is deliberate and docs/BUILD.md defends it --
 a diff tells you WHAT changed and never WHY -- but it has one failure mode,
 and the patcher itself can only find it at the worst moment:

     the anchor no longer matches, and nobody knows until a release build
     stops halfway through with "upstream has moved".

 `patch_upstream.py --check` exists, and it can only run against a tree that
 has NOT been patched yet. The tree a developer actually has is the patched
 one, where the check aborts on the first already-transformed anchor -- so
 in practice it is run by CI and by nobody else, and an anchor broken by a
 hand edit to the tree sits undetected.

 This reads the ORIGINAL text instead: the .wam-orig backup the patcher
 leaves beside every file it touches, or the file itself where no backup
 exists because nothing has edited it. So it works on a patched tree, which
 is the only tree anybody has.

 WHAT IT REQUIRES OF EVERY EDIT

   the anchor appears EXACTLY ONCE in the original      -- zero means it has
                                                           moved; two means
                                                           the patch could
                                                           land in the wrong
                                                           place
   the marker is ABSENT before the change is applied    -- otherwise the
                                                           patcher skips a
                                                           change that was
                                                           never made
   the marker is PRESENT after it is applied            -- otherwise the
                                                           patcher applies it
                                                           again every run

 The last two are what idempotency actually means, and nothing checked them
 before. They were written as prose in the Edit dataclass and believed.

 It applies each change's edits to a scratch copy in order, which is also
 the only way to catch an anchor that is unique in the original and stops
 being unique after an earlier edit in the same change -- which is a real
 shape: WAM-032 moves a declaration earlier in a function and then removes
 it from where it was, and the bare line matches twice in between.
===============================================================================
"""

from __future__ import annotations

import importlib.util
import os
import sys

RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TREE = os.environ.get("WAM_CORE_TREE", os.path.join(REPO, "build", "wam-core"))


def load_patcher():
    path = os.path.join(REPO, "scripts", "patch_upstream.py")
    spec = importlib.util.spec_from_file_location("wam_patch_upstream", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wam_patch_upstream"] = mod      # @dataclass needs this
    spec.loader.exec_module(mod)
    return mod


def original(rel: str) -> str | None:
    """Upstream's text: the .wam-orig backup, or the file if we never wrote it."""
    backup = os.path.join(TREE, rel + ".wam-orig")
    path = backup if os.path.exists(backup) else os.path.join(TREE, rel)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def main() -> int:
    if not os.path.isdir(os.path.join(TREE, "src")):
        print(f"\n  {YEL}!!{OFF}    no upstream tree at {TREE}, so no anchor was "
              f"checked.\n        run scripts/fetch-upstream.sh first. This is "
              f"NOT a pass.\n")
        return 2

    pu = load_patcher()
    print(f"\n{BLD}every anchor in patch_upstream.py, against upstream's own text{OFF}\n")

    problems: list[str] = []
    missing_files: list[str] = []
    edits = 0

    # ONE SCRATCH TREE FOR ALL OF THEM, IN ORDER -- BECAUSE THAT IS THE TRUTH.
    #
    # The first version of this file gave every change its own fresh copy of
    # upstream, and cried on eight edits in a change set that is fine. Two
    # reasons, and both are facts about the patcher rather than about the
    # changes:
    #
    #   The patcher applies every change to the SAME tree, in order, so a
    #   later change may anchor on text an earlier one introduced. WAM-013
    #   anchors on the RandomX seed lookup that WAM-010 inserts; against a
    #   fresh copy of upstream it matches zero times and looks broken.
    #
    #   Half the edits in this repository are insert_after/insert_text, not
    #   anchor/replacement -- every "include the WAM headers" edit is one.
    #   Skipping them and then asking whether their marker landed asks
    #   whether a change nobody applied took effect.
    #
    # A guard that cries on a healthy system is one its owner switches off
    # within the week. This one got to cry once, here, before it was
    # registered anywhere.
    scratch: dict[str, str] = {}

    for change in pu.build_changes():
        rows: list[tuple[bool, str]] = []

        for edit in change.edits:
            if edit.file not in scratch:
                text = original(edit.file)
                if text is None:
                    if edit.required:
                        missing_files.append(f"{change.id}: {edit.file} is not in the tree")
                        rows.append((False, f"{edit.file} is not in the tree"))
                    continue
                scratch[edit.file] = text
            text = scratch[edit.file]

            # THE PATCHER SKIPS AN EDIT WHOSE MARKER IT ALREADY SEES.
            #
            # That is correct for a second run and catastrophic for a first
            # one, and the two are indistinguishable from inside the
            # patcher. Starting from upstream's own text and applying in
            # order, as this does, every marker MUST still be absent when
            # its edit comes up. If it is not, the edit will be skipped and
            # the change will be half applied, silently.
            #
            # This exact thing cost a build on 2026-11-29: WAM-034's fifth
            # region was given a marker that a stripped context line also
            # matched, so the patcher skipped it, the witness branch never
            # became an if/else, and interpreter.cpp came back with
            # "redeclaration of 'HashWriter ss'". The first version of this
            # file mirrored the patcher's skip exactly -- and said nothing.
            # Mirroring a silence is not checking it.
            if edit.marker and edit.marker in text:
                problems.append(
                    f"{change.id} / {edit.file}: its marker is ALREADY in the "
                    f"text before this edit runs, so the patcher will skip it "
                    f"and it will never be applied -- {edit.description}")
                rows.append((False, f"{edit.file}  marker present too early"))
                continue

            if edit.anchor is not None and edit.replacement is not None:
                needle, produce = edit.anchor, edit.replacement
            elif edit.insert_after is not None and edit.insert_text is not None:
                needle, produce = edit.insert_after, edit.insert_after + edit.insert_text
            else:
                problems.append(f"{change.id} / {edit.file}: the edit is "
                                f"malformed -- {edit.description}")
                rows.append((False, f"{edit.file}  malformed edit"))
                continue

            edits += 1
            count = text.count(needle)
            if count != 1:
                problems.append(
                    f"{change.id} / {edit.file}: its text matches {count} "
                    f"time(s), must be exactly 1 -- {edit.description}")
                rows.append((False, f"{edit.file}  matches x{count}"))
                continue

            out = text.replace(needle, produce, 1)
            if out == text:
                problems.append(f"{change.id} / {edit.file}: the transformation "
                                f"changes nothing -- {edit.description}")
                rows.append((False, f"{edit.file}  no-op transformation"))
                continue
            scratch[edit.file] = out

            if edit.marker and edit.marker not in out:
                problems.append(
                    f"{change.id} / {edit.file}: after the edit is applied its "
                    f"marker is STILL absent, so the patcher will apply it "
                    f"again on every run -- {edit.description}")
                rows.append((False, f"{edit.file}  marker does not land"))
                continue

            rows.append((True, f"{edit.file}  {edit.description}"))

        bad = sum(1 for ok, _ in rows if not ok)
        colour = GRN if bad == 0 else RED
        print(f"  {colour}{change.id}{OFF}  {change.title}")
        for ok, line in rows:
            if not ok:
                print(f"        {RED}FAIL{OFF}  {line}")

    print()
    for m in missing_files:
        print(f"  {YEL}??{OFF}    {m}")
    if problems:
        print(f"\n  {RED}{BLD}{len(problems)} broken anchor(s) out of {edits}{OFF}")
        for p in problems:
            print(f"    - {p}")
        print()
        return 1

    print(f"  {GRN}{BLD}all {edits} anchors match exactly once, and every marker "
          f"lands{OFF}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
