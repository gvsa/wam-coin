# Reporting a security issue

**Email: wam.coin.official@proton.me**

Please do not open a public issue for a security problem. Do not post it in the
Discord, and do not describe it on a forum. A consensus bug that is public
before it is fixed is a bug every node on the network is exposed to at once.

You will get an acknowledgement. If you do not hear anything within 72 hours,
send the mail again — assume it was lost, not ignored.

---

## What counts

Anything that would let someone:

* create WAM outside the emission schedule, or spend coins they do not own
* make honest nodes disagree about which chain is valid
* crash or stall a node from the network, or from a crafted block or transaction
* take a block reward that the treasury rule reserves, or bypass the time locks
  on the founder reserve
* steal from a mining pool built on `pool/`, or from a miner running `miner/`

Also worth reporting, though less urgent: a way to make the node leak
information about its wallet or its peers, and anything in `scripts/` that
could expose a private key.

Denial of service that requires more resources than it costs the attacker is
interesting. A report that amounts to "I sent 10 Gbit/s at it" is not.

## What to send

Enough to reproduce it. A patch is welcome but not required — a clear
description of the mechanism is worth more than a proof of concept we cannot
follow. If you have exploit code, send it; it will not be published.

Give your name. It is required for a payment, and it is all we ask: no identity
document. Every payment is published with the name of whoever found the fault, so
that everyone can see where the coins went.

## What happens next

**The published tiers, paid in mainnet WAM.** There has been a table since
before launch, on BitcoinTalk and in the channels. This is the one in force:

| | |
|---|---|
| Inflation beyond the 22,000,000 cap, or a way past the treasury rule | 3,000 WAM |
| A consensus split, or a remote crash of nodes | 2,000 WAM |
| Theft of funds held by software in this project | 1,500 WAM |
| Credit without entitlement — paying out coins nobody earned | 1,000 WAM |
| Bulk deanonymisation of miners or users | 600 WAM |
| Denial of service against the pool, the explorer or a seed | 400 WAM |
| Hardening, or a misconfiguration | 250 WAM |
| A wrong number or command, on a page or a screen, that harms nobody and stops nothing | 50 WAM |

**One question separates the last two: does it harm anybody, or stop anything
from working?** If it does, it is a hole like any other and takes the rung of the
harm, even when it stands on a page. A page that has its reader run a file nobody
checked is a hole. Everything wrong on one page is one report. Spelling and
wording are thanked, and not paid.

They are a floor and not a ceiling. A finding that matters more than its rung
can be paid more than its rung, and when that happens it will be said plainly
that it was a judgement and not a tier. That is not a formality: the two
classes this project would most like to hear about — a way past consensus,
and a way into the treasury — are the two whose damage has no ceiling, and
the payment for them will not have one either.

**What changed on 1 October 2026, and what did not.** The table above was
three rows, and its top row held three different things at one price:
a consensus split, inflation past the cap, and theft of pool funds. They are
not one thing. Coins created out of nothing cannot be taken back without a
reorganisation nobody would accept; pool funds are bounded and can be
replaced. So the top rung now names only the one that cannot be undone, and
keeps its number. **No published amount was reduced.** The middle rung rose
from 10,000 to 15,000, deanonymisation rose from 1,000 to 2,500, and the
classes that previously had no rung of their own now have one — which tells a
reviewer where to look, and that brings more reports rather than fewer.

**What changed on 8 November 2026, and why, in full.** Every amount was
reduced except the smallest, 250 WAM. The top rung went from 50,000 WAM to
3,000. Nothing already reported is re-read against that table: every finding
below keeps the classification it was given, and the 10,250 paid on 8 November was
judged under the old one and paid in full at the rungs the reporter named
himself.

A programme that quietly starts paying less is a programme nobody trusts
twice, so the reasons are here rather than left to be guessed at. There are
three, and they were studied from every side before anything was touched.

*One. The treasury is finite.* It exists to keep this network running and to
protect it, and a bounty table that one report could empty is not a
commitment — it is a number waiting to be withdrawn. The old table had that
shape. This one does not.

*Two. A bounty is not only a cost. It is a distribution of coin that was
never mined, and that is not a reading — we have watched it.* An earlier
bounty was offered to the market in full, not long after it was paid.
Nothing in that broke a rule: a bounty is the finder's coin and his to sell
on whatever day he chooses. But the effect on everyone else is not neutral.
A sum of that size is hours of the whole network's output landing in one
wallet and then moving, and the question miners ask before they point a CPU
at a new chain is whether anything was handed out before they arrived. A
lump arriving and leaving has that shape whatever the reason behind it.

*Three. The amounts had drifted away from what this coin costs to make.*
Miners take 47.5 WAM a block and the chain makes about twenty-nine blocks an
hour, so every machine on this network together earns about 1,370 WAM an hour.
That figure does not move with the hash rate; it is what consensus pays. 10,250
WAM is seven and a half hours of all of it, or — measured against one person
instead of everyone, on the day it was paid — about 120 days of an average miner
in our pool. And the direction runs one way only: the hash rate rises, difficulty
follows it, and the block keeps paying the same 47.5 WAM until it halves at
height 200,000, so the same sum costs more work to produce every month that
passes. A figure fixed in coin is a figure that grows in labour, and the one
above is a floor rather than a ceiling. A table has to be priced against
something, and ours had stopped being priced against what the coin is made
of.

*What did not change.* The classes did not: the table still names what it
pays for rather than leaving it to be argued about afterwards. The bottom
rung did not move, because the smallest findings are the ones most often left
unreported and 250 WAM is not what makes or breaks this budget. And the
discretion above the table did not move either — it matters more now than it
did when the top rung was 50,000, and it is the reason a lower ceiling is not
the same thing as a cap.

**What changed on 31 December 2026, and why.** The last row named two different
things at one price: a weakness in the code, and a mistake on a page. They are
two rows now. A weakness in the code or in a setting keeps its 250 WAM. A mistake
that harms nobody and stops nothing is 50. No other amount moved.

*One. The rewards were made for holes:* theft, a back door, coins created out of
nothing. Reading a page is not one of them.

*Two. WAM is not printed.* Its supply has a limit, and a coin takes time and work
to mine. On 8 November, 250 WAM was about three days of an average miner in our
pool.

*Three. The treasury is finite*, and it is kept for those who protect this
network and those who build on it.

On 8 November we left the bottom rung where it was. Since then we have seen it
pay for mistakes in wording at the price of a fault in the code, and this
corrects it. **A report that reached us before this table was published is paid by
the table that stood on the day it arrived.**

**Findings already accepted keep the classification they were given.** The
10,000 and the 1,000 below were judged under the three-row table and are not
re-read against the one that replaced it, and nothing below is re-read
against the tables of 8 November and 31 December.

**One payment per root cause, not per symptom.** Three reports that are three
faces of one state machine are one finding, which is how the 10,000 below was
handled. And the amount follows the impact, not the effort: one line that
reveals an inflation bug is worth the top rung, and a month of reading that
finds nothing is worth thanks.

**What does not qualify**, said rather than left to be discovered: a
theoretical bug with no demonstrated path; spelling and wording; anything that
needs the operator's own key or physical access; software this project did not
write; social engineering; and denial of service by raw volume, which anybody
can do to anything.

This file said the opposite of all of it until 2026-09-14 — "there is no bug
bounty" — while three other places in the repository said "there is a bounty"
and linked here. A reviewer followed our own sentence to our own file and found
it contradicted. He was right and the file was wrong.

**What has been paid is in the ledger, and nothing else has.** Every finding
below, with who found it, the day they reported it, and what it was classified
at. One row per finding, never one row per payment: two findings from the same
person are two rows even when one transaction paid them both, because a reader
asking what a given report was worth cannot answer it from a sum. The two
dates are different questions and are kept apart: `reported` is the day the
finding arrived, `paid` the day the money left. Somebody who reports again in
a later release gets new rows carrying their own dates, and the old rows keep
theirs.

| who | reported | finding | WAM | paid |
|---|---|---|---|---|
| chovy | 16 Sep 2026 | pool accounting, the same pending block maturing more than once | 10,000 | 1–2 Oct 2026 |
| Alboy | 11 Oct 2026 | WAM-F5, one proof credited once per live job instead of once | 10,000 | 11 Oct 2026 |
| Alboy | 11 Oct 2026 | WAM-F6, a consensus field no network assigned | 250 | not claimed |
| Smooth Jazz Crypto | 12 Oct 2026 | pool maturation, a block losing every trace of who earned it | 1,000 | 13 Oct 2026 |
| ahten | 15 Oct 2026 | valid base58 payout addresses refused as bech32 | 250 | 15 Oct 2026 |
| 0xkerochan | 6 Nov 2026 | the block spool emptied at the start of the window it exists for | 250 | 9 Nov 2026 |
| bobbyning | 7 Nov 2026 | a broadcast payment committed a second time | 10,000 | 8 Nov 2026 |
| bobbyning | 7 Nov 2026 | a share called accepted while its accounting had failed | 250 | 8 Nov 2026 |
| bobbyning | 8 Nov 2026 | a punished peer still bought twenty milliseconds a header | 400 | 9 Nov 2026 |
| bobbyning | 8 Nov 2026 | the treasury comment described the opposite of the value under it | 250 | 9 Nov 2026 |
| bobbyning | 8 Nov 2026 | one hostile template field hung the solo miner | 250 | 9 Nov 2026 |
| Radenlingga | 9 Nov 2026 | a found block's payout table destroyed instead of written | 400 | 9 Nov 2026 |
| Radenlingga | 9 Nov 2026 | the fix for that threw where nothing caught | 400 | 9 Nov 2026 |
| Radenlingga | 12 Nov 2026 | the punished-peer guard covered one of its two doors | 400 | 13 Nov 2026 |
| dang150296 | 9 Nov 2026 | `getsupplyinfo` named the last block of the old epoch as the next halving | 250 | recorded, not claimed |
| 0xpack | 12 Nov 2026 | a stranger could write lines in the operator's log | 250 | 13 Nov 2026 |
| cx | 12 Nov 2026 | the bounty check added up the page it was checking | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | the exactly-once marker was taken before the checks that can refuse | 400 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | the in-flight marker was a plain SET, so two processes could pay one batch twice | 400 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | a refused credit stranded the block, and the replay its log promised did not exist | 400 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | the founder-key import put the node's password in argv and printed it on error | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | three more scripts had the same password-in-argv shape | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | the explorer's machine id was a plain hash of a /24, and those can be tabulated | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | the stratum log mapped every payout address to an IP on every authorize | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | `/api/*` had no rate limit, and `/api/payments` names recipients through the chain | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | the published terminal supply was the series' limit rounded, not the epochs summed | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | the whitepaper named the wrong epoch for the treasury share reaching zero | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | three test counts in the README and the whitepaper were wrong | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | the README said this project takes no payment, beside a file that pays bounties | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | two README links pointed into a directory git is told to ignore | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 13 Nov 2026 | this file carried a review date three months after the review | 250 | 22 Nov 2026 |
| Martam | 13 Nov 2026 | the release gate ran whatever key the website served, as root, on a daily timer | 1,500 | 22 Nov 2026 |
| Martam | 13 Nov 2026 | anyone on the wire stopped a miner at zero hash with 908 bytes a second | 400 | 22 Nov 2026 |
| Radenlingga | 14 Nov 2026 | an absent `seedHeight` threw inside the dashboard's refresh, which blamed the server | 400 | 22 Nov 2026 |
| Radenlingga | 14 Nov 2026 | `h.problems.join` was the same unguarded shape | 400 | 22 Nov 2026 |
| Radenlingga | 14 Nov 2026 | every miner's difficulty printed as `0` | 250 | 22 Nov 2026 |
| Radenlingga | 14 Nov 2026 | the pending badge counted to 100 where a coinbase matures at 101 | 250 | 22 Nov 2026 |
| Radenlingga | 14 Nov 2026 | no compression: 184 KB every eight seconds, about 2 GB a day for one open tab | 250 | 22 Nov 2026 |
| Radenlingga | 14 Nov 2026 | `/api/miner` refused the `address.rig` form this pool teaches | 250 | 22 Nov 2026 |
| Radenlingga | 14 Nov 2026 | no security headers, and `/api/health` gave anyone the memory, uptime and connections | 250 | 22 Nov 2026 |
| Fahrizal | 18 Nov 2026 | `fetch-upstream.sh` pinned nothing, so moving an upstream tag chose our consensus code | 2,000 | 22 Nov 2026 |
| Fahrizal | 18 Nov 2026 | `psbt_rehearsal.sh` printed the founder key when an import failed | 1,500 | 22 Nov 2026 |
| Fahrizal | 18 Nov 2026 | a block that lost its race was recorded, destroying the live round's payout table | 1,000 | 22 Nov 2026 |
| Fahrizal | 18 Nov 2026 | the parked block's only record was freed although its accounting had failed | 400 | 22 Nov 2026 |
| Fahrizal | 18 Nov 2026 | the printed recovery procedure stops every payment for ever if it is followed | 400 | 22 Nov 2026 |
| Fahrizal | 18 Nov 2026 | one explorer request cost the node 9,986 RPC calls | 400 | 22 Nov 2026 |
| Fahrizal | 18 Nov 2026 | the consensus gate read a comment instead of code | 250 | 22 Nov 2026 |
| Warung Bunda Kanse Bunda | 22 Nov 2026 | the recovery tool read "never sent" from the mempool without asking the wallet, so the same balances went out twice | 1,000 | 7 Dec 2026 |
| Warung Bunda Kanse Bunda | 22 Nov 2026 | a presynced header could claim 2^255 work, so the floor that prices header spam priced nothing | 400 | 7 Dec 2026 |
| Warung Bunda Kanse Bunda | 22 Nov 2026 | the recovery tool printed "nothing is unresolved" and exited 0 on the state its own banner points it at | 400 | 7 Dec 2026 |
| Warung Bunda Kanse Bunda | 22 Nov 2026 | the Windows verifier never enumerated the directory, so an unsigned extra archive read as unmodified | 250 | 7 Dec 2026 |
| Warung Bunda Kanse Bunda | 22 Nov 2026 | one header switched the whole API rate limit off | 250 | 7 Dec 2026 |
| Warung Bunda Kanse Bunda | 22 Nov 2026 | `0127.0.0.1` classified as loopback and resolved as public, so the plaintext guards said nothing | 250 | 7 Dec 2026 |
| Warung Bunda Kanse Bunda | 22 Nov 2026 | the Android tree still carried the `tls.h` the pre-release review had fixed | 250 | 7 Dec 2026 |
| Warung Bunda Kanse Bunda | 22 Nov 2026 | the secrets guard never matched the argv-list spelling its own comment claimed | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | a stale sweep resurrected a block another sweep had claimed | 1,000 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | `_drainMaturing` applied a frozen payout record without asking the chain | 1,000 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the seed had two doors and one lock, so a replayed key wedged the miner on a stale one | 400 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the cooldown returned before publishing, and the deferred rekey no code performed | 400 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the reply ceiling bounded the wire and not the parse: 7 MiB became 502 MB | 400 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the byte backstop dropped the job being mined, and the solved block was refused | 400 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the explorer had no rate limit: 30 requests, 120 node calls, no refusals | 400 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | `reconcile` read a window ordered by each txid's first line, so a late commit was never checked | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the journal reported itself truncated and the caller dropped the flag | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the gate that compares the two verifiers had never opened the Windows one | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the unlisted-file check covered three filename prefixes of one directory | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | `install.sh` passed two passwords as bare arguments, with no flag for the guard to match | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | `solo_gate` ran as root while the release notes said it ran as nobody | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | `verify_supply.py` contradicted the equilibrium the same run derives | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | `show_vesting.py` accused a chain that matches the published schedule | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | the explorer's `renderRandomX` dereferenced optional fields and blamed the server | 250 | 7 Dec 2026 |
| Radenlingga | 26 Nov 2026 | an empty release body still assembled a complete announcement | 250 | 7 Dec 2026 |
| Yoga Pebriana | 28 Nov 2026 | three published upstream fixes were absent, one of them a remote crash | 400 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | `_orphan` claimed where the block was not, so a block ended in no state at all | 250 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | the recovery script had never started, on any config this project ships | 250 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | `set_seedhash` with the height left off captured the miner on a dead key for the epoch | 400 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | a difficulty below 2^-32 made every hash a share, until the pool banned the miner | 250 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | the phone had no rekey cooldown, and the desktop's deferred rekey was never ported | 400 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | a shift of 56 on the phone made every worker duplicate the same work | 250 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | a name whose second line was a listed name read as listed, so an unsigned file passed | 250 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | the immature write-back guarded on an always-truthy object and had never run | 250 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | `/api/health` gave detail to whoever was behind an nginx that sets no header | 250 | 7 Dec 2026 |
| Yoga Pebriana | 26 Nov 2026 | the password was off the child's command line and still on the parent's | 250 | 7 Dec 2026 |
| Yoga Pebriana | 27 Nov 2026 | `redis-cli -a` is a different tool, and the guard knew one flag | 250 | 7 Dec 2026 |
| Doms99 | 26 Nov 2026 | a branch we are not on could evict the seed of the chain we are | 400 | 7 Dec 2026 |
| an independent reviewer | 13 Sep 2026 | three of four `/api/*` endpoints returned every miner's payout address | 1,000 | unpaid, see its entry |
Each row has an entry below with its reasoning, its transaction id and what
it is waiting on if it is waiting.

