#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""
===============================================================================
 check_published_claims.py -- does what we TELL people match what the chain does
===============================================================================

     python3 scripts/check_published_claims.py

 WHY THIS EXISTS

 On 1 September 2026 the founder read the whitepaper on his telephone and
 found a table saying the first founder tranche unlocks on launch day. It
 does not. Every tranche has been locked since the decision to remove the
 liquid one, and consensus enforces it. The same file said the right thing in
 its prose on line 132 and the wrong thing in its table on line 268.

 The sweep had just reported 28 checks passed, including one called "vesting
 tables agree". That check compares three MACHINE-READABLE copies -- the C++
 header, the Python genesis miner, the explorer's JS constants -- and they did
 agree. It reads no document a human reads. Neither did anything else here.

 So every check in this project compared code to code, and nothing compared
 the published claim to the enforced rule. That is not one stale table. It is
 a whole class of error with no detector, and the founder was right to say so
 before being shown a second example.

 WHAT THIS DOES

 wam-params.h is the authority -- it is what the network enforces. For each
 constant below, this finds every place a published document states a value
 for it, and fails on any that disagrees.

 It cannot read prose. "four of which are locked" is a sentence, not a number,
 and a regular expression that tried to understand it would give false comfort
 -- so the sentences that state a rule are listed explicitly as FORBIDDEN
 phrases, and each is tied to the constant that makes it false.
===============================================================================
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys

import pathlib as _pathlib
import sys as _sys
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent / "lib"))
import quoted  # noqa: E402

def _read(p, **kw):
    """Read a file with the author's quotations blanked.

    Line numbers survive the blanking, so anything this check reports still
    points where it says. See scripts/lib/quoted.py: a check that matches text
    cannot tell use from mention, and four checks here were fired by text that
    merely mentioned what they look for, within one day.
    """
    kw.setdefault("encoding", "utf-8")
    kw.setdefault("errors", "replace")
    return quoted.strip_quoted(_pathlib.Path(p).read_text(**kw))


def _flat(line):
    """One line, with the markup between its words taken out.

    Every pattern in section 4 was written against a sentence, because a
    sentence is what had broken the rule when they were written. On
    2026-11-07 they were measured against the shapes a pool operator writes
    instead, and they answered no to all of them:

        | **fee**  | 0%, set via pool/config.json |         MISSED
        | wampool.vslabs.co.in:3333 | 3334 | PROP | 0% |    MISSED
        the pool fee is 1%                                  CAUGHT

    A pipe between the name and the number was the whole difference, and a
    pull request that adds a pool to a list is exactly where a table arrives.
    So the markup goes before the match: a row reads as the claim it makes.

    This can only make a pattern match text it was already meant to match --
    it adds no new meaning, it removes a wall. The same for `**fee**`, which
    is not `fee` to a regular expression, and for <td>, which is how the same
    table reaches the generated page.
    """
    return re.sub(r"[|*_`>]+", " ", re.sub(r"<[^>]+>", " ", line))


# ---------------------------------------------------------------------------
#  READING BY THE SENTENCE, BECAUSE A CLAIM DOES NOT STOP AT A LINE BREAK
# ---------------------------------------------------------------------------
#
#  Sections 1 to 5 read one line at a time, and that is right for a number
#  standing next to its label. It is wrong for a sentence, because prose in
#  this repository wraps at about ninety-five characters and a claim lands on
#  whichever side of the wrap it happens to land on.
#
#  Measured, 2026-12-09. The false sentence in the whitepaper reads:
#
#      ... across the five vesting tranches          <- line 457
#      described in 3.5 -- one liquid, four time-locked.   <- line 458
#
#  The subject is on one line and the claim about it is on the next, so a
#  line-at-a-time check that asks "does this line mention tranches, and does
#  it also state a count" answers no twice and passes. The same paragraph in
#  the generated page is a single <p> on one line, so the identical falsehood
#  would have been caught there and missed in the source a developer edits --
#  which is the worse of the two places to be blind.
#
#  _paragraphs is the coarser unit, and section 7 needs it: a claim can open
#  with its subject and finish with a pronoun, in two sentences.


def _blocks(text):
    """Paragraphs, with the line each one starts on.

    A blank line ends a paragraph. So does a table row, a list item, a heading
    or an HTML tag at the start of a line: a markdown table has no blank lines
    inside it, and without this the whole table reads as one block in which
    every word stands beside every other. That is not a theory -- it put
    "treasury" next to "premine" across eleven unrelated rows of PROGRESS.md
    and reported a claim nobody had made.
    """
    out, buf = [], []            # buf: [(line number, that line's text), ...]

    def close():
        if buf:
            out.append(buf[:])
        buf.clear()

    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip() or re.match(r"\s*(?:[|#]|[-*+]\s|<)", line):
            close()
            if not line.strip():
                continue
        buf.append((i, _flat(line).strip()))
    close()
    return out


