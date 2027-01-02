#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
test_published_durations.py -- a number of blocks and the time beside it

    python3 scripts/test/test_published_durations.py

check_published_counts.py reads every published page for a number of blocks
with a length of time beside it, and works the time out again. It used to look
for one spelling, "halving ... ~9.5 months", and the guide for beginners said
"Halves every | 200,000 blocks -- roughly 15 months" for four months, in two
languages, past a check that was there to catch it.

So the question here is how people write such a sentence, and not what one
page says today. Exit 0 when every one is judged as it should be, 1 if not.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_published_counts as counts  # noqa: E402

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

A_BLOCK = 120 * 24 / 23        # seconds; what the chain settles at

WRONG = [
    "| Halves every | 200,000 blocks — roughly 15 months |",
    "| يُنصَّف كل | 200,000 كتلة — نحو خمسة عشر شهراً |",
    "| Halving interval | 200,000 blocks (~9.1 months) |",
    "Halves every 200,000 blocks, which is about fifteen months.",
    "The reward halves after 200,000 blocks: 15 months.",
    "**Epoch length: 2,048 blocks** (~2.8 days).",
    "**Lag: 64 blocks** (~2.1 hours).",
    "**At least 1,000 blocks of burial** — about 33 hours",
    "<td>256 blocks (~8 hours)</td>",
    "Emission ends at height 6,600,000 (~25.1 years).",
    "Coins move after 100 blocks, two hours at most.",
    "ينتهي الصرف عند الارتفاع 6,600,000 (نحو 25 سنة)",
    "٢٠٠٬٠٠٠ كتلة، أي نحو ١٥ شهراً",
    "تُقفل 100 كتلة، أي ساعتين",
    "about fifteen months (200,000 blocks)",
    "The treasury ends at block 400,000 — roughly **18 months**",
    "تتوقف تلقائياً عند السجلّ رقم 400,000 — أي بعد نحو **18 شهراً**",
]

RIGHT = [
    "| Halving interval | 200,000 blocks (~9.5 months) |",
    "| Halves every | 200,000 blocks — about nine and a half months |",
    "| Halves every | 200,000 blocks — roughly 10 months |",
    "| يُنصَّف كل | 200,000 كتلة — نحو تسعة أشهر ونصف |",
    "| يُنصَّف كل | 200,000 كتلة — نحو عشرة أشهر |",
    "**Epoch length: 2,048 blocks** (~3.0 days).",
    "**Lag: 64 blocks** (~2.2 hours).",
    "**At least 1,000 blocks of burial** — about 35 hours",
    "Coins from a block cannot be spent for 100 blocks, about three hours.",
    "Coins from a block cannot be spent for 100 blocks, about 3½ hours.",
    "العائد يصير قابلاً للإنفاق بعد 100 كتلة — نحو ثلاث ساعات ونصف",
    "Emission ends at height 6,600,000 (~26.2 years).",
    "over the last 720 blocks, about a day",
    # A time that belongs to something else, and a count with no time at all.
    "Every 200,000 blocks the reward halves. The founder waits four years.",
    "It keeps 120 blocks; a share is forgotten after 2 hours",
    "22,000,000 cap, 200,000-block halving, 2-minute blocks",
    "100 blocks deep and 6 confirmations",
    "والتنصيف كل 200,000 كتلة، والكتلة كل دقيقتين",
    "halving every 200,000 blocks, one block every two minutes",
    "The chain made 900 blocks in 79 hours that week.",
    "back on the floor -- 9 blocks, 79 minutes, unattended",
    "We said 720 blocks a day, maturity in 3.3 hours, and both were wrong",
]

# A sentence that goes on after the end of its line: (the line, the next one).
BROKEN = [
    ("the treasury is paid for the first 400,000 blocks, which is about",
     "eighteen months, and then it ends", True),
    ("the treasury is paid for the first 400,000 blocks, which is about",
     "nineteen months, and then it ends", False),
    ("| launch | 1,800 WAM a day -- 2.5 per block, 720 blocks |",
     "| within 30 days of launch | the keys are made |", False),
    ("nothing here is about a time at all",
     "200,000 blocks (~15 months) is judged with its own line", False),
]

# The same claim said the other way round: how many blocks an hour, a day or a
# week. (the sentence, should it be refused)
RATES = [
    ("Miners take 47.5 WAM a block and the chain makes thirty blocks an hour, so", True),
    ("a chain that adds 720 blocks a day", True),
    ("about 5,040 blocks per week", True),
    ("نحو 720 كتلة في اليوم", True),
    ("ثلاثون كتلة كل ساعة", True),
    ("the chain makes about twenty-nine blocks an hour, so", False),
    ("| Blocks | about 690 blocks a day |", False),
    ("about 700 blocks a day", False),
    ("نحو 690 كتلة في اليوم", False),
    ("This paper said 9.1 months, 720 blocks a day, and both were wrong", False),
    ("over the last 720 blocks, about a day", False),
    ("one block an hour, late at night", False),
]


def main():
    bad = 0
    for text, want in [(t, True) for t in WRONG] + [(t, False) for t in RIGHT]:
        found = list(counts.wrong_durations(text, A_BLOCK))
        if bool(found) == want:
            print(f"  ok    {'refused' if want else 'let be '}  {text}")
        else:
            bad += 1
            print(f"  FAIL  should be {'refused' if want else 'let be'}: {text}"
                  + (f"\n          {found}" if found else ""))
    for line, after, want in BROKEN:
        found = list(counts.wrong_durations(line, A_BLOCK, after))
        if bool(found) == want:
            print(f"  ok    {'refused' if want else 'let be '}  {line} / {after}")
        else:
            bad += 1
            print(f"  FAIL  should be {'refused' if want else 'let be'}: "
                  f"{line} / {after}")
    for text, want in RATES:
        found = list(counts.wrong_rates(text, A_BLOCK))
        if bool(found) == want:
            print(f"  ok    {'refused' if want else 'let be '}  {text}")
        else:
            bad += 1
            print(f"  FAIL  should be {'refused' if want else 'let be'}: {text}")
    print(f"\n  {len(WRONG) + len(RIGHT) + len(BROKEN) + len(RATES)} sentences, "
          f"{bad} judged wrongly\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