**61,600 WAM** has been paid in bounties, which is every row above with a
date in its last column. That figure is not typed here and trusted:
`scripts/check_bounty_total.py` adds up `docs/TREASURY_LEDGER.md`, which is
itself checked against the chain, and fails the build if this page disagrees
with it. A second check, `scripts/check_bounty_rows.py`, holds the table
against the entries below it — by multiset and not by sum, because 10,000
plus 250 and a single 10,250 total the same and telling them apart is the
point.

Both checks exist because this section has been wrong twice. It aggregated
"1,950 to three people" and "650 to two more" — correct arithmetic naming
nobody, so no reader could check one figure in it against one entry. And one
entry carried two findings under one number, which the reporter had priced
separately himself. Until 2 October this paragraph opened
"nothing has been paid yet", which stayed after it stopped being true and
contradicted the line further down this same file. Between 14 and 15 September
it claimed the opposite error: that 1,000 WAM had already been paid to the reviewer who
found the pool API leaking payout addresses, bought from a miner at a price the
miners set in public, with the offers, the price and the transaction published.
None of that had happened. Mainnet did not exist when the sentence was written,
so there were no mainnet coins to pay with and no price for anyone to have set.
It was written here in error and stood for a day, including on
wamcoin.org/security.

## Where the money comes from

**The operating treasury** — 5% of every block subsidy for heights 1 to
400,000, paid by consensus rule WAM-1 and designated in the whitepaper for
listings, audits and infrastructure.

    WdMMqW1DcgWZ6HtyJuEMdce6QkKg4raGmE

Check it rather than believe it, from any node:

    wam-cli scantxoutset start '["addr(WdMMqW1DcgWZ6HtyJuEMdce6QkKg4raGmE)"]'

At height 19,371 that returned 10,760 unspent outputs totalling
26,927.24421040 WAM. One output per block, and it accrues about 1,725 WAM per day.

**Every coin that has ever left the treasury is a bounty or one test coin.**
This paragraph said "the treasury has never moved a coin since block 1", and
that was true until 2026-09-22, when 500 WAM went to a GLEEC maintainer so he
could run an atomic-swap test on a pull request he had opened and fixed
himself. Not a listing fee — none was asked for and none was paid. The
movements since are the bounties below: two of them left in nine
instalments each, because the treasury is paid one 2.5 WAM output per block
and never consolidated, so 10,000 WAM in a single transaction would be about
4,000 inputs and six times what any node will relay. Every
coin that leaves is recorded with its amount, its fee, its
reason and its transaction id in
[docs/TREASURY_LEDGER.md](docs/TREASURY_LEDGER.md), and the balance above can
be checked against the chain with the command above rather than believed.

**The source changed, and this is the record of it.** The announcement on
BitcoinTalk said the tiers would be paid "from the founder reserve". That
reserve is locked by consensus until 2027-09-15 — five outputs of 400,000 WAM
behind OP_CHECKLOCKTIMEVERIFY in the genesis coinbase, readable with
`wam-cli getblock $(wam-cli getblockhash 0) 2` — so it cannot pay anything
today, and the founder has committed in public not to pay from it in any case.
Until 17 September this file said the new source "has not yet been decided"
while the project was telling a reviewer by email that it was the treasury. He
found the contradiction and asked for the public reference. He was right to.

**The treasury is finite, and it exists to keep this network running and to
protect it.** Paying for the faults people find in it is part of protecting
it. What has left the treasury is in `docs/TREASURY_LEDGER.md`, every coin of
it, with the amount, the reason and the transaction id — and that file is the
answer to any question about the money, because it is the only one the chain
itself can be checked against.

**A rung is never lowered for a finding already accepted.**

**Priority is the order of validation** — first validated, first paid. A rule
rather than a judgement, because the alternative is a queue whose order the
payer decides.

## Accepted findings

**10,000 WAM — pool accounting, accepted 16 September 2026, PAID 1–2 October 2026.**

Three related reports: the same pending block could mature more than once,
crediting miner balances twice out of the pool operator's own wallet, plus two
further manifestations of the same accounting fault. Found before launch and
fixed in `pool/lib/shareProcessor.js`; held down by
`pool/test/maturation-claim.test.js`.

Classified at 10,000 and not at 50,000, with the reasoning in full because a
tier decision without one is just a number: the 50,000 rung says *theft of
pool funds*, and nobody took the funds. The money left the operator's wallet
twice to legitimate miners, and the trigger was an operator restart during a
maturation check rather than anything an attacker could cause — which the
reporter stated himself before we did. It is a loss of pool funds, not a theft
of them, and stretching our own published word would cost more than the
difference. Nor is it the base rung: three reports in the money path, before
launch, which would have drained the operator's wallet with nothing in the logs
looking wrong. 10,000 is a judgement on severity rather than a reading of the
rung's wording, and is recorded as such.

Paid in nine transactions, and the reason is arithmetic rather than caution:
consensus pays the treasury 2.5 WAM per block, so its balance is thousands of
small outputs. 10,000 WAM in one transaction is about 4,000 inputs and 590 KB
— six times the standard size limit, which no node would relay. It would have
been signed and broadcast and simply never arrived. The first of the nine was
10 WAM, sent and confirmed received before the rest moved.

Every transaction id is in `docs/TREASURY_LEDGER.md`, and the total on the
chain is 10000.00000000 WAM to `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr`, which
anybody can add up without asking us.

**10,000 WAM — WAM-F5, pool share accounting, accepted 11 October 2026, PAID 11
October 2026.** Nine transactions, every id in `docs/TREASURY_LEDGER.md`: a test
payment of 10 WAM sent first and confirmed received, then 1,248.75 eight times.
This heading said "first instalment paid" until 2026-10-15, after all nine had
gone out — the wording was true on the day it was written and nothing moved it
when the rest followed the same day.

The pool rebuilds its job every 55 seconds even when the tip has not moved, so
that newly arrived transactions reach miners, and keeps four jobs submittable.
On this chain the mempool is almost always empty, so every job at one height
came out byte-identical — same coinbase, same merkle root, same header — and
the duplicate-share guard was a `Set` held per job. One RandomX solution was
therefore claimed again under each live sibling: up to three credits for one
unit of electricity. PPLNS pays a miner his weight against everyone else's, so
the excess came out of the other miners in the round, and one stratum
connection with a valid payout address was the whole requirement.

Reported by Alboy on 11 October 2026 and reproduced end to end over the
stratum socket. Fixed in two independent places rather than one: the claim is
now keyed to the work it was done on, in `pool/lib/blockTemplate.js`, and
`pool/lib/shareProcessor.js` separately refuses a proof-of-work hash it has
already credited in the round. Held down by
`pool/test/cross-job-replay.test.js`.

Classified at 10,000 — *credit without entitlement, paying out coins nobody
earned* — which is what it is, with no stretching of the rung's wording in
either direction.

Why it survived: `pool/test/share-claim.test.js` built one job and proved the
guard refuses a repeat inside it. It never asked what happens across two. That
test now builds two.

**250 WAM — WAM-F6, a consensus field that no network assigned, accepted 11
October 2026, not claimed.**

`consensus.enforce_BIP94` was declared in `Consensus::Params` with no default
initialiser, read in three consensus paths — `ContextualCheckBlockHeader`, the
block assembler, and `GetNextWorkRequired` — and assigned by no network at all.
The params object is heap-allocated, so every one of those reads was
indeterminate. It read false on the binaries this project released, which is
the behaviour this chain has had since block 1; but an indeterminate read is
not a promise, and a compiler owes nobody that answer. That is the shape that
makes two nodes disagree about which blocks are valid.

Measured consequence: `mining_basic.py test_timewarp` failed on WAM's regtest,
on the exact assertion the BIP94 mitigation exists to satisfy.

Also reported by Alboy, the same day. Fixed by assigning the field in all three
networks in `src/wam/chainparams.cpp` — false on mainnet and testnet, which
keeps the behaviour the released binaries already had, and true on regtest. The
class is now held down by `scripts/check_consensus_params.py`, which fails the
sweep if any scalar in `Consensus::Params` is left both undefaulted and
unassigned by some network.