def _rows(text):
    """(line, text) -- a generated page read the way its source reads.

    Sections 1 to 5 ask whether two things stand on the same line. In a
    markdown table every row IS a line, so "Launch date | 2026-09-15" and the
    tranche rows are separate and nothing pairs them. build_pages.py renders
    that whole table into a single <table>...</table> on one line, so every
    cell in it stands beside every other, and section 1 read the launch date
    out of one row and the word "unlock" out of another and reported that a
    tranche unlocks on launch day. Nothing in the whitepaper says that.

    Found on 2026-12-09, the hour site/**/*.html first entered the glob above.
    So a block element ends a row here, exactly as a newline does in the
    source. The line number is the real one: the pieces all came from it.
    """
    for i, line in enumerate(text.splitlines(), 1):
        if "<" in line:
            for piece in re.split(r"</(?:tr|p|li|h[1-6]|div|td|th)>|<br\s*/?>",
                                  line):
                if piece.strip():
                    yield i, piece
        else:
            yield i, line


def _joined(block):
    """A block as one string, and the line every character of it came from."""
    text, where = "", []
    for ln, piece in block:
        if text:
            text, where = text + " ", where + [ln]
        text, where = text + piece, where + [ln] * len(piece)
    return text, where


def _paragraphs(text):
    """(line, paragraph) -- the line is where the paragraph starts."""
    return [(b[0][0], _joined(b)[0]) for b in _blocks(text)]


def _sentences(text):
    """(line, sentence) -- the line is where that SENTENCE starts, not where
    its paragraph did. A check that reports a line a reader then cannot find
    the finding on teaches them to stop trusting the line number."""
    out = []
    for block in _blocks(text):
        joined, where = _joined(block)
        pos = 0
        for part in re.split(r"(?<=[.!?])\s+", joined):
            if part.strip():
                out.append((where[min(pos, len(where) - 1)], part))
            pos += len(part) + 1
    return out


ROOT = pathlib.Path(__file__).resolve().parent.parent
HDR = ROOT / "src" / "wam" / "wam-params.h"

RED = "\033[31m"; GRN = "\033[32m"; YEL = "\033[33m"; BLD = "\033[1m"; OFF = "\033[0m"

# Everything a stranger can read. Build output and dependencies are excluded:
# they are copies of a moment, not claims we are making now.
PUBLISHED = [
    # CONTRIBUTING.md was missing from this list until 6 September 2026. It is
    # on GitHub, it is the first thing a would-be contributor opens, and it
    # states the founder allocation -- so it is exactly the kind of document
    # this checks, and it was the only published one it did not read. Found
    # while removing audit_repo.sh's guess at the same claim: that guess was
    # covering this file, badly, and taking it away exposed the gap.
    "CONTRIBUTING.md",
    "README.md", "WHITEPAPER.md", "SECURITY.md", "PROGRESS.md",
    "docs/*.md", "posts/*.txt", "integration/*/PR.md",
    # "site/*.html" was the entry here, and it reaches exactly one file --
    # site/index.html. Every page a reader actually opens is a directory below
    # it: site/whitepaper/, site/start/, site/mine/, site/security/, site/pool/,
    # site/build/, site/rehearsals/, site/start-ar/. Eight published pages,
    # including the whitepaper this check exists to read, were never scanned.
    #
    # The proof that nobody knew is in this file: SETTINGS_EXEMPT below names
    # "site/pool/index.html" so that the pool's own page may state its fee.
    # That exemption has never excused anything, because the glob never reached
    # the file it names. An exemption for a file you do not read is a note
    # about what its author believed, not about what ran.
    "site/**/*.html", "explorer/web/index.html", "out/*.html",
]

EXCLUDE_DIRS = ("build/", "node_modules/", ".git/", "depends/", "src/")


def authority() -> dict:
    """Read the constants the network actually enforces."""
    text = _read(HDR)

    def const(name, cast=int):
        m = re.search(rf"{name}\s*=\s*([^;]+);", text)
        if not m:
            return None
        raw = m.group(1).replace("'", "").strip()
        mul = re.match(r"([\d]+)\s*\*\s*WAM_COIN", raw)
        if mul:
            return cast(mul.group(1))
        m2 = re.match(r"(0x[0-9A-Fa-f]+|\d+)", raw)
        return cast(m2.group(1), 0) if (m2 and m2.group(1).startswith("0x")) \
            else (cast(m2.group(1)) if m2 else None)

    m = re.search(r"WAM_PREMINE_UNLOCK_TIMES\[[^\]]*\]\s*=\s*\{(.*?)\}", text, re.S)
    unlocks = [int(v) for v in re.findall(r"\b\d{9,}\b", m.group(1))] if m else []

    return {
        "max_money":      const("WAM_MAX_MONEY"),
        "premine":        const("WAM_GENESIS_PREMINE"),
        "mining":         const("WAM_MINING_ALLOCATION"),
        "subsidy":        const("WAM_INITIAL_BLOCK_SUBSIDY"),
        "halving":        const("WAM_SUBSIDY_HALVING_INTERVAL"),
        "devfee_pct":     const("WAM_DEVFEE_PERCENT"),
        "devfee_last":    const("WAM_DEVFEE_LAST_HEIGHT"),
        "spacing":        const("WAM_POW_TARGET_SPACING"),
        "maturity":       const("WAM_COINBASE_MATURITY"),
        "epoch":          const("WAM_RANDOMX_EPOCH_BLOCKS"),
        "epoch_lag":      const("WAM_RANDOMX_EPOCH_LAG"),
        "tranches":       const("WAM_PREMINE_TRANCHES"),
        "tranche_amount": const("WAM_PREMINE_TRANCHE_AMOUNT"),
        "p2p_main":       const("WAM_MAINNET_P2P_PORT"),
        "rpc_main":       const("WAM_MAINNET_RPC_PORT"),
        "p2p_test":       const("WAM_TESTNET_P2P_PORT"),
        "unlocks":        unlocks,
    }