Hardening rung, 250 WAM. The reporter claimed the 10,000 above and has not
asked for this one. It is payable on request, at the rung.

**1,000 WAM — pool maturation, a matured block could lose every trace of who
was owed what, accepted 12 October 2026, PAID 13 October 2026.** One
transaction of 402 inputs, txid
`867bffa18cafda9a82349125a2c1e15828a095ffe584b44dfa63d90d722dab70`, in block
19,370, and in `docs/TREASURY_LEDGER.md` with the rest.

When a block matured, the pool deleted it from `blocks:pending` and only then
wrote the evidence to `blocks:maturing` — two separate Redis commands. An
interruption between them left the block in no state at all: gone from
pending, absent from maturing, never credited.

What makes that final rather than inconvenient is one line in `recordBlock`:
the round's shares are deleted in the same pipeline that writes the pending
record. So that field is not a copy of anything. It is the only surviving
statement of what each miner in the round is owed, and once it is gone the
payout table cannot be rebuilt — not by the pool on restart, not by an
operator by hand. The coins arrive in the pool's wallet with nobody able to
say whose they are.

The code argued for that order in a comment: *losing a credit is recoverable;
paying it twice is not.* The second half is true. The first half was false,
and the line deleting the round is what falsified it. The defect was a
deliberate trade-off resting on a premise the code had already broken.

Reported by Smooth Jazz Crypto (@smoothjazcrypto) on 12 October 2026, against
`87ac8f0`, with a reproduction over the project's own test harness and the
fix: make the transition one server-side operation. Fixed in
`pool/lib/atomic.js` — a Lua script moves the field and writes the evidence
together, and the pool refuses to start against a Redis that cannot run it,
because a fallback is the same defect reachable by configuration. `_orphan`
had the identical shape, was not reported, and was found while fixing this.

Classified at 1,000 — the rung for denial of service against the pool — and
said plainly as a judgement rather than a reading of the wording. The
mechanism is the credit ledger, which is the 10,000 rung; the impact is one
block's payout table inside a sub-second window that no attacker can cause,
which is the 1,000 band.

The reporter also made the point that mattered most. The regression test for
the September finding crashes the pool at a point somebody chose — after the
evidence is written — so the one interval it never touched was the one this
fault lived in. `pool/test/crash-window.test.js` chooses nothing: it walks
the failure across every Redis command the maturation path issues, one run
per position, and asserts after each that the block is still recoverable.

**250 WAM — pool address validation, valid base58 addresses refused as bech32,
accepted 15 October 2026, PAID 15 October 2026.** One transaction of 102
inputs, txid
`2ba6139518819ffeee0a15d4075680f04fa00a4730859cbe206ea4b1c57c2d12`, in block
21,114, and in `docs/TREASURY_LEDGER.md` with the rest.

`addressToScript` in `pool/lib/util.js` tested whether an address *looked like*
bech32 before trying to decode it as base58. The test asks whether there is a
`1` with only bech32 characters after it, and a valid base58 address answers
yes by chance about one time in twenty — measured at 4.99% over 200,000
generated mainnet P2PKH addresses here, and at 5.04%, 4.8% and 5.12% in the
reporter's own three simulations.

This project's own treasury address is one of them.
`WdMMqW1DcgWZ6HtyJuEMdce6QkKg4raGmE` lower-cases to a `1` followed by 27
characters that all happen to be in the bech32 alphabet, so the pool called it
*a segwit address for 'wdmmqw'* and refused it, while base58check decodes it
cleanly as version 73 — this network's P2PKH version.

A miner whose address matched was refused at `mining.authorize` and
disconnected, told that his own address belonged to another chain. An operator
whose `poolAddress` matched could not start his pool at all.

No funds were at risk: payments go out through `sendmany`, where the node
parses the address, and an affected address never reached that point.

Reported by ahten (@ahteen66) on 15 October 2026, with a reproduction against
the project's own test harness, prevalence simulations, and the fix. He also
found the thing that makes this more than one file's mistake: the identical
fault was fixed in the miner on 19 September 2026, in `miner/src/address.h`
(`2e91026`), and the pool was never updated with it. `pool/lib/util.js` carried
its original commit, twenty-six days later.

Fixed by decoding first: base58check carries a checksum, so it decides instead
of guessing, and a real segwit address cannot survive it. The message that
names a Bitcoin or Litecoin address is kept — it is a useful answer to a
routine mistake — and now runs after the decoder has refused the address
rather than before it.

Classified at 250, the hardening rung, which is where the reporter classified
it. Held down by `pool/test/address-validation.test.js`.

**250 WAM — the block spool was emptied at the start of the window it exists
for, accepted 6 November 2026, PAID 9 November 2026.** One transaction of 102
inputs, txid
`1a5498938994237fe6ce9bc5c87767521bd52befc0b980a4e6563d1670ecdc33`, in block
38,089, and in `docs/TREASURY_LEDGER.md` with the rest. The address arrived on
9 November, five days after the finding was accepted; nothing else was waiting
on anything. `drainSpool` says in its own comment
what the spool is for: dying between the node accepting a block and the payout
being recorded. `_submitBlock` removed the entry the moment the node accepted
the block — the first instant of that window rather than the last — and
`_record` runs after it. A redis failure there returned UNAVAILABLE before
`credited`, before `emit('share')` and before `emit('block')`. No event, and
`recordBlock` is the only writer of `blocks:pending`, so nothing recorded the
block. The resubmission hit JOB_NOT_FOUND because `refreshTemplate(true)` had
already cleared the job, and the drain found an empty spool. 47.5 WAM on the
chain, credited to nobody, with no path back: the one crash the spool was
built for was the one it did not cover.

Reported by 0xkerochan, with a harness that drives the real JobManager and
ShareProcessor against a redis whose first write throws. Fixed on the option
he named: the entry is released by the 'block' listener in `pool/server.js`
after `recordBlock` returns, so it covers the whole accept-to-record window,
and `unspoolRecorded` swallows its own failure because an entry that stays
costs one round trip a minute while an entry removed early costs a block.
Held down by `pool/test/block-spool.test.js`.

Classified at 250, the hardening rung, which is where the reporter classified
it — he wrote that he was not inflating it. The payment is waiting on a
mainnet address from him.

**10,000 WAM — a broadcast payment committed a second time, accepted
7 November 2026, PAID 8 November 2026.** Paid with the finding below it, in
ten transactions of 1,025 WAM, all in block 37,299, and in
`docs/TREASURY_LEDGER.md` with the rest.

**250 WAM — a share was called accepted while its accounting had failed,
accepted 7 November 2026, PAID 8 November 2026.** Part of the same ten
transactions as the finding above.

These two were one entry reading "10,250 WAM — a broadcast payment paid a
second time, and three more faults in the same accounting" until 19 November
2026. They are two findings at two rungs, and the reporter named both rungs
himself; printed as one figure, neither could be checked against the table
above, and a later reporter of either one could not be told what the first
had been worth. One row per finding, here and everywhere on this page.

ioredis `pipeline()` is a batch, not a transaction, and its `exec()` resolves
with `[error, result]` pairs: a command that fails arrives as data, not as a
throw. `_processPayments` broadcast the transaction, wrote `payment:inflight`,
then committed the balance decrements through such a pipeline. If that commit
failed, nothing threw, nothing paused, every balance stayed as it was, and the
run ten minutes later paid the same miners again from the same balances. The
marker written for exactly this case was read in one place in the whole
repository, `startupReconcile`, so it only ever spoke after a restart.

Three more in the same report. `recordShare`'s accounting had the identical
shape with a smaller blast radius, so a miner was told `valid:true` on the
first submission of a share that was never recorded. `recordBlock` asked
`blocks:pending` and `blocks:confirmed:hashes` whether a block was already
accounted for, and a block sitting in `blocks:maturing` answered neither. And
`shutdown()` did not wait for the accounting chain, so a SIGTERM arriving
between a block being accepted and its payout being recorded lost it the way a
power cut would — except that this is the ordinary way the pool is restarted,
which makes it the likelier of the two.

Reported by bobbyning from a read of `pool/` at `6d613ae`, without running
anything. Fixed in `pool/lib/shareProcessor.js`, `pool/lib/jobManager.js` and
`pool/server.js`: the marker is read before every payment run and pauses the
pool if it is there, the payment commit and `recordShare` read what their
`exec()` returns, the
accounting is a MULTI, a duplicate share is answered with code 22 instead of
"resubmit", and `_mature`'s `lrem` was moved outside its MULTI and gated on
the replies — a MULTI is one unit against a lost connection but does not abort
on a command that fails at run time, so with the `lrem` inside it, a failed
credit could still erase the record of what was owed. Held down by
`pool/test/payment-safety.test.js`, `pool/test/maturation-claim.test.js` and
`pool/test/cross-job-replay.test.js`, each run against the old code to confirm
it fails there.

Classified at 10,000 for the payment commit and 250 for the share called
accepted while its accounting had failed — both rungs the reporter named
himself. His appendix A was the spool finding above, reported a day earlier
and credited there, though his observation about `shutdown()` was new and is
fixed with it. His appendix B, the block stranded in `blocks:maturing`, is
fixed and credited to him by name; he did not price it and no amount was added
for it.

**400 WAM — a found block's payout table could be destroyed instead of written,
and the pool would report success, accepted 9 November 2026, PAID 9 November
2026.** Paid together with the finding below it, in one transaction of 322
inputs, txid
`c3429df273b5e5eb03cb4c35271e9396cd634498ab902196c72ede83cc08fd15`, in block
38,089.

`recordBlock` committed a found block as four commands in a redis pipeline and
never read the `[error, result]` pairs that `exec()` resolves with. A pipeline
is a batch and not a transaction — this repository's own comments say so in
three places — so when the first command was refused server-side, the three
after it were applied anyway. That first command is the one that writes the
payout table. The round, which is the only other statement of who had earned
what, was deleted; the pool fee was booked for a block nobody would ever be
paid for; and the function returned the record as though the block were
settled. Because it did not throw, `pool/server.js` then released the
block-spool entry, so the last copy that could have re-offered the block went
with it. Nothing was logged.

Reading the replies is not the fix, and that is the part worth writing down.
By the time a reply can be read the round is already gone, and the retry it
would trigger recomputes the payouts from an empty round. The order is the
fix, and an order only means something if nothing can run between its parts.
`wamRecordBlock` in `pool/lib/atomic.js` writes the table with `HSETNX` and
lets nothing destructive run unless that succeeded. A refused table now costs
nothing: the round stands, the spool keeps the block, and the retry rebuilds
the same table from the same shares. The one command that can still fail after
the table is written is the fee counter, which is last for that reason — a
counter short by one block, repairable from `blocks:pending`, and loud.

Reported by Radenlingga (@stokraden45506) on 9 November 2026 against
`c10e015`, with a reproduction that drives this repository's own
`ShareProcessor` over a double with real pipeline semantics. He ran nothing
against the live pool, the explorer or the network. Held down by
`pool/test/record-block-commit.test.js`, which was run against the old commit
first: three of its five cases fail there.

**He also corrected this file.** The entry above said of the 8 November fix
that "every `exec()` is wrapped and its replies read". That was not true. It
was true of the payment commit and of `recordShare`; this call site and
`_orphan`'s bookkeeping were never touched, and the sentence covered them. He
read the code against the claim and found the gap. The sentence now says what
was actually done, `_orphan` reads its replies and logs them, and nothing in
`pool/` calls `exec()` unread.

Classified at 400 — the rung for denial of service against the pool — and said
as a judgement rather than a reading of the wording. The reporter suggested
1,000 by the precedent of the maturation gap above, with 250 as his own floor.
The maturation entry was classified at 1,000 *because 1,000 was the
denial-of-service rung* in the table of that day, in those words. That rung is
400 in the table published on 8 November, the day before this report arrived.
So the band is the same one and the precedent is kept rather than set aside.
Not 250: this is not hardening, it is one block's payout table, which is the
one thing here that cannot be rebuilt. And not read as a duplicate of the
7 November report: the fix for that report is what he read, and what he found
is where it stopped.

**400 WAM — a header a peer had already been punished for still bought twenty
milliseconds of the node, accepted 8 November 2026, PAID 9 November 2026.**
Paid with the two findings below it, in one transaction of 362 inputs, txid
`262f1813d6483d5b1f7bec160d932f1120bf7bc4874d788edbdeef72e3361a0c`, in block
38,089.

Verifying one block header costs this chain about twenty milliseconds of
RandomX light mode, against the microsecond a double-SHA256 costs Bitcoin, and
WAM-010 made `CheckBlockHeader` a no-op while WAM-013 moved the proof of work
into `ContextualCheckBlockHeader`, which holds `cs_main`. Forging a header that
reaches that check costs nothing: the parent is our own tip, which is public,
and `nBits` is `GetNextWorkRequired`, which anybody can compute.

The node did punish it. A failed proof of work is `BLOCK_INVALID_HEADER`, which
is `Misbehaving`, which discourages the address. What it did not do was stop
SPENDING on an address it had already punished — `net.cpp` accepts a discouraged
peer's next connection whenever the inbound slots are not nearly full. Upstream
means that leniency and it costs upstream a microsecond. It cost us the whole
defence: reconnect, send another ninety bytes, buy another twenty milliseconds,
without limit.

Reported by bobbyning on 8 November 2026, measured on an isolated regtest
instance of his own at 725 headers in fifteen seconds with one core at 95 per
cent. Nothing was run against the network. Fixed as WAM-027 in
`scripts/patch_upstream.py`: headers from a discouraged peer are dropped before
any proof of work is touched. Held down by
`test/functional/feature_wam_header_dos.py`, which connects over this machine's
ordinary address rather than the loopback, because
`MaybeDiscourageAndDisconnect` refuses to discourage a local address — a test
written on the loopback would have passed against the unfixed node for the
wrong reason. Shipped in v0.1.14.

Classified at 400, the denial-of-service rung, which is the rung the reporter
named.

**250 WAM — the treasury comment described the opposite of the value under it,
accepted 8 November 2026, PAID 9 November 2026.** Part of the same transaction
as the finding above.

`src/wam/chainparams.cpp` carried a comment saying the mainnet treasury address
was something other than what the line beneath it decodes to. The value is
right, has been since `a79835e` on 23 August 2026, and is what every block has
paid; the sentence above it was wrong. A consensus file is read by people
deciding whether to trust a chain, and a comment that contradicts its own code
is read as either a mistake or a trap. Reported by bobbyning.

**250 WAM — one hostile field in a block template hung the solo miner, accepted
8 November 2026, PAID 9 November 2026.** Part of the same transaction as the two
findings above.

`AsInt` converted a JSON number with a bare `int64_t(double)` cast. A double
whose truncated value does not fit is undefined in C++, and on x86-64 the
hardware hands back `0x8000000000000000`. So a node answering `"height": 1e300`
produced `-9223372036854775808` from a field that is arithmetically positive,
silently — and `HeightPush` then ran for ever on it, because an arithmetic right
shift of a negative number never reaches zero. One hostile field, one hung
miner, memory climbing until the OOM killer arrives. Reported by bobbyning.
Fixed in `miner/src/json.h` and `miner/src/solo_template.h`, and held down by
`miner/test/solo_template_test.cpp` — which hangs rather than fails against the
old code, so the runner kills it at twenty seconds.

It also produced the first fuzzer this project has ever run,
`scripts/fuzz_miner.sh`. gcc has had ASan and UBSan all along and nothing here
had ever been pointed at anything; against the code of that morning it hung on
case one.

**400 WAM — the fix for the finding above threw where nothing caught, and one
line from a pool ended the miner, accepted 9 November 2026, PAID 9 November
2026.** Paid with the `recordBlock` finding above, in the same transaction.

Making `AsInt` refuse an impossible number was right. Refusing by throwing was
right for the solo path, which catches. The stratum path caught nothing — not
`HandleLine`, not the pool loop in `miner/src/main.cpp` — and four call sites
handed a pool's number straight into it. So `{"id":1e300,"result":true}` reached
`std::terminate`, and the reference miner spoke no TLS at the time, so every
one of its connections was plaintext and anyone on the path could send that
line. Every miner on a pool, dead together, and dead again on each reconnect.
(The miner speaks TLS now, on all three published platforms. That changes who
could have sent the line, and nothing about the fault, which was fixed here.)

Three of those four had written down a fallback saying exactly what they wanted
instead, and were thrown past anyway. `AsInt` is two forms now: the one with no
fallback throws, the one with a fallback returns it, and neither can produce a
garbage integer. The stratum dispatch is also total, because the first fix
depends on every future reader of that header choosing the right form.

Reported by Radenlingga (@stokraden45506) on 9 November 2026, the morning after
the fix that created it shipped to `main`, by reading the fix. No release
carried it: v0.1.13 is from 31 October and the throw landed on 8 November.

He also reported, and was right, that `contrib/wam-miner-android` still held the
unfixed `json.h` and `solo_template.h`. That tree keeps its own copy of the
miner's sources for the Gradle build, nothing was diffing them, and a fix
applied to one of two copies is a fix that was announced and not made. He did
not claim it separately and no amount was added for it;
`scripts/check_android_miner.py` now requires the Android tree to be the desktop
tree after two named edits, byte for byte. Held down by
`miner/test/stratum_hostile_test.cpp`, which opens a pool on the loopback and
drives `Poll()` the way `main.cpp` does, with no try/catch: against the old
miner it does not fail, it aborts. Shipped in v0.1.14.

**250 WAM — `getsupplyinfo` named the last block of the old epoch as the next
halving, accepted 9 November 2026, recorded and not claimed.**

`GetBlockSubsidy` counts halvings as `(nHeight - 1) / interval`, because block 0
mints the premine and would otherwise sit inside epoch 0 and leave it one block
short. So epoch *e* begins at `e * interval + 1`, and the RPC was missing that
`+ 1`: on regtest, standing at height 150, it reported the halving as 150 while
150 still paid 50 WAM and 151 was the first to pay 25. On mainnet it named
200,000 when the subsidy falls at 200,001, and `blocks_until_halving` reached
zero a block early.

Not a consensus or payout fault — what pays miners was always right. It is a
number we publish: `explorer/lib/collector.js` serves it and `bots/announce.js`
posts "Next halving in N blocks" from it, so the wrong figure reached the
channels and the explorer rather than stopping at an RPC nobody calls by hand.
That was the rung for something we publish that misleads.

Found by dang150296 (Urriki1502) in a second independent review that rebuilt the
patched Core from the v0.1.13 tag and ran native regtest, and reported with the
list of what he had NOT executed alongside what he had. When the RPC was fixed
he read the fix and found the same arithmetic written out four more times — in
the explorer and in the pool's API, in the branches that run when the node
cannot be asked, which is exactly when nobody is comparing the number against
anything. It is one function per package now rather than five copies of an
expression, held down by `explorer/test/halving.test.js` and
`pool/test/halving.test.js`.

He did not price it and no amount was paid. The rung is recorded, and it is
his whenever he asks for it.

**400 WAM — the guard against a punished peer buying twenty milliseconds
covered one of its two doors, accepted 12 November 2026, PAID 13 November
2026.** txid
`28a67ee033913738bcc62124d70f0c7c107532960bdd55bae058c82d9fa155d9`, in block
40,690, and in `docs/TREASURY_LEDGER.md` with the rest.

WAM-027 drops HEADERS messages from an address this node has already
discouraged, because verifying one header costs about twenty milliseconds of
RandomX with `cs_main` held, and `CConnman` lets a discouraged address
reconnect whenever inbound slots are not nearly full. That was the finding of
8 November, and that was the fix for it.

A compact block announcement carries a header too. The CMPCTBLOCK handler
calls `ProcessNewBlockHeaders` directly — it never passes through
`ProcessHeadersMessage`, which is where the guard was written — so the same
header reached the same verification by a path the guard was not on. The two
cheap checks in front of it stop nothing an attacker would not satisfy
anyway: the parent is the node's own tip, which is public, and the
claimed-work threshold is the tip's work less a 144-block buffer, which any
header extending the tip passes by construction.

Found by Radenlingga (Discord), by reading the v0.1.14 release tree and
reproducing it structurally against a build tree materialised exactly as the
release is built — upstream v28.1 plus `scripts/patch_upstream.py` — with a
seven-check script that prints the guard's line, the unguarded call site, and
the chain from there down to `wam::GetRandomXPoWHash`. Nothing was tested
against the live network or against anyone's running node.

Fixed as he suggested, with one `NoPoWForThisPeer` helper that both
announcement paths call, so that the next announcement type cannot re-open
it. The regression test had only ever sent `msg_headers`, which is why it
passed over this; `test/functional/feature_wam_header_dos.py` now sends a
compact block as well. Against the node as it was, that step logs
`Misbehaving: peer=1: invalid header via cmpctblock` — the header was
verified and the twenty milliseconds were paid. Against the node as it is,
the compact block is ignored in 51 ms with nothing verified.

Classified at 400, the rung the reporter named and the rung the 8 November
finding was given: the same impact, reached through a new root cause.

**250 WAM — a stranger could write lines in the operator's log, accepted
12 November 2026, PAID 13 November 2026.** txid
`3b15fbffd9ceb0b4091fc6bcb8a178ce2198f9f088cbc04703febdd1ac3de169`, in the
same block.

`Logger._write` interpolated its message verbatim and appended a newline, and
nothing in between removed anything. So a string carrying a newline did not
produce one log line; it produced two, and whoever supplied the string wrote
the second. On a pool those strings come from strangers before anybody
authenticates: `mining.authorize` is the first message a connection sends,
and the stratum server logged both the address it was given and the worker
label. A thirty-character label put a timestamped `[ERROR]` line in the
operator's log, by itself, in this logger's exact format. The invalid-address
path needs no valid address at all.

Nothing is stolen by that. The log is also not decoration: it is the record
an operator reads to find out whether miners were paid, the payment path
writes its banners to it, and a large part of this file was found by reading
it. Someone who can add lines to it can manufacture an incident or bury a
real one.

Reported by 0xpack with a self-contained reproduction that drives the real
stratum server and the real logger over a loopback port, and with the
remediation this project took: sanitise once in the logger, where no call
site can reintroduce it. Also escaped are the bidirectional overrides and the
Unicode line separators, which are the same fault at other code points, and a
message is clipped at 2,000 characters. The worker label is filtered to
`[A-Za-z0-9_-]` and the invalid address is logged through `JSON.stringify`.
Held down by `pool/test/log-injection.test.js`, eight of whose ten cases fail
against the code it replaces, including both of the reporter's vectors with
his markers and his label kept as he sent them.

Classified at 250, the hardening rung, which is the rung the reporter named.

### The round of 22 November 2026

Thirty-one findings from five people, accepted between 12 and 18 November and
paid on 22 November 2026 in fourteen transactions. **These rows were written on
5 December, thirteen days after the money left**, and the delay is recorded
here rather than tidied away: `scripts/check_treasury_ledger.py` reported the
chain holding 14,100.16781360 WAM less than the ledger accounted for on every
sweep in between, and it was right every time. Nothing was lost and nothing
was sent twice — five bounties were paid and none of them was written down.
The fourteen transactions were recovered from the chain rather than from a
plan: every transaction in blocks 45,924 to 47,962 with an input the treasury
owned, whose fourteen fees add to 0.16781360, which is the whole of the
difference the check had been reporting.

**250 WAM — the bounty check added up the page it was checking, accepted 12
November 2026, PAID 22 November 2026.** Reported by cx. One transaction of 102
inputs, `8a3563691866bd74a4d92e98c1bac745ef17a2258d62d764175a1ff21f277649`.

`scripts/check_bounty_total.py` exists to stop this page stating a figure the
ledger does not hold. It added up this file's own entries and then asked
whether this file's prose agreed with them — so a page wrong in two places
agreed with itself and passed, and a payment missing from the entries was
missing from the total it was compared against. The authority is
`docs/TREASURY_LEDGER.md` now, which is the only one of the three that can be
checked against something outside this repository. Classified at 250, the
hardening rung. The irony is recorded on purpose: the gap this round of rows
closes is exactly the gap that finding described.

**400 WAM — the exactly-once marker was taken before the checks that can
refuse, accepted 13 November 2026, PAID 22 November 2026.** The first of a
twenty-one-finding report from Warung Bunda Kanse Bunda (`xcuan`), paid in
four transactions, the first being
`ec0d0a91fa8c4367d86305f405ee6fc5f0cb570c63ca46f0fbf89cc79008e1d5`. Fourteen
of the twenty-one carried a defect and are the fourteen rows here; seven were
informational and pay nothing, because nothing in them was wrong.

`wamCreditMatured` claimed the block before the type checks that can reject
it, and redis does not roll back a script's earlier writes on `error_reply`.
A wrong-typed balances field therefore left the block marked credited with
nobody paid, and every later call answered "already credited". `atomic.js`'s
own header promised the opposite and was true of the other two scripts. The
claim happens after every check now.

**400 WAM — the in-flight marker was a plain SET, so two processes could pay
one batch twice, accepted 13 November 2026, PAID 22 November 2026.** Part of
the same four transactions.

`payment:inflight` was written a hundred and thirty lines after the read that
asks whether a payment is already in the air, and `paying` is a field inside
one process. Two pool processes against one redis both read an empty marker,
both built the identical batch and both broadcast it — the same miners paid
twice out of the pool's own wallet. `SET … NX` makes the write the claim now:
the loser pays nobody and leaves the marker alone.