def files():
    seen = []
    for pat in PUBLISHED:
        for p in sorted(ROOT.glob(pat)):
            rel = p.relative_to(ROOT).as_posix()
            if any(rel.startswith(d) for d in EXCLUDE_DIRS):
                continue
            if p.is_file() and rel not in seen:
                seen.append(rel)
    return seen


def public(rel: str) -> bool:
    """Is this file actually on GitHub, or only on this machine?

    The legal review briefs are gitignored -- they are drafts for a lawyer,
    not publications. A wrong table in one of them is worth fixing and worth
    saying, but it is not the same event as a wrong table in the whitepaper,
    and reporting them identically overstates by three. Ask git rather than
    the filesystem: `git check-ignore` gives the same answer on every
    checkout, which is the mistake audit_repo.sh made in August by asking
    whether the file happened to exist here.
    """
    import subprocess
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", rel],
                           capture_output=True, timeout=15)
        return r.returncode != 0
    except Exception:
        return True          # if git cannot say, assume the worse case


def main() -> int:
    a = authority()
    fails, warns = [], []

    def bad(m): fails.append(m)
    def warn(m): warns.append(m)

    # ---- 1. dates that are stated but not enforced -------------------------
    #
    # The exact failure the founder found. Any yyyy-09-15 written next to a
    # tranche must be one the header actually locks to.
    import datetime
    enforced = {datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d")
                for t in a["unlocks"]}
    launch_day = "2026-09-15"

    for rel in files():
        text = _read(ROOT / rel)
        for i, line in _rows(text):
            # A line that talks about a tranche, an unlock or 400,000 coins and
            # also carries a date.
            if not re.search(r"400[,']?000|tranche|unlock|شريحة|يفتح", line, re.I):
                continue
            for d in re.findall(r"\b(20\d\d-\d\d-\d\d)\b", line):
                if d in enforced:
                    continue
                if d == launch_day:
                    bad(f"{rel}:{i} says a tranche unlocks on LAUNCH DAY "
                        f"({launch_day}). Consensus locks every tranche; the "
                        f"earliest is {sorted(enforced)[0]}.")
                else:
                    bad(f"{rel}:{i} states an unlock date {d} that consensus "
                        f"does not enforce. Enforced: {', '.join(sorted(enforced))}")

    # ---- 2. sentences that state a rule the code contradicts ---------------
    #
    # Prose cannot be parsed, so the sentences that make a factual claim are
    # named. Each is here because it was true once.
    # wam:quote-begin
    FORBIDDEN = [
        (r"four of which are locked",
         "every tranche is locked; none is liquid at launch"),
        (r"\bfour\b[^.\n]{0,40}\blocked behind\b",
         "every tranche is locked; none is liquid at launch"),
        (r"أربع(ة)? منها مقفول",
         "الخمس كلّها مقفولة"),
        (r"first tranche[^.\n]{0,60}(liquid|spendable|available)[^.\n]{0,30}launch",
         "no tranche is spendable at launch"),
    ]
    # wam:quote-end
    for rel in files():
        text = _read(ROOT / rel)
        for i, line in _rows(text):
            for pat, truth in FORBIDDEN:
                if re.search(pat, line, re.I):
                    bad(f"{rel}:{i} claims something consensus denies -- {truth}")

    # ---- 3. numbers that must match the header exactly ---------------------
    # ---- 3. numbers stated as facts, checked against the header ------------
    #
    # These patterns match the CLAIM, and capture whatever number the document
    # put there. The first version matched the correct value instead -- it
    # searched for "22,000,000" -- so a whitepaper saying the cap was 23,000,000
    # simply did not match anything and passed in silence. A check built that
    # way can only ever confirm what is right; it cannot contradict what is
    # wrong, which is the only job it has. Proved by editing the cap and
    # watching it say ok.
    #
    # "halving in 196,086 blocks" is a countdown, not the interval, so the
    # halving patterns only match a value stated AS the interval. A warning
    # that is permanently wrong teaches a reader to skip warnings.
    CLAIMS = [
        (r"(?:hard|maximum|max)\s+(?:supply\s+)?(?:ceiling\s+|cap\s+)?"
         r"(?:of\s+)?\*{0,2}([\d,']{6,12})\*{0,2}",   a["max_money"], "supply cap"),
        (r"([\d,']{6,12})\s*WAM\**\s*\|?\s*(?:hard[- ])?cap",  a["max_money"], "supply cap"),
        (r"maximum supply[^|\n]*\|\s*\*{0,2}([\d,']{6,12})",   a["max_money"], "supply cap"),
        # Tight, because loose does not work here. "2,000,000 premine +
        # 20,000,000 mined = 22,000,000" is a correct sentence, and a pattern
        # that took the first number within forty characters of the word read
        # the 20,000,000 out of it and called the whitepaper wrong. A check
        # that cries about correct prose gets switched off, and then the one
        # real finding arrives inside noise nobody reads.
        (r"([\d,']{7,12})\s*(?:WAM\s+)?(?:premine|founder reserve)\b", a["premine"], "premine"),
        (r"(?:premine|founder reserve)\s*(?:of|is|:|\|)\s*\*{0,2}([\d,']{7,12})",
         a["premine"], "premine"),
        (r"\bevery\s+([\d,']{6,9})\s+blocks\b",           a["halving"], "halving interval"),
        (r"halving interval[^\d\n]{0,20}([\d,']{6,9})",   a["halving"], "halving interval"),
        (r"(?:expires?|ends?)\s+at\s+(?:block\s+|height\s+)([\d,']{6,9})",
         a["devfee_last"], "treasury end height"),
        # Two forms, because most of these facts live in a markdown table and
        # the value sits on the far side of a pipe. The prose-only pattern
        # excluded "|" to stop it running into the next cell, and so could
        # never match "| Block time | 120 seconds |" -- the exact row a reader
        # looks at. Caught by deliberately writing 60 seconds and watching the
        # check say ok.
        (r"block time[^|\n]{0,20}?([\d,']{2,4})\s*(?:s\b|second)", a["spacing"], "block time"),
        (r"block time\s*\|\s*\*{0,2}([\d,']{2,4})\s*(?:s\b|second)", a["spacing"], "block time"),
        (r"(?:initial )?(?:block )?subsidy\s*\|\s*\*{0,2}([\d,']{1,4})\s*WAM",
         a["subsidy"], "initial subsidy"),
        (r"halving\s*\|\s*\*{0,2}every\s+([\d,']{6,9})", a["halving"], "halving interval"),
        (r"coinbase maturity[^\d\n]{0,20}([\d,']{2,4})", a["maturity"], "coinbase maturity"),
        (r"([\d,']{2,4})[- ]block coinbase maturity",    a["maturity"], "coinbase maturity"),
        (r"tranche[^|\n]{0,20}?([\d,']{6,8})\s*WAM",     a["tranche_amount"], "tranche amount"),
    ]
    for rel in files():
        text = _read(ROOT / rel)
        for i, line in _rows(text):
            for pat, want, label in CLAIMS:
                if want is None:
                    continue
                for m in re.finditer(pat, line, re.I):
                    try:
                        got = int(re.sub(r"[,']", "", m.group(1)))
                    except (ValueError, IndexError):
                        continue
                    if got != want:
                        bad(f"{rel}:{i} states the {label} as {got:,}; the "
                            f"network enforces {want:,}")

    # ---- 4. settings stated as though they were rules ----------------------
    #
    # Sections 1-3 all ask the same question: does the published number match
    # the enforced one? That question has no answer for a number nothing
    # enforces. The pool's operator fee, its payout threshold, its payment
    # interval and its PPLNS window are SETTINGS -- an operator turns them with
    # an edit and a restart, and no consensus rule objects. So there is no
    # authority to compare them against, and a check built on comparison is
    # blind to them by construction.
    #
    # It stayed blind. pool/config.mainnet.json said the fee was 0% with a
    # paragraph beside it explaining why, MINE.md and the website said 1%, and
    # the pool charged 1% on every block it found. Two published values, one of
    # them false, for several weeks, found in October only because somebody
    # read the config file for an unrelated reason.
    #
    # The founder's rule, 2026-10-29: a variable does not go on a page that
    # cannot date itself. Consensus rules belong in the repository and on the
    # website, because they are the only thing we can promise. A setting
    # belongs in the running system that owns it -- the pool publishes its own
    # fee, threshold, interval and window in its header, its reward split and
    # /api/stats -- and any change to one is announced in a dated post that a
    # later post supersedes. A reader meeting an old post can see it is old. A
    # reader meeting a website cannot.
    #
    # So this check is not "is the number right". It is "is the number here at
    # all", and the answer must be no.
    #
    # docs/POOL_OPERATOR.md and the page built from it are exempt, and only
    # them: that document exists to teach somebody to run THEIR OWN pool, so
    # the knobs and their defaults are its subject matter rather than a claim
    # about ours.
    SETTINGS_EXEMPT = ("docs/POOL_OPERATOR.md", "site/pool/index.html")
    # wam:quote-begin
    SETTINGS = [
        (r"(?:operator|pool)[’']?s?\s+fee[^.\n]{0,40}?(\d+(?:\.\d+)?)\s*%",
         "operator fee"),
        (r"(\d+(?:\.\d+)?)\s*%\s+(?:operator|pool)\s+fee", "operator fee"),
        (r"(?:pays? out at|payout threshold(?:\s+of)?|minimum payout(?:\s+of)?)"
         r"[^.\n]{0,20}?([\d.,]+)\s*WAM", "payout threshold"),
        (r"payment round every[^.\n]{0,12}?([\d,]+)\s*(?:minute|min\b)",
         "payment interval"),
        (r"PPLNS window[^.\n]{0,40}?(\d+)\s*(?:×|x)\s*network", "PPLNS window"),
    ]
    # wam:quote-end
    for rel in files():
        if rel in SETTINGS_EXEMPT:
            continue
        text = _read(ROOT / rel)
        for i, line in _rows(text):
            line = _flat(line)
            for pat, label in SETTINGS:
                m = re.search(pat, line, re.I)
                if m:
                    bad(f"{rel}:{i} states the {label} as {m.group(1)}. That is "
                        f"a pool setting, not a consensus rule -- nothing here "
                        f"keeps it true. It belongs on the pool's own page and "
                        f"in a dated post, not in a document.")

    # ---- 5. a number standing beside a pool, in the list of pools ----------
    #
    # Section 4 asks whether a sentence states a setting. This asks it the
    # other way round, because the list is where a setting belonging to
    # SOMEBODY ELSE'S pool arrives: is a number standing next to a pool?
    #
    # On 2026-11-06 an operator was invited, in a comment on his own pull
    # request, to send his fee and his reward scheme for this list. The
    # invitation contradicted this page in two places and section 4's rule,
    # and section 4 would not have caught the result: his table puts the name
    # in one cell and the number in the next, and every pattern there wanted
    # them in one sentence. _flat() closes most of that gap. This closes the
    # rest, for the one block where a third party's terms would land.
    #
    # Scoped to "Which pool" and no wider, deliberately. That section itself
    # says "taken after the chain's 5% treasury output", and "fee" beside a
    # percentage is the whitepaper's entire subject -- the consensus 5% is
    # written that way more than a dozen times there. A check that reddens the
    # whitepaper is a check people learn to scroll past.
    #
    # Matched on the relation, not the spelling: a percentage or a WAM amount
    # is refused on a line that names a stratum endpoint, and on a line
    # carrying the vocabulary of a payout policy. Neither has to guess how an
    # operator words it, which is the failure this is here to end.
    WHICH_POOL = [
        ("docs/MINE.md", re.compile(r"^##\s+Which pool\s*$", re.M),
         re.compile(r"^##\s", re.M)),
        ("site/mine/index.html",
         re.compile(r"<h2[^>]*\bid=\"which-pool\"", re.I),
         re.compile(r"<h2[\s>]", re.I)),
    ]
    A_NUMBER = [(re.compile(r"\d+(?:\.\d+)?\s*%"), "a percentage"),
                (re.compile(r"\b\d[\d.,]*\s*WAM\b", re.I), "a WAM amount")]
    NAMES_A_POOL = re.compile(r"\b[a-z0-9][a-z0-9.-]*\.[a-z]{2,}:\d{4,5}\b",
                              re.I)
    PAYOUT_WORDS = re.compile(
        r"\b(fee|payout|threshold|minimum|scheme|PPLNS|PROP|SOLO)\b", re.I)

    # WE DO NOT STATE ANOTHER OPERATOR'S NUMBERS. HE STATES HIS OWN.
    #
    # That is the rule, and the rule has always had two halves. The half this
    # check knew was the first: a fee or a payout rule written by US beside
    # somebody else's address is a promise we cannot keep, because it is his
    # to change and ours to go stale. The half it did not know is that a line
    # the operator wrote HIMSELF, and sent as a merge request under his own
    # name, is not us speaking about him at all. It is his statement, carried
    # here. If he changes his fee he opens another request, exactly as he
    # opened the first.
    #
    # The repository already records which of the two a line is, and it does
    # not depend on anybody remembering: git blame names the author. A line
    # authored by this project is held to the rule. A line authored by
    # anybody else is his own, and is left alone.
    #
    # This was a red gate on 13 November 2026 over the VSLabs row in
    # docs/MINE.md, submitted by its operator with his fee in it. I asked
    # which way to resolve it; I had been told twice already and asked a
    # third time. The answer was never a judgement call -- it was this
    # distinction, which nothing had been taught to make.
    # ONE ADDRESS WAS NEVER ENOUGH, AND ON 2026-12-07 IT STOPPED BEING TRUE.
    #
    # This was a single address, and the question it answers is "did we write
    # this line, or did an operator write it about himself". Getting that
    # backwards is silent in the dangerous direction: a line of OURS whose
    # author is not recognised is read as somebody else's statement and
    # LEFT ALONE, so the rule simply stops being applied to our own text.
    #
    # The project has had four author identities, not one, because three
    # GitHub accounts have been BANNED and each ban moved the address commits
    # were authored with. None of the three was lost or abandoned: the
    # addresses are all still ours and still read. It is the accounts that
    # were taken, which is why the addresses cannot simply be reused -- a
    # banned account still holds its verified email, so GitHub will not let a
    # live account claim it back.
    #
    # 561 commits in this history are wam.coin.official@proton.me and 297 are
    # wamcoin.core@gmail.com, so this constant was already wrong about the
    # majority of the repository before it was changed again: every line last
    # written under an older identity was escaping the rule.
    #
    # It is a set now, it keeps every identity this project has ever used,
    # and nothing is ever removed from it -- a retired address still authored
    # the lines it authored, and git blame will keep naming it for ever.
    PROJECT_AUTHORS = {
        "wamcoin@proton.me",            # wamcore-dev, live, from 7 Dec 2026
        "wamcoin.core@gmail.com",       # wamcoin-core-dev, banned 29 Oct 2026
        "wam.coin.official@proton.me",  # wam-coin-official, banned
        "wamcoin.core@proton.me",       # wamcoin-core, banned
    }

    # A GENERATED PAGE HAS NO AUTHOR OF ITS OWN.
    #
    # site/mine/index.html is written by scripts/build_pages.py out of
    # docs/MINE.md, so every line in it is authored by whoever ran the
    # generator -- us, always. Blaming it would hold the operator's own row
    # against us the moment it is committed, and would have passed it a
    # moment earlier while it was still uncommitted, which is two wrong
    # answers from one question. The authority for a generated line is the
    # line it was generated from.
    GENERATED_FROM = {"site/mine/index.html": "docs/MINE.md"}
    operator_stated = {}        # (endpoint, number) -> author, from the sources

    def author_of(rel, lineno):
        """The email that last wrote this line, or None if it cannot be read.

        None is not an answer. A release tarball has no git history, a line
        that is not committed yet has no author, and a check that cannot
        tell whose line it is must say what it saw rather than wave it
        through.
        """
        try:
            out = subprocess.run(
                ["git", "blame", "-L", f"{lineno},{lineno}", "--porcelain",
                 "--", rel],
                cwd=ROOT, capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        if out.returncode != 0:
            return None
        for ln in out.stdout.splitlines():
            if ln.startswith("author-mail "):
                who = ln[len("author-mail "):].strip("<> \t")
                # git's sentinel for a working-tree line nobody has committed.
                return None if who == "not.committed.yet" else who
        return None

    for rel, opens, closes in WHICH_POOL:
        path = ROOT / rel
        if not path.is_file():
            continue
        text = _read(path)
        head = opens.search(text)
        if not head:
            # Renaming the heading must not quietly retire the guard.
            bad(f"{rel}:1 has no 'Which pool' section, so the block this "
                f"check exists to read was not read at all")
            continue
        rest = text[head.end():]
        shut = closes.search(rest)
        body = rest[:shut.start()] if shut else rest
        first = text[:head.end()].count("\n") + 1
        for j, raw in enumerate(body.splitlines()):
            line = _flat(raw)
            beside = NAMES_A_POOL.search(line) or PAYOUT_WORDS.search(line)
            if not beside:
                continue
            for pat, what in A_NUMBER:
                hit = pat.search(line)
                if hit:
                    key = (beside.group(0), hit.group(0).strip())
                    source = GENERATED_FROM.get(rel)
                    if source:
                        who = operator_stated.get(key)
                        whence = f"{who} wrote it in {source}" if who else None
                    else:
                        who = author_of(rel, first + j)
                        if who and who not in PROJECT_AUTHORS:
                            operator_stated[key] = who
                        whence = f"{who} wrote that line" if who else None
                    if who and who not in PROJECT_AUTHORS:
                        warn(f"{rel}:{first + j} states {what} "
                             f"({hit.group(0).strip()}) beside "
                             f"\"{beside.group(0)}\", and {whence}. It is the "
                             f"operator's own statement, carried here, not "
                             f"ours about him.")
                        break
                    where = ("" if who else
                             (" (its source line is not the operator's)"
                              if source else
                              " (whose line it is could not be read: no git "
                              "history, or it is not committed yet)"))
                    bad(f"{rel}:{first + j} puts {what} "
                        f"({hit.group(0).strip()}) beside "
                        f"\"{beside.group(0)}\" in the pool list{where}. That "
                        f"block carries where to dial a pool and nothing "
                        f"else. A fee, a scheme or a payout rule is the "
                        f"operator's to state on their own page -- the page "
                        f"that changes when they change it.")
                    break

    # ---- 6. the split, read by its arithmetic rather than its spelling -----
    #
    # Section 2 is a list of sentences that were true once. It is a blocklist,
    # and a blocklist answers the question "has anyone written it THIS WAY
    # before". On 2026-12-09 a reviewer found this in the whitepaper:
    #
    #     ... across the five vesting tranches described in 3.5
    #     -- one liquid, four time-locked.
    #
    # Four patterns in section 2 exist to stop exactly that claim, in two
    # languages, and all four said no. "four of which are locked" is not
    # "four time-locked". The falsehood was identical and the spelling was
    # not, and the spelling is all a blocklist can see.
    #
    # So ask the question the header can actually answer. The reserve is
    # WAM_PREMINE_TRANCHES tranches and every unlock time is in the future, so
    # the split is known: liquid 0, locked 5. Any sentence about the reserve
    # that puts a count against "liquid", "spendable", "unlocked" or "locked"
    # is stating that split, however it spells it, and the count either
    # matches or it does not.
    #
    # WHY IT IS NARROW, AND WHY IT HAS TO BE
    #
    # The header of this file says a regular expression that tried to
    # understand prose would give false comfort, and that is still true. This
    # does not understand prose: it reads one construction, "<count> <at most
    # one word> <adjective>", and refuses everything that makes that reading
    # unsafe -- a unit after the number ("locked 5 YEARS" is a duration), a
    # conjunction or a nearer number inside the gap ("five tranches, 0
    # unlocked" is about the 0), and a quantifier in front of it that reverses
    # the sense ("EVERY one of which is locked", "NOT one of them unlocked").
    #
    # Each of those refusals is a false alarm it raised against correct prose
    # in this repository before the refusal was added. Run over every
    # published document, it now reports three sentences and nothing else, and
    # all three are wrong.
    LIQUID_WORD = r"liquid|spendable|unlocked|available|سائل(?:ة)?|مفتوح(?:ة)?"
    LOCKED_WORD = r"time-?locked|locked|مقفول(?:ة)?"
    RESERVE_WORD = r"tranche|premine|founder reserve|vesting|شريحة|شرائح|احتياط"
    UNIT_WORD = r"years?|months?|days?|weeks?|blocks?|%|WAM|سنوات|سنة"
    # Arabic is here because a check written in English sees only English, and
    # this project has published the same allocation in both for months.
    COUNT_WORD = {
        "none": 0, "nothing": 0, "no": 0, "zero": 0, "neither": 0,
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9,
        "لا": 0, "واحدة": 1, "واحد": 1, "ثلاث": 3,
        "أربع": 4, "أربعة": 4, "خمس": 5, "خمسة": 5,
        # Arabic writes its conjunction attached, so "and four locked" is one
        # word, "وأربع", with no word boundary inside it for \b to find. Fired
        # on a synthetic pair before this line existed: "واحدة سائلة" was read
        # and "وأربع مقفولة" in the same sentence was not, which is half a
        # check and reads as a passing one.
        "ولا": 0, "وواحدة": 1, "وواحد": 1, "وثلاث": 3,
        "وأربع": 4, "وأربعة": 4, "وخمس": 5, "وخمسة": 5,
    }
    NUM = r"\b(?:" + "|".join(COUNT_WORD) + r"|[0-9])\b"
    BRIDGE = (r"(?:\s+of\s+(?:which|them|it|that))?"
              r"(?:\s+(?:is|are|was|were))?(?:\s+\w+)?")
    # "not one of them unlocked" is a correct sentence and the opposite of
    # what the words "one ... unlocked" say on their own, so a negation in
    # front of the count reverses it and this stands down.
    NEGATED = r"(?:not|neither|nor|ليس|ليست|لم)\s+$"
    # "EVERY one of which is locked" is also correct, and there the trap is
    # different: "one" is not a count there at all, it is part of "every one".
    # It is only ever that word -- "all FIVE are time-locked" is a real count
    # and must stay checkable, or the corrected sentence goes unread.
    NOT_A_COUNT = r"(?:every|each|all|almost|nearly)\s+$"

    def counted(sentence, adjective):
        """Every count this sentence puts against `adjective`."""
        found = []
        for m in re.finditer(rf"({NUM})({BRIDGE})\s+(?:{adjective})\b",
                             sentence, re.I):
            raw, gap = m.group(1).lower(), m.group(2)
            before = sentence[:m.start()]
            if re.search(NEGATED, before, re.I):
                continue
            if raw == "one" and re.search(NOT_A_COUNT, before, re.I):
                continue
            if re.search(rf"\b(?:{UNIT_WORD}|and|or)\b|[0-9]", gap, re.I):
                continue
            if re.match(rf"\s*(?:{UNIT_WORD})\b", sentence[m.end():m.end() + 14],
                        re.I):
                continue
            found.append((COUNT_WORD[raw] if raw in COUNT_WORD else int(raw),
                          m.group(0).strip()))
        return found

    tranches = a["tranches"]
    # wam:quote-begin
    # If a tranche were ever unlocked at genesis this check would be lying.
    # wam:quote-end
    # So it asks rather than assumes. launch_day is defined in section 1.
    launch_ts = int(datetime.datetime.strptime(launch_day, "%Y-%m-%d")
                    .replace(tzinfo=datetime.timezone.utc).timestamp())
    liquid_now = sum(1 for t in a["unlocks"] if t <= launch_ts)

    if tranches and a["unlocks"]:
        for rel in files():
            for ln, s in _sentences(_read(ROOT / rel)):
                if not re.search(RESERVE_WORD, s, re.I):
                    continue
                for n, frag in counted(s, LIQUID_WORD):
                    if n != liquid_now:
                        bad(f"{rel}:{ln} says {n} of the founder tranches "
                            f"{'is' if n == 1 else 'are'} spendable "
                            f"(\"{frag}\"); consensus unlocks "
                            f"{liquid_now} of {tranches} at launch")
                for n, frag in counted(s, LOCKED_WORD):
                    if n != tranches:
                        bad(f"{rel}:{ln} says {n} of the founder tranches "
                            f"are locked (\"{frag}\"); consensus locks all "
                            f"{tranches}")

    # ---- 6b. the reserve is a SCHEDULE, and not a duration -----------------
    #
    # The section above asks how many tranches are locked. It deliberately
    # refuses to read a number with a unit after it, because "locked 5 YEARS"
    # is a duration and not a count of tranches -- and that refusal is right
    # for the question it is asking.
    #
    # So nothing asked the other question. Five published documents said the
    # founder reserve is "locked 5 years" while the table beside them listed
    # five unlock dates beginning 2027-09-15, one year after launch. A reader
    # takes "locked 5 years" to mean nothing moves for five years, and
    # 400,000 WAM becomes spendable after one.
    #
    # Reported by mehmet, 13 December 2026.
    #
    # THERE IS NO TRUE SENTENCE OF THIS SHAPE, WHICH IS WHY IT CAN BE REFUSED
    # OUTRIGHT.
    #
    # The reserve is not locked for a period. It is released on a schedule,
    # and the only honest way to write that is the schedule: five tranches of
    # 400,000, 2027 to 2031. Any duration at all is a claim the chain does
    # not make -- "locked 5 years" is wrong about the first tranche, "locked
    # 1 year" is wrong about the last -- so this does not compare the number
    # against anything. It refuses the construction.
    #
    # Narrow deliberately: a lock word, then at most two words, then a number
    # and a unit of time. "The schedule spans 5 years" has no lock word and
    # is true. "Locked until 2031-09-15" has no duration. "All five tranches
    # are locked" is the count, which section 6 owns.
    LOCK_DURATION = re.compile(
        r"(?:" + LOCKED_WORD + r")"
        r"(?:\s+\w+){0,2}\s+"
        r"(?:\d+|" + "|".join(map(re.escape, COUNT_WORD)) + r")\s*"
        r"(?:-\s*)?(?:years?|yrs?|months?|سنوات|سنة|شهر(?:اً|ا)?)",
        re.I)
    for rel in files():
        for ln, sent in _sentences(_read(ROOT / rel)):
            if not re.search(RESERVE_WORD, sent, re.I):
                continue
            m = LOCK_DURATION.search(sent)
            if m:
                bad(f"{rel}:{ln} gives the founder reserve a LOCK DURATION "
                    f"(\"{m.group(0).strip()}\"). It does not have one: it is "
                    f"released on a schedule, and the first tranche unlocks "
                    f"one year after launch. Write the schedule -- five "
                    f"tranches of 400,000, 2027 to 2031 -- or write nothing.")

    # ---- 7. the premine is not at the treasury address ---------------------
    #
    # Reported the same day, same root cause, different change: the founder
    # address and the treasury address were one address once, and a paragraph
    # in section 8 of the whitepaper still says losing the treasury key makes
    # the premine unspendable. It does not. The founder address holds the
    # entire genesis premine; the treasury address receives 5% of the subsidy
    # and nothing else. Losing the treasury key loses future fee income.
    #
    # This one needs the paragraph and not the sentence, and that is the whole
    # difficulty of it. The claim is made across two sentences joined by a
    # pronoun -- "The treasury address is a single point of failure. If ITS
    # private key is lost, the premine ... unspendable" -- so neither sentence
    # on its own contains both halves, and a sentence-at-a-time check passes
    # a paragraph that is false when read the way a reader reads it.
    #
    # The test is: a paragraph that attributes losing the premine to the
    # treasury, and never names the founder address to tell them apart.
    # Naming the founder address is what a corrected paragraph does, so it is
    # what stands this check down.
    chain = ROOT / "src" / "wam" / "chainparams.cpp"
    if chain.is_file():
        ctext = _read(chain)
        founder_a = re.search(r"WAM_FOUNDER_ADDRESS_MAINNET\s*=\s*\"([^\"]+)", ctext)
        treas_a = re.search(r"WAM_TREASURY_ADDRESS_MAINNET\s*=\s*\"([^\"]+)", ctext)
        # If the project ever puts them back on one address, this check is the
        # false one, and it must stand down rather than accuse a true sentence.
        separate = bool(founder_a and treas_a
                        and founder_a.group(1) != treas_a.group(1))
        TREASURY_WORD = r"\btreasury\b|خزينة"
        PREMINE_WORD = (r"\bpremine\b|founder reserve|vesting tranche"
                        r"|time-locked tranche|احتياطي المؤسّس")
        FOUNDER_WORD = (r"founder address|founder key|founder[’']s key"
                        r"|عنوان المؤسّس|مفتاح المؤسّس")
        LOSS_WORD = (r"\blost\b|\bstolen\b|unspendable|irrecoverable|\bgone\b"
                     r"|single point of failure|ضاع|سُرق")
        if separate:
            for rel in files():
                for ln, p in _paragraphs(_read(ROOT / rel)):
                    if (re.search(TREASURY_WORD, p, re.I)
                            and re.search(PREMINE_WORD, p, re.I)
                            and re.search(LOSS_WORD, p, re.I)
                            and not re.search(FOUNDER_WORD, p, re.I)):
                        bad(f"{rel}:{ln} ties the premine to the treasury key. "
                            f"They are two addresses: the premine is at "
                            f"{founder_a.group(1)}, the fee income at "
                            f"{treas_a.group(1)}. Losing the treasury key "
                            f"loses the fee income and nothing else.")

    # ---- report ------------------------------------------------------------
    scanned = files()
    pub = [f for f in scanned if public(f)]
    print()
    print(f"{BLD}what we publish, against what the chain enforces{OFF}")
    print(f"  authority : {HDR.relative_to(ROOT)}")
    print(f"  documents : {len(scanned)} scanned, {len(pub)} of them on GitHub")
    print(f"  enforced unlocks: {', '.join(sorted(enforced))}")
    print()

    # A gitignored draft and a published whitepaper are both worth fixing and
    # are not the same event. Marked, not merged.
    def mark(m):
        rel = m.split(":")[0]
        return "" if public(rel) else f"  {YEL}[local only, not on GitHub]{OFF}"

    for m in fails:
        print(f"  {RED}FAIL{OFF}  {m}{mark(m)}")
    for m in warns:
        print(f"  {YEL}!!{OFF}    {m}{mark(m)}")

    print()
    if fails:
        live = sum(1 for m in fails if public(m.split(":")[0]))
        print(f"  {RED}{len(fails)} claim(s) the network does not enforce"
              f"{OFF} -- {live} of them published")
    elif warns:
        print(f"  {YEL}nothing false; {len(warns)} number(s) worth a human "
              f"reading{OFF}")
    else:
        print(f"  {GRN}every published number matches the rule the network "
              f"enforces{OFF}")
    print()
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