**400 WAM — a refused credit stranded the block, and the replay its log
promised did not exist, accepted 13 November 2026, PAID 22 November 2026.**
Part of the same four transactions.

`_mature`'s throw ended the whole sweep tick, `recordBlock` refuses a hash
already maturing, and nothing re-read `blocks:maturing`. The log said the
evidence was kept "for an operator to replay by hand" and there was no
replay. `_drainMaturing` is that replay, safe because the credit is
idempotent, and one refusal no longer touches the other blocks.

**250 WAM — the founder-key import put the node's password in argv and printed
it on error, accepted 13 November 2026, PAID 22 November 2026.** Part of the
same four transactions.

`/proc/<pid>/cmdline` is world-readable. `import_founder_key.sh` listed three
precautions it took to keep the founder WIF out of argv and then passed the
node's RPC password there on every call — and its error path printed the whole
command line, password included.

**250 WAM — three more scripts had the same password-in-argv shape, accepted
13 November 2026, PAID 22 November 2026.** Part of the same four transactions.

`treasury_spend.py` carried a note about moving the private key onto stdin two
hundred lines below the function that put the password on the command line,
and `show_vesting.py` and `regtest_smoke.py` were the same shape. All four use
cookie authentication or `-stdinrpcpass` now, and
`scripts/check_rpc_secrets.py` was written to refuse the shape from coming
back. It has since been widened five times by five more reporters, each
proving it silent on a spelling its own header claimed to cover, which is its
own entry further down.

**250 WAM — the explorer's machine id was a plain hash of a /24, and those can
be tabulated, accepted 13 November 2026, PAID 22 November 2026.** Part of the
same four transactions.

`machineId` was SHA256 of a /24 with nothing secret in it. There are 2^24 of
those: tabulate them once and `seen.json` becomes the list of networks running
a node, which is the list that module exists in order to be unable to write.
It is an HMAC under a per-installation salt now, kept `0600` and never served;
an unwritable state directory costs the week-long memory, not the privacy.

**250 WAM — the stratum log mapped every payout address to an IP on every
authorize, accepted 13 November 2026, PAID 22 November 2026.** Part of the
same four transactions.

`label()` returned `<address>.<rig>@<ip>` and seven log lines used it, one at
INFO on every authorize — a log file that says where each payout address mines
from. The log names a connection by its id now, and the id is tied to an IP
once, at debug. A ban is the stated exception, because an operator cannot act
on what they cannot locate. A block whose reward computation failed was also
parked as `{ ...share }`, which carries `ipAddress`, in a redis hash nothing
prunes.

**250 WAM — `/api/*` had no rate limit, and `/api/payments` names recipients
through the chain, accepted 13 November 2026, PAID 22 November 2026.** Part of
the same four transactions.

The cache bounded memory and said nothing about rate, and the payments
endpoint publishes the txids from which the chain names every recipient of
every payment. Per-caller budgets now, 240 a minute and 30 a minute for the
lookup, with `X-Forwarded-For` honoured only behind a declared proxy and only
its last hop; when a declared proxy sends no header the limit is not applied
and the pool says so once, because a limit that cannot tell callers apart must
not pretend it can. `apiCorsOrigin` defaults to same-origin — the wildcard had
let any page a miner visited read this API from their address.
`docs/POOL_OPERATOR.md` said "nothing enumerates the others"; the chain
enumerates them, and the file says so now.

**250 WAM — the published terminal supply was the series' limit rounded, not
the epochs summed, accepted 13 November 2026, PAID 22 November 2026.** Part of
the same four transactions.

<!-- wam:quote-begin -->
`wam-params.h` said 19,999,999.99 of mined supply. The figure is
19,999,999.978 — exactly 1,999,999,997,800,000 base units — because each epoch
truncates and the rounded limit of the series is not the sum of the truncated
epochs. Terminal supply 21,999,999.978, last paying block 6,600,000.
<!-- wam:quote-end -->

**250 WAM — the whitepaper named the wrong epoch for the treasury share
reaching zero, accepted 13 November 2026, PAID 22 November 2026.** Part of the
same four transactions.

<!-- wam:quote-begin -->
It said the treasury's 5% truncates to zero at epoch 26. It is epoch 28 — and
the sunset at height 400,000 means that branch is never reached at all, which
is what the page says now.
<!-- wam:quote-end -->

**250 WAM — three test counts in the README and the whitepaper were wrong,
accepted 13 November 2026, PAID 22 November 2026.** Part of the same four
transactions.

<!-- wam:quote-begin -->
53 tests were 56, 35 Boost tests were 45, and "the first four before it
compiles anything" was three, with the pool suite running after the build
because it needs the native addon. `scripts/check_published_counts.py`
measures each of them from the thing it describes now, and found three more
copies than the report had listed.
<!-- wam:quote-end -->

**250 WAM — the README said this project takes no payment, beside a file that
pays bounties, accepted 13 November 2026, PAID 22 November 2026.** Part of the
same four transactions.

"No payment … this project has no revenue" stood beside a `SECURITY.md` that
pays, and had paid. Corrected to what this file says.

**250 WAM — two README links pointed into a directory git is told to ignore,
accepted 13 November 2026, PAID 22 November 2026.** Part of the same four
transactions.

`review/` is gitignored on purpose, so both links had been 404 for every
reader since the day the directory was ignored. `check_links.py` asked this
disk whether a link resolved and therefore passed on a developer's machine; it
asks the index now.

**250 WAM — this file carried a review date three months after the review,
accepted 13 November 2026, PAID 22 November 2026.** Part of the same four
transactions.

"Last reviewed: 2026-08-11" stayed at the top of `SECURITY.md` while the file
was rewritten underneath it. Three of those six published figures had been
wrong since the files were written, and none of them was a wrong constant:
they are figures about this repository, which nothing could compare against
anything.

**1,500 WAM — the release gate ran whatever key the website served, as root,
on a daily timer, accepted 13 November 2026, PAID 22 November 2026.** Two
findings from Martam, paid in two transactions of 382 inputs,
`7da5bdb2f4c3119f786a1db33e1eaf8bfb791244edac8ee40ef57ca24da79f77` and
`b3810857534f09f47d5fe86b12c922f30d461f937bcf0deebd0fb3487581f678`.

`solo_gate.sh` downloaded the signing key from the website, verified the
release against the key it had just downloaded, and then extracted the tarball
and executed `wamd`, `wam-cli` and `wam-miner` as root — every day, on a
timer, on a host carrying a mainnet node. Verification against a key supplied
by the same party as the thing being verified is not verification: whoever
served the website chose what ran as root on this project's own
infrastructure. It verifies against the fingerprint in this repository now.
The other half of the fix — running it unprivileged — was described in
v0.1.15's release notes and existed nowhere, which is a separate finding
below, reported on 26 November. Classified at the theft rung, as the nearest
row this table holds: the path ends on the machines that carry the chain.

**400 WAM — anyone on the wire stopped a miner at zero hash with 908 bytes a
second, accepted 13 November 2026, PAID 22 November 2026.** Part of the same
two transactions.

Measured by the reporter: 339.6 hash falling to zero for seven minutes, from
908 bytes a second, with a second half through SIGTERM. He reported it first.
The same finding arrived again on 18 November and is recorded as the duplicate
it was and paid nothing — a duplicate pays the first report only, and the rule
is applied in the direction that costs this project money as readily as in the
other.

**400 WAM — an absent `seedHeight` threw inside the dashboard's refresh, which
blamed the server, accepted 14 November 2026, PAID 22 November 2026.** Seven
findings on the pool's web tier from Radenlingga (@stokraden45506), each
reproduced twice against the live site with ordinary GET requests, no payout
path touched, and the payout-address redaction checked and found intact. Paid
in two transactions of 412 inputs,
`986216abc34d74b78d390d3c329ace7b3153092e11b83617b18d92819f6773be` and
`9d926da4da9643edd5fee84e03f05ab8412c568006e57ef3253fca331c11bffd`.

`(rx.seedHeight ?? '—').toLocaleString ? …` guards the test and not the call:
with the field absent the test asks whether the string has `toLocaleString` —
it does — and the branch then dereferences `undefined`. The throw escapes into
the handler that reports the whole dashboard as unreachable, so the page
blames a server that is up, every six seconds. Reported as latent, because the
live payload carries the field; latent is still a crash with a date on it.

**400 WAM — `h.problems.join` was the same unguarded shape, accepted 14
November 2026, PAID 22 November 2026.** Part of the same two transactions.

The same pattern on a different field, found in the same reading, and it is a
row of its own because it is a second place to fix rather than a second
sentence about the first.

**250 WAM — every miner's difficulty printed as `0`, accepted 14 November
2026, PAID 22 November 2026.** Part of the same two transactions.

`toLocaleString` caps fraction digits at three by default and every vardiff
value this pool assigns is far below that — 1e-6 to 7.7e-5, measured across
270 rows — so the column carried no information at all. The network tile
already had the fix, with a comment saying why; the miners table and the
payments table were written without it. One `difficulty()` now, used by all
three, and it answers a dash for an absent field rather than the confident `0`
that was the whole complaint.

**250 WAM — the pending badge counted to 100 where a coinbase matures at 101,
accepted 14 November 2026, PAID 22 November 2026.** Part of the same two
transactions.

A coinbase is spendable at 101 and the pool credits there, so a block at
exactly 100 showed a full bar while it was not yet credited. `MATURITY`, named
once.

**250 WAM — no compression: 184 KB every eight seconds, about 2 GB a day for
one open tab, accepted 14 November 2026, PAID 22 November 2026.** Part of the
same two transactions.

One refresh of `/api/miners` moves about 184 KB and the page refreshes every
eight seconds — paid by the miner and by this pool both. gzip above 1 KB now,
with `Vary: Accept-Encoding` so a cache cannot hand it to a client that did
not ask for it.

**250 WAM — `/api/miner` refused the `address.rig` form this pool teaches,
accepted 14 November 2026, PAID 22 November 2026.** Part of the same two
transactions.

The connect command on the front page ends `-u YOUR_W_ADDRESS.rig1`, the
miners table prints that form back at the reader, and pasting it into the
lookup answered 400. The worker label is stripped now and the address is
validated exactly as before, so junk is still refused.

**250 WAM — no security headers, and `/api/health` gave anyone the memory,
uptime and connections, accepted 14 November 2026, PAID 22 November 2026.**
Part of the same two transactions.

The dashboard a miner reads his own figures on carried no `Content-Security-
Policy`: `frame-ancestors 'none'` with a `default-src` now, and HSTS only over
TLS, because a pool on a LAN must not pin a browser to https for six months.
`/api/health` told anyone who asked the process's resident memory, its uptime
and its connection count; those three go to the loopback now and the question
the endpoint exists for is still answered to everyone. The CORS half of this
finding belongs to the 13 November report above and is paid there, not here.

**2,000 WAM — `fetch-upstream.sh` pinned nothing, so moving an upstream tag
chose our consensus code, accepted 18 November 2026, PAID 22 November 2026.**
Seven findings from Fahrizal, paid in five transactions of 478 inputs each,
the first being
`bc19cf8cf75adf55544dda2d661e32c4784a4e55a58461503875866d14c5453c`.

This project is a fork, and `scripts/patch_upstream.py` applies its consensus
edits to Bitcoin Core at a named tag. The fetch script took that tag as a
moving reference rather than as a pin, so the bytes our rules landed on were
whatever the upstream repository called that tag on the day of the build.
Nobody has to attack anything for that to split a chain: a tag moved for any
reason at all produces two builds of the same release that do not agree on
consensus. It is a pin again, and the pin is checked. Classified at the
consensus-split rung, which is what the mechanism is — nothing happened.

**1,500 WAM — `psbt_rehearsal.sh` printed the founder key when an import
failed, accepted 18 November 2026, PAID 22 November 2026.** Part of the same
five transactions.

The rehearsal imports a key, and the import's failure path printed what it had
been handed. A key on a terminal is a key in a scrollback, in a screen
recording and in a log, and what it opens is the founder reserve. Classified
at the theft rung and not the top one, and the reason is written here because
it is a judgement rather than a row: it was printed locally by a script this
project runs itself, not disclosed to a remote caller, and the key has never
been on a networked machine.

**1,000 WAM — a block that lost its race was recorded, destroying the live
round's payout table, accepted 18 November 2026, PAID 22 November 2026.** Part
of the same five transactions.

A block the network had orphaned was written as though it had been found, and
writing a block clears the round — so the shares of every miner in the live
round were deleted for a block that paid nobody. Classified at the credit
rung: that row names coins paid to people who did not earn them, and this is
the same ledger entry failing with its sign reversed.

**400 WAM — the parked block's only record was freed although its accounting
had failed, accepted 18 November 2026, PAID 22 November 2026.** Part of the
same five transactions.

A block whose credit is refused is parked together with the evidence of what
it owed, and that evidence was released on the strength of the parking rather
than on the accounting having succeeded. It was the only copy. Classified at
the denial-of-service rung against the pool.

**400 WAM — the printed recovery procedure stops every payment for ever if it
is followed, accepted 18 November 2026, PAID 22 November 2026.** Part of the
same five transactions.

The pool's own pause banner told the operator what to do next, and doing it
left the payout loop paused with nothing able to clear it. The table of that day
put a document that misleads at 250; this one's effect is that payments stop and
stay stopped, so it was taken at the denial-of-service rung instead. That it was
raised rather than taken at the lower row is said plainly, because the rule
here is that a rung can be raised afterwards and never lowered.

**400 WAM — one explorer request cost the node 9,986 RPC calls, accepted 18
November 2026, PAID 22 November 2026.** Part of the same five transactions.

The concentration page walked the chain per request instead of reading what
the collector had already gathered, so one unauthenticated GET became nine
thousand nine hundred and eighty-six calls into the node. Measured, not
estimated. Classified at the denial-of-service rung, which names the explorer
in its own words.

**250 WAM — the consensus gate read a comment instead of code, accepted 18
November 2026, PAID 22 November 2026.** Part of the same five transactions.

The check that refuses an unreviewed consensus change searched for text a
comment could satisfy, so the sentence above a function could keep the gate
quiet about the function. Comments are stripped before the search now. The
same mistake was found twice more afterwards, in `check_android_miner.py` and
in `check_pool_config_keys.py`, and both were fixed the same way. Classified
at the hardening rung, where the reporter put it.

### The round of 7 December 2026

Thirty-nine findings in this section, **14,400 WAM** in all, every one of them
fixed and released. Thirty-eight of them are 13,400 WAM, paid to four people
on 7 December 2026 in fourteen transactions, all of which are in blocks 57,259
and 57,260: five to Radenlingga, three to Yoga Pebriana, five to Warung Bunda
Kanse Bunda and one to Doms99, with every amount, fee and transaction id in
`docs/TREASURY_LEDGER.md`. The thirty-ninth is the September row — 1,000 WAM,
reported privately with no name and no request for money, and owed to nobody
who has asked for it.

These rows were written on 5 December 2026, two days before the money left
rather than thirteen days after it, which is the one thing that was wrong with
the round above. Nine days passed between the last of these being accepted and
the payment, and the delay was the writing rather than the deciding: the rungs
were sent to the two people who had asked for them on 27 November, in writing,
before a line of this section existed.

Each entry names the commit that fixed it, because until this section was
written that commit was the only record of the finding this project held.

Warung Bunda Kanse Bunda reviewed the v0.1.15 diff on 22 November 2026 — only
code that release introduced — and sent eight findings. Each was checked
against the tree before anything was written down, and all eight held.

**1,000 WAM — the recovery tool read "never sent" from the mempool without
asking the wallet, so the same balances went out twice, accepted 22 November
2026, PAID 7 December 2026.** The first of those eight, paid in five
transactions of 246 inputs each, the first being
`9adb4a76c31f7b134647a352e47b8a7d1bcac87a78b4261e5a66fa50993509b5`. Fixed in
`ca5978e`.

`gettransaction` appeared nowhere in `resolve_lost_payment.js`. An unconfirmed
payout vanishes from `getrawtransaction` the moment the node restarts
uncleanly — which is the power loss this script exists for — while the wallet
still holds it and Core rebroadcasts it unasked. Reading that as "never sent"
wrote an abandoned line and cleared the marker, and the journal skips an
abandoned entry for ever: the next run paid the same balances, the wallet's
rebroadcast and the new payment both confirmed, and nothing ever compared
them. The wallet is asked now, and only a transaction both deny may be called
never-sent. Classified where the table puts credit without entitlement,
because the money leaves the pool's wallet twice in the ordinary case and not
in a race.

**400 WAM — a presynced header could claim 2^255 work, so the floor that
prices header spam priced nothing, accepted 22 November 2026, PAID 7 December
2026.** Part of the same eight. Fixed in `ca5978e`.

`HasValidProofOfWork` returns true during presync, which is written down with
its reasoning: RandomX needs a seed from a buried block and a presynced header
has no height, so the hash cannot be checked. Nothing checked the `nBits`
either — `PermittedDifficultyTransition` is unconditional there and
`GetBlockProof` has no upper clamp — so one 80-byte header with `nBits` of
`0x01010000`, a valid compact encoding of target 1, claimed 5.790e+76 work
against a floor of 1.800e+12 and cleared `nMinimumChainWork` by itself. The
floor raised on 13 November to make that spam cost 275 MB was priced on the
assumption that headers claim work at `powLimit`, and the two checks that made
the assumption true are the two this fork had already removed. A presynced
header may now claim no more than a target of `powLimit >> 12` implies, which
leaves 81 times the present difficulty of headroom.

**400 WAM — the recovery tool printed "nothing is unresolved" and exited 0 on
the state its own banner points it at, accepted 22 November 2026, PAID 7
December 2026.** Part of the same eight. Fixed in `ca5978e`.

It processed only fatal complaints, and `journal.js` skips the line whose txid
matches the in-flight marker — so an interrupted run, the exact state the pool
prints its pause banner for, raised no complaint at all. It reported success,
left the marker, and the pool paused again on the next sweep; the only exit
that worked was the manual `DEL` the banner forbids. Payouts halt indefinitely
while the tool for unhalting them says there is nothing to do. The marker is a
first-class case now: asked about, answered and cleared, or called
unresolvable out loud with a non-zero exit.

**250 WAM — the Windows verifier never enumerated the directory, so an
unsigned extra archive read as unmodified, accepted 22 November 2026, PAID 7
December 2026.** Part of the same eight. Fixed in `ca5978e`.

v0.1.15 gave `verify_release.sh` a present-but-unlisted check, with a comment
naming the attack: a mirror serving the genuine `SHA256SUMS`, its signature
and the real tarball, plus one extra release-shaped archive, and the reader
told the release is unmodified. `verify_release.ps1` never enumerated
anything, and `docs/MINE.md` sends Windows readers to it. Ported, and proved
on Windows against the real v0.1.15: an honest directory passes, and the same
directory plus one unsigned archive fails and names it.

**250 WAM — one header switched the whole API rate limit off, accepted 22
November 2026, PAID 7 December 2026.** Part of the same eight. Fixed in
`ca5978e`.

`if (caller !== null)` skipped the limiter entirely when an `X-Forwarded-For`
arrived without `apiTrustProxy` declared, and both shipped configs bind
`0.0.0.0` with no proxy declared. Measured by the reporter: 300 lookups with
the header, 0 throttled; 300 without it, 298 throttled. Not limiting those
callers was itself a fix, from 19 November, for a real outage — every visitor
arrives from 127.0.0.1 through nginx and shared one bucket, and the dashboard
flickered red at HTTP 429. Both are true, so the crowd that cannot be told
apart gets a bucket of its own with a crowd-sized budget: ten visitors never
reach it, one machine walking addresses does.

**250 WAM — `0127.0.0.1` classified as loopback and resolved as public, so the
plaintext guards said nothing, accepted 22 November 2026, PAID 7 December
2026.** Part of the same eight. Fixed in `ca5978e`.

`ClassifyHost` read IPv4 literals with `sscanf %u`, which is decimal, while
the miner dials the `getaddrinfo` resolution, which takes a leading zero as
octal. `0127.0.0.1` classified as Loopback and resolved to a public address,
so the plaintext-credential guards added in v0.1.15 printed no warning and
refused no password. A leading zero in any field is classified Public now,
which is the careful answer, and the three forms are measured in the test
output.

**250 WAM — the Android tree still carried the `tls.h` the pre-release review
had fixed, accepted 22 November 2026, PAID 7 December 2026.** Part of the same
eight. Fixed in `ca5978e`.

The phone's copy was the file as it stood at commit `4a7678a`: no `shook`
flag, no peer-certificate check — the two defects the pre-release review fixed
in the desktop miner the day before. `check_android_miner.py` printed ok
throughout, because it compares its own regeneration in a temporary directory
and never read the committed copy. It reads the committed copy now.

**250 WAM — the secrets guard never matched the argv-list spelling its own
comment claimed, accepted 22 November 2026, PAID 7 December 2026.** Part of
the same eight. Fixed in `ca5978e`.

`check_rpc_secrets.py` required an `=` or whitespace after the option, so
`["-rpcpassword", pw]` — the idiomatic subprocess form, and the form the
original argv defect took — never matched, while the file's own comment
claimed it did. This is the first of four occasions on which somebody outside this project
proved that guard silent on a spelling its header said it covered; the other
three are in the groups below, the last of them on 27 November, and that one
is where the guard stopped learning one more spelling and started asking the
general question.

Radenlingga sent twenty findings on 26 November 2026, against this project's
own released code, each with a harness that measured rather than argued.
Seventeen of them are the rows below. The other three are not, and are named
here so that he can see which: the recovery tool deciding a payment had never
been sent, the same tool reporting nothing to resolve on a state that halts
payouts, and the trusted half of the forwarded-header finding. Warung Bunda
Kanse Bunda reported all three four days earlier, in the group above. One
payment per finding, to whoever was first. All three are real, all three are
fixed, and the second door each of them opened is described in his entries
above.

**1,000 WAM — a stale sweep resurrected a block another sweep had claimed,
accepted 26 November 2026, PAID 7 December 2026.** The first of those twenty,
paid in five transactions, four of 522 inputs and one of 521, the first being
`f17a7471cf9660c0643251343b3f5ac60b7d62853cc2205f238b066f8d42b7c9`. Fixed in
`822d88a`.

`_checkPendingBlocks` wrote its snapshot back into `blocks:pending`
unconditionally, and that snapshot is taken at the top of the sweep. Two
processes, or one that failed over to a daemon at a different height, are
enough: B reads pending, stalls on a lagging daemon that still calls the block
immature, and writes the field back after A has claimed it and orphaned it.
A's next sweep then wins the exactly-once claim a second time. Measured: one
block orphaned twice, pool fees 500 to 0 to -500, and an orphan count of 2 for
a single block. The first fix written here was `hsetnx`, and the test refused
it on its first run — `hsetnx` protects a field that exists, and the hazard is
writing back a field that was deliberately removed.

**1,000 WAM — `_drainMaturing` applied a frozen payout record without asking
the chain, accepted 26 November 2026, PAID 7 December 2026.** Part of the same
round. Fixed in `822d88a`.

`_checkPendingBlocks` asks the node and routes a block at `confirmations ===
-1` to `_orphan`. `_drainMaturing` asked nothing: it applied the frozen payout
record on the strength of a maturation claim that can be arbitrarily old,
because a refused credit leaves the block in `blocks:maturing` until some
later sweep finds the fault cleared. A block claimed mature, refused, and
reorganised out while it sat there was credited in full. Measured:
4,750,000,000 base units across two miners, the block written to
`blocks:confirmed`, with `getBlock` called zero times during the crediting
sweep while the daemon reported `-1` throughout. It re-checks now, and a block
that has left the best chain is orphaned instead.

**400 WAM — the seed had two doors and one lock, so a replayed key wedged the
miner on a stale one, accepted 26 November 2026, PAID 7 December 2026.** Part
of the same round. Fixed in `c551599`.

v0.1.15 made `mining.set_seedhash` refuse a key announced for a height already
passed. The seed carried in `mining.notify[9]` took whatever arrived, assigned
`m_lastSeed`, and never touched `m_lastSeedHeight` — so the guarantee held on
one channel, and writing the key without its height desynchronised the state
the other channel's check reads. Measured from a loopback pool: one notify
carrying an old key made the pool's own current key be refused afterwards,
wedging the client on a stale one. Two rules now, because the two channels
know different things: what `set_seedhash` announces is authoritative, and a
notify announces nothing, so the only thing knowable there is which key we
have already moved away from.

**400 WAM — the cooldown returned before publishing, and the deferred rekey no
code performed, accepted 26 November 2026, PAID 7 December 2026.** Part of the
same round. Fixed in `c551599`.

`PublishJob`'s cooldown branch said the deferred seed "is remembered and
applied when the cooldown expires". `deferred` was only ever assigned,
compared and cleared; nothing read it and no timer applied it, so recovery
depended on the pool happening to send the same seed again. Worse, the branch
returned true before publishing, so the incoming job — a new-block job
included — was dropped whole, and every worker kept hashing the previous
template for the rest of the cooldown. At 125 seconds a block that is two or
three blocks of work against a template the network has left, and a block
solved on the old one was never attempted.

**400 WAM — the reply ceiling bounded the wire and not the parse: 7 MiB became
502 MB, accepted 26 November 2026, PAID 7 December 2026.** Part of the same
round. Fixed in `c551599`.

`sizeof(json::Value)` is about 120 bytes and every array element materialises
one, so `[0,0,0,...]` costs two bytes on the wire and 120 in memory. Measured:
a 7 MiB reply reached 502 MB of resident memory, and the accepted 64 MiB
ceiling extrapolates to about 4.5 GB — one `getblocktemplate` poll from a
hostile node OOM-kills the miner. The parse carries a node budget now. The
first number tried was four million and the measurement refused it, because
the reported case still parsed at 501 MB; one million refuses it at 132 MB
while a full block of 500,000 transactions still parses at 65 MB.

**400 WAM — the byte backstop dropped the job being mined, and the solved
block was refused, accepted 26 November 2026, PAID 7 December 2026.** Part of
the same round. Fixed in `c551599`.

`solo.h` keeps every job for the current tip and the one before it, because a
block solved against any of them must still be submittable. The 256 MiB
backstop popped from the front — the oldest, which is the job a worker has
been hashing longest — and undid exactly that. Measured with 29 MiB templates
on an unmoving tip: nine polls, about forty-five seconds, and `Submit` refused
the solved block as no longer held. It drops only jobs the policy does not
protect now, newest first among them, and when everything held is protected it
drops nothing and says so, because losing the block is worse than holding the
bytes.

**400 WAM — the explorer had no rate limit: 30 requests, 120 node calls, no
refusals, accepted 26 November 2026, PAID 7 December 2026.** Part of the same
round. Fixed in `568de66`.

The pool gained a limiter in v0.1.15 and the explorer, which sits in front of
the same node, gained nothing. Thirty requests to `/api/network` cost 120 node
RPC calls and 30 synchronous state-file rewrites, with zero refusals. There is
a per-socket limiter on the RPC-backed paths now, keyed on the socket rather
than on a header anyone can write, and the rolling version record touches the
disk at most once every thirty seconds and only when it changed.

The exactly-once claim is taken before the transaction is built, so a crash in
between leaves a marker naming no payment — nothing was broadcast and nothing
can be found. `reconcile` raised no complaint about it, so the early return
for zero fatal complaints said "nothing is unresolved" and exited 0, and the
pool paused on every sweep afterwards. It is a case now: the dead run is
recorded and the marker cleared, and the journal gained `recordDeadRun` for
it, which `read()` then had to learn not to count as damage — caught by
running it, not by reading it. This is the second thing the 22 November fix
for the interrupted marker did not reach.

**250 WAM — `reconcile` read a window ordered by each txid's first line, so a
late commit was never checked, accepted 26 November 2026, PAID 7 December
2026.** Part of the same round. Fixed in `822d88a`.

`reconcile()` checked the last 100 entries of a map ordered by each txid's
first line, which is its broadcast. A late commit never moves the entry
forward, so a payment broadcast, left uncommitted while a hundred newer ones
came and went, and only then committed, sits at the front for ever. Measured:
106 entries, the victim at index 0 with `committedAt` set, redis holding all
105 newer txids and not the victim, and `reconcile` returning nothing.
Committed entries are always checked now, however old; the window still bounds
the uncommitted ones.

**250 WAM — the journal reported itself truncated and the caller dropped the
flag, accepted 26 November 2026, PAID 7 December 2026.** Part of the same
round. Fixed in `822d88a`.

`read()` returns `partial: true` when the file is longer than `TAIL_BYTES`,
which means every payment before the tail is absent from the entries rather
than merely outside the window. `reconcile` destructured `{ entries, damaged
}` and dropped the flag. Measured on a 587,667-byte journal: partial true, 982
entries without the victim, and no complaints. It is reported now — not fatal,
because a long journal is normal, but said, because "I checked" and "I checked
what I could see" are different sentences.

**250 WAM — the gate that compares the two verifiers had never opened the
Windows one, accepted 26 November 2026, PAID 7 December 2026.** Part of the
same round. Fixed in `822d88a`.

`check_signature_verification.py` globbed `*.sh` and `*.py`.
`verify_release.ps1` is the verification this project publishes for Windows,
and it sat outside every check added in v0.1.15 — which is how a guard could
land in one verifier and not the other with nothing noticing. The guard that
was missing from it is the fourth row of the group above, reported four days
earlier by somebody else; this finding is the reason nothing caught that.

**250 WAM — the unlisted-file check covered three filename prefixes of one
directory, accepted 26 November 2026, PAID 7 December 2026.** Part of the same
round. Fixed in `568de66`.

`verify_release.sh` looped over `wam-coin-* wam-miner-* wam-qt-*`. A shell
glob matches none of these: a file called anything else, a bare executable, a
dotfile, or anything in a subdirectory. Measured against the real script:
`evil.tar.gz`, a bare `wamd`, a dotfile and a file one directory down all sat
beside a genuine signed release and it printed "unmodified since it was
signed", exit 0, naming none of them. Every file at any depth now, dotfiles
included, read NUL-separated because a name may contain anything.

**250 WAM — `install.sh` passed two passwords as bare arguments, with no flag
for the guard to match, accepted 26 November 2026, PAID 7 December 2026.**
Part of the same round. Fixed in `568de66`.

It handed the node's RPC password and the pool's Redis password to `python3`
as positional arguments, world-readable in `/proc/<pid>/cmdline` for the life
of the process — the class v0.1.15 fixed everywhere else and added a gate for,
and the gate could not see these two because they travelled with no flag. The
reporter read them out of a live process. They go through the environment now,
where `/proc/<pid>/environ` is readable only by the process's own user. The
first repair piped them into the heredoc, and the measurement caught it at
once: `python3 -` reads its program from stdin, so the pipe and the heredoc
collided and neither password reached the config — argv clean, file empty, a
worse failure than the one being fixed.

**250 WAM — `solo_gate` ran as root while the release notes said it ran as
nobody, accepted 26 November 2026, PAID 7 December 2026.** Part of the same
round. Fixed in `568de66`.

v0.1.15's notes described that fix as two halves: verify against our own
fingerprint, and run as an unprivileged account. The first shipped. The second
existed nowhere — no `User=`, no `DynamicUser=`, nothing in the script or in
the unit — so every day, on a timer, on a host carrying a mainnet node, it
extracted release tarballs and executed `wamd`, `wam-cli` and `wam-miner` as
root. The fingerprint check means the code is ours, so this was never the
original hole; what was missing is the containment the notes had claimed.

**250 WAM — `verify_supply.py` contradicted the equilibrium the same run
derives, accepted 26 November 2026, PAID 7 December 2026.** Part of the same
round. Fixed in `568de66`.

It printed the treasury sunset from the 120-second block target, in the same
run as the section that derives the equilibrium this chain actually settles
at, which v0.1.15 measured. A tool that contradicts itself inside one run
teaches its reader to believe whichever half he already agreed with. It reads
that figure from the equilibrium the same script computes now.

**250 WAM — `show_vesting.py` accused a chain that matches the published
schedule, accepted 26 November 2026, PAID 7 December 2026.** Part of the same
round. Fixed in `568de66`.

It asserted a flat 400,000 spendable whatever the date, so it reported
problems and exited 1 against a genesis block matching the published schedule
exactly — it could only have passed during the twelve months after September
2027. A verifier that accuses the correct chain teaches its readers to ignore
it. The expectation is derived from the tranches whose unlock date has passed,
which is the same arithmetic the table above it prints.

**250 WAM — the explorer's `renderRandomX` dereferenced optional fields and
blamed the server, accepted 26 November 2026, PAID 7 December 2026.** Part of
the same round. Fixed in `568de66`.

It dereferenced `seedHeight` and `epochBlocks` on the strength of the object
being non-null. The collector copies both verbatim and its design is that
every WAM-specific RPC is optional, so a partial answer made the page throw
inside `refresh()`'s try — and that catch says the dashboard API is
unreachable and blames the server, while the server and the node are both up.
Everything after it never ran, on every six-second poll. Missing numbers print
an em dash now. The same shape in the pool's own dashboard was reported by the
same person twelve days earlier and is settled in the round above; this is the
explorer's copy, which that fix did not reach.

**250 WAM — an empty release body still assembled a complete announcement,
accepted 26 November 2026, PAID 7 December 2026.** Part of the same round.
Fixed in `568de66`.

The title, the links and "Full notes at the link below" were assembled around
nothing, so a wrong announcement carried the same reassurance as a right one —
which is how a release note went out half-written twice. It refuses now,
loudly, and nothing is sent. Two existing tests failed on the change and both
encoded the old behaviour: a fixture with an empty body, and an assertion that
the message ends with a checksum sentence that named nothing. The fixture and
the assertion were corrected rather than the rule weakened.

Yoga Pebriana, who reports as `mpit`, sent a static review of ten findings on
26 November 2026 and nine more reports on 28 November. Most of the first ten
are this project's own fixes found to be partial: three were three days old
when he read them, two of those carried a comment asserting behaviour the code
did not have, and one was a copy of our own file that nothing had ever synced.
The pattern is the same every time — fix the door that was reported, write a
guard covering the file we were thinking about, then write a comment that
becomes the evidence nobody re-checks.

**The rungs below are the ones he was given on 27 November 2026, in writing,
before any of this was published.** Nine of the ten were accepted at 2,800 WAM
in all, and the tenth was not: he found that `verify_release.ps1` still looked
in no subdirectory and at nothing hidden, and Warung Bunda Kanse Bunda had
reported that same check four days earlier. One payment per finding, to
whoever was first, so it is a row in the group above and not a row here. He
was told so at the time, and that it was real and is fixed.

**400 WAM — three published upstream fixes were absent, one of them a remote
crash, accepted 28 November 2026, PAID 7 December 2026.** Fixed in `ceabf21`.
His twelve were paid in three transactions of 462 inputs each, the first being
`bdd9abfc7e37465621370073eb921622d50d12d35571c1e270c4b11040993fd7`.

`docs/ROADMAP.md` has said since launch that WAM inherits Bitcoin Core's
codebase and its vulnerabilities, that a fork which stops merging upstream
fixes becomes dangerous, and that a Core CVE is a WAM CVE until proven
otherwise. Nothing was ever taught to check it. He named three absent advisory
fixes and was right about all three, including the one whose pull request
speaks only of debug logging while its advisory is a remote crash — that fix
was pushed into a refactor already open, which is how judging a fix by its
title misses one. Reading the tree against the whole advisory list afterwards
found eight, and a fourth he had not named was disclosed on the same day as
two that he did.

**On the rung.** He did not discover a vulnerability; he found that the
published fix for one was missing from our tree, which is work this project
promised in writing and did not do. The rung is what the absence left standing
— a node that can be stalled or crashed by somebody who reads the same
advisory — which is the denial-of-service row, and it is the rung this project
gave him five days earlier for the miner capture, in a mail sent before any of
this was published. One payment and not eight, because by this file's own rule
the eight share one root cause: nothing read the list.

**250 WAM — `_orphan` claimed where the block was not, so a block ended in no
state at all, accepted 26 November 2026, PAID 7 December 2026.** One of the
eleven. Fixed in `fbf8c84`.

`_drainMaturing` offers a block stranded in `blocks:maturing` to `_orphan`,
and `_orphan` claimed through a script whose `HDEL` removes from
`blocks:pending`. A block stranded in maturing is not in pending, so the claim
removed nothing, returned 0, and `_orphan` took its "already orphaned by
another run" branch and returned — no orphan record, no fee reversal, no count
— while `_drainMaturing` removed the maturing entry anyway. The block ended in
no state at all, with nothing recording who earned it. The claim is made where
the block is now, with the `LREM` as the token, in the same atom that writes
the evidence, so a death between the two cannot erase a block without
recording it.

**250 WAM — the recovery script had never started, on any config this project
ships, accepted 26 November 2026, PAID 7 December 2026.** One of the eleven.
Fixed in `fbf8c84`.

`resolve_lost_payment.js` read `config.daemon`. Every config this project
ships writes `daemons`, so the value was undefined, the `Daemon` constructor
threw, and the script exited 2 before printing a line — and that script is the
one the pool's own pause banner tells an operator to run when a payment is
lost. His remaining options were to hand-edit redis and delete the journal
entry, which is the sequence that causes the double payment the journal exists
to prevent, or to leave the money lost. Verified by running it.
`scripts/check_pool_config_keys.py` refuses the shape rather than the instance
now: a key the code reads that no config file writes, whose name is one letter
away from a key that is.

**400 WAM — `set_seedhash` with the height left off captured the miner on a
dead key for the epoch, accepted 26 November 2026, PAID 7 December 2026.** One
of the eleven. Fixed in `fbf8c84`.

The height left off parsed as `AsInt(-1)`, skipped the backwards guard, which
tested `at >= 0`, and wrote -1 into `m_announcedSeedHeight`. From that instant
`contradictsAnnouncement` can never fire again, while `m_previousSeed` holds
the pool's real key — so the pool's next honest job carrying that key reads as
a replay and is refused. One frame on plaintext stratum leaves the miner
alive, connected and hashing a key the pool has left behind, for the rest of
the epoch, which is three days, with every share rejected. Sweeping the field
rather than the instance found the identical capture through a height that is
a string, one that is negative and one too large for an int64, so the rule
written is the class: an announcement without a usable height announces
nothing.

**250 WAM — a difficulty below 2^-32 made every hash a share, until the pool
banned the miner, accepted 26 November 2026, PAID 7 December 2026.** One of
the eleven. Fixed in `fbf8c84`.

`mining.set_difficulty` below 2^-32 makes `round(d * 2^32)` zero, and the zero
was clamped up to one — the largest target the function can return — so every
hash is a share and the miner floods the pool until it is banned. Neither this
nor the capture above kills the process, which is why nothing here saw them:
the hostile-line test asks only whether the miner died, and a second harness
now asks what the miner is left mining. It refuses anything below 1e-9 now,
which is not a number invented for the fix but the floor `pool/lib/varDiff.js`
already enforces on both of its branches.

**400 WAM — the phone had no rekey cooldown, and the desktop's deferred rekey
was never ported, accepted 26 November 2026, PAID 7 December 2026.** One of
the ten. Fixed in `3edfa07`.

`miner_jni.cpp` called `SetSeed` on every seed change it was handed, while the
desktop defers for five minutes and publishes the template under the key it
holds. The key rotates about once every three days, so a second change inside
five minutes is a broken pool or somebody on the path, and rebuilding a
RandomX dataset costs a phone its battery as well as its time. The desktop's
logic is there now, deferred seed included.

**250 WAM — a shift of 56 on the phone made every worker duplicate the same
work, accepted 26 November 2026, PAID 7 December 2026.** He split this from
the cooldown himself and it is priced as he split it. Fixed in `3edfa07`.

It shifted a `uint32_t` by `8 * (size - 1 - i)`: at the `extranonce2Size` of 8
a pool may ask for, that is a shift of 56 — undefined, and masked to 24 on
32-bit ARM, so every worker writes the same first byte and they all duplicate
each other's work. `main.cpp` was fixed in the v0.1.15 cycle and this copy was
not, and `check_android_miner.py` could not have caught either half: it diffs
against `miner/src`, and this file has no counterpart there to diff against.
Every source under the phone's tree is now either diffed or declared with the
invariants it must keep.

**250 WAM — a name whose second line was a listed name read as listed, so an
unsigned file passed, accepted 26 November 2026, PAID 7 December 2026.** One
of the eleven. Fixed in `3edfa07`.

The widened unlisted-file walk compared each name with `grep -qxF -- "$f"`.
`grep -F` splits its pattern on newlines, so a two-line name asks whether any
listed line equals line one or line two, and a file whose second line is the
name of a genuine archive matched and was treated as listed. The comment
directly above said that a name carrying a newline cannot match a single
listed line. It was false when it was written. Measured by him against this
script and the real published release: exit 0, "unmodified since it was
signed", with an unsigned file in the directory. The fix is not a better
`grep`: `SHA256SUMS` cannot express such a name unambiguously and a download
carrying one is hostile by construction, so it is unlisted before `grep` is
asked anything.

**250 WAM — the immature write-back guarded on an always-truthy object and had
never run, accepted 26 November 2026, PAID 7 December 2026.** One of the
eleven. Fixed in `fbf8c84`.

It guarded on `whereAccountedFor(hash)`, which returns an object. An object is
always truthy, so the `hset` below it had never once executed and the log line
printed `[object Object]`. The guard meant to stop a resurrection stopped the
write-back with it. The question is whether the field is still in
`blocks:pending`, and that is what it asks now. This fix was three days old
when he reported it.

**250 WAM — `/api/health` gave detail to whoever was behind an nginx that sets
no header, accepted 26 November 2026, PAID 7 December 2026.** One of the
eleven. Fixed in `3edfa07`.

Detail was given to a caller whose socket address is the loopback, unless a
forwarded header said there was a proxy. Behind an nginx that does not set
`X-Forwarded-For` — which is nginx's default — there is no header, the socket
is `127.0.0.1`, and the connection count and the resident memory went to
whoever was on the other side. Two earlier fixes each narrowed that condition.
The condition is the fault: when `apiBind` is `127.0.0.1` a remote caller can
only arrive through a local proxy, so a loopback socket is exactly as likely
to be a stranger as the operator, and nothing in the request separates them. A
rule that cannot be decided correctly should not be decided at all, so detail
is opt-in through `apiHealthDetail` now and nothing else grants it.

**250 WAM — the password was off the child's command line and still on the
parent's, accepted 26 November 2026, PAID 7 December 2026.** One of the
eleven. Fixed in `7eaff54`.

The 13 November fix moved the RPC password out of the `wam-cli` child's argv
and onto its stdin, and the guard written that week has held that down:
nothing in this repository builds a child command line with a password in it.
The parent was never looked at. `import_founder_key.sh` parses `--rpcpassword`
into a shell variable and `treasury_spend.py` declares it as an option, so
whatever the operator types sits in that process's own world-readable
`/proc/<pid>/cmdline` for as long as a founder-key import or a treasury spend
runs — two of the moments when somebody might be watching. The flag is not
taken away, because a command somebody has written down has to keep working;
`WAM_RPCPASSWORD` is the way that needs no command line, and asking the same
question of every script found two more he had not named.

**250 WAM — `redis-cli -a` is a different tool, and the guard knew one flag,
accepted 27 November 2026, PAID 7 December 2026.** Sent two days after the
round above, in a hunt of eight reports. Fixed in `1e41633`.

The guard passed the tree while `redis-cli -a "$P"` stood in
`scripts/sweep_pool_fee.py`, because the string `rpcpassword` was not in it.
That was the fourth report in six days, and the fourth patch adding one more
spelling of one flag, and not one of the four — ours least of all — had asked
the general question, which is one line long: does any command line in this
repository carry a value that could be a secret? He asked for exactly that in
his own remediation, and sweeping the class found three more that nobody had
reported, one of them a live systemd unit carrying `-rpcuser=t -rpcpassword=t`
on a host beside a README that says of its neighbour that the unit used to
pass exactly that and carries no secret now — the same mistake found once,
fixed in the unit in front of the person who found it, and left standing in
the one beside it. The guard carries a catalogue of tools and the flags that
take a secret now, across every script in the repository rather than a
hand-written list of directories, and
`scripts/test/test_argv_secret_catalogue.py` plants a live command line for
each catalogue entry and requires a refusal for every one, next to eleven
shapes that must stay quiet.

**400 WAM — a branch we are not on could evict the seed of the chain we are,
accepted 26 November 2026, PAID 7 December 2026.** Reported by Doms99, with
the functional test that is now `test/functional/feature_wam_seed_thrash.py`.
Fixed in `c3cda20`. Paid in one transaction of 162 inputs,
`65363e122df1176dd89838b6c4ad6cc700679da62d5b280f37d826bf1215986f`.

A block's RandomX seed is a property of the branch being verified:
`GetRandomXSeedHash` walks the ancestors of the previous block to the seed
height on that branch. So two competing blocks at an epoch-boundary height,
both forks extended past the lag, are two extra live seeds. The verification
cache held two entries on a plain LRU, so rotating valid headers across three
seeds evicted a context on every header — and each miss is a full
`randomx_init_cache` inside `ContextualCheckBlockHeader` with `cs_main` held,
so what stalls is the node and not one connection thread. Measured by him: 8
honest headers on one seed cost 1 initialisation and 50 ms each; 24 headers
rotating 3 seeds cost 24 initialisations and 745 ms each; and
`getblocktemplate` against the busy node took 0.60 s where an idle one answers
in 1 ms. Neither existing defence applies, because valid headers discourage
nobody and the presync chokepoint only covers unvouched headers.

The fix pins the two seeds the active chain legitimately needs rather than
enlarging the cache. Each context is 256 MiB, so going from two to four would
make an epoch boundary cost a further gigabyte on the smallest host this
project runs, kill our own node at the next key rotation, and price out every
stranger on a 2 GB VPS — while a third seed costs an attacker one block at the
boundary. Making us initialise costs him work, and holding what he sent costs
us no memory at all. The two seeds are derived from the consensus rule rather
than chosen, so they stay correct on a network with a shorter epoch and will
still be two when this chain is a thousand times larger.


**1,000 WAM — the pool API leak, accepted 13 September 2026, unpaid.** Three of
four `/api/*` endpoints returned every miner's full payout address while the
pool's own page said otherwise. Fixed at the response boundary in
`pool/lib/api.js`; held down by `pool/test/api-redaction.test.js`.

When each is paid, the amount, the reason for the amount and the transaction id
are published here, and nothing is announced before it exists.

Alongside it, and worth more in most cases: a real answer from someone who
read your report, credit by name in the release notes, and a fix.

For anything that affects consensus or funds, the fix is written and tested
before it is described publicly. Once it is released, the report is published
in full, including the timeline and the name of whoever found it.

## Scope

This repository: the node (`src/`), the reference miner (`miner/`), the mining
pool (`pool/`), the explorer (`explorer/`), and the tooling in `scripts/`.

WAM is a fork of Bitcoin Core v28.1. A vulnerability in unmodified upstream code
should go to [Bitcoin Core's security process](https://bitcoincore.org/en/contact/)
first — they maintain it, and every fork including this one benefits from
disclosure to them. Send it here too if you believe WAM's changes make it worse.

## The signing key

Its fingerprint goes here — on this line, in this file, in this repository,
and in no other place:

```
AA28 623B 0341 DC69 A4B2  AC63 F9C1 D8B0 BA7C 5A61
```

```
WAM Coin (release signing) <wam.coin.official@proton.me>
RSA 4096 · created 2026-09-03 · expires 2031-09-02
```

The public key is [SIGNING-KEY.asc](SIGNING-KEY.asc) in this repository.

**Anyone quoting a WAM fingerprint from anywhere other than this file is
quoting an invention.** Not from an email, not from a chat message, not from a
forum post, and not from a copy of this repository hosted somewhere else.
Check it at https://wamcoin.org/security/, over HTTPS, on a domain this
project controls -- not on a service that can take it away.

### What it signs, and what that is worth

Every release carries `SHA256SUMS` and `SHA256SUMS.asc`. The first lists the
hash of each file; the second is a signature over that list.

A checksum file on its own protects against a corrupted download and nothing
else: whoever can replace the binary can replace the list beside it, and both
will agree. The signature is what a stranger cannot forge without this key.

To check a download:

```
gpg --import SIGNING-KEY.asc
gpg --verify SHA256SUMS.asc SHA256SUMS
curl -LO https://wamcoin.org/downloads/v0.1.18/SHA256SUMS.asc
# the checker and the key come from the repository, not from the host they check
curl -LO https://gitlab.com/WAMCoin/wam-coin/-/raw/main/scripts/verify_release.sh
curl -LO https://gitlab.com/WAMCoin/wam-coin/-/raw/main/SIGNING-KEY.asc
bash verify_release.sh .
```

or run [scripts/verify_release.sh](scripts/verify_release.sh), which does the
three and refuses to say "ok" unless all three pass.

`gpg --verify` printing `Good signature` with a `WARNING: This key is not
certified with a trusted signature` is the normal and expected result. It
means the signature is genuine and that you have not personally vouched for
the key — which nobody should, on first contact. The fingerprint above is what
you check instead.

### The key is not on any server this project runs

It was generated on the founder's own machine and exists in two places: that
machine, and an offline backup. No node, no seed, no pool and no build server
has ever held it. A server that is compromised cannot be used to sign a
release, which is the entire point of keeping it off them.

A revocation certificate was created in the same session and is stored apart
from the key. If this fingerprint ever changes, or a revocation is published,
treat every release signed after that moment as untrusted until this file
says otherwise.

### CHANNELS.txt

[CHANNELS.txt](CHANNELS.txt) lists the project's official channels, and a list
of accounts that vouch for each other is only as strong as the weakest of
them: take one, repoint it at three impostors, and the mutual linking now
argues *for* the attacker. A detached signature over CHANNELS.txt removes
that. The reader stops needing to trust any account and only needs the one
fingerprint above.

## PGP mail

Mail is accepted in plain text. The key above is for signing releases; if you
need to encrypt a report before sending it, say so in a first message with no
details.

---

*This file is revised whenever a finding is accepted, a classification is
decided or a payment is made, so a date written here by hand goes stale
between one report and the next — it said 2026-08-11 for three months while
the file was being rewritten underneath it. The date of the last change is in
the repository and cannot drift from it:*

```bash
git log -1 --date=short --format=%ad -- SECURITY.md
```
