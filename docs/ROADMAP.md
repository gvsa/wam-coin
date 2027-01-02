# WAM Coin: where it stands and where it goes

The plan that led to the launch on 15 September 2026 has been carried out. It is
kept in the history of this file, and what the rehearsals found is in
[REHEARSALS.md](REHEARSALS.md). This page is about what comes after.

## Where it stands

The chain has run since 15 September 2026. The node, the wallet and the miner
are published for Linux, Windows and macOS, signed. The pool and the explorer
are here for anybody to run. WAM is in SatoshiLabs' registry, in the NBitcoin
library and in the GLEEC wallet, and it is swapped there against other coins
with no company in between. Pools, seeds and Electrum servers are run by people
outside this project too.

## Where it goes

In this order.

**A network that does not need us.** Nobody should be able to stop this chain by
switching off one machine or one company's servers, ours included. That means
pools, seeds, explorers and Electrum servers in many hands, and source code that
a stranger can build, change and publish without asking.

**More machines that can join.** ARM computers, and the mining program that many
people already have.

**More that can be done with it.** An explorer that finds addresses, a shop that
takes WAM into its own wallet, a pool nobody owns.

**The node apart from the tools.** The node changes rarely, and on purpose. What
stands around it should be free to move as soon as it is ready. Decision 4 below
says why.

This work is open to anybody, and the treasury pays for much of it:
[Build on WAM](DEVELOPERS.md) has the list.

No dates are promised here. A release goes out after it has been attacked in
[the laboratory](https://gitlab.com/WAMCoin/wam-lab) and has held.

## Decisions in force

### 1. What will not change

The cap of 22,000,000, the halving every 200,000 blocks, the founder's reserve
locked by the genesis block and released from 2027 to 2031, the treasury's 5%
until block 400,000, and RandomX. No coins are sold, no fee is paid to be listed
anywhere, and no page of ours names a price.

### 2. Value does not arrive before the hashrate that defends it

Decided by the founder on 6 September 2026, against an earlier idea of his own:
to give WAM a price from the first day by accepting it across the companies he
owns.

A proof-of-work chain is defended by its hash rate and by nothing else. Value
can arrive in a day, and hash rate takes its time. In between there is a window
in which a coin is worth taking and not worth defending, and that is where small
chains die. So there is no manufactured demand and no artificial price, and
there is one rule, checked with a number before any decision:

**What we put on the chain stays below what an attack on it costs.**

What holds the line meanwhile is the depth of confirmation. It is set by the
amount, and the table is in section 9 of [the listing package](LISTING_PACKAGE.md).

### 3. The uncomfortable numbers are published by us first

The founder's reserve and the treasury together are 12.50% of the cap, and on
launch day none of it could be spent. The limits of this design are in
[the whitepaper](../WHITEPAPER.md), section 8. Every payment out of the treasury
is in [its ledger](TREASURY_LEDGER.md). Every finding we have paid for is on
[the security page](../SECURITY.md), with the name of whoever found it.

### 4. The node moves rarely, the tools move when they are ready

Decided by the founder on 16 October 2026: a release should carry something the
software can now do, and not only a list of what it had wrong. What raises a
coin is the software built around it.

The node is another matter. It is consensus software that strangers run, and
Bitcoin Core ships it about twice a year, because a chain that moves slowly has
fewer chances to disagree about which blocks are valid.

Today everything leaves under one version number, so improving a tool means a
release of the node as well. Taking the two apart is the work:

| what | how often |
|---|---|
| the node, which is consensus | rarely, and deliberately |
| miner, wallet, pool, explorer, tools, site | whenever each is ready |

One question decides what is worth building: *does it let somebody outside do
something they could not do before, without asking us?*

### 5. A Bitcoin Core vulnerability is ours until proven otherwise

WAM inherits Core's codebase and its vulnerabilities. A fork that stops merging
upstream fixes becomes dangerous over time. Subscribe to the security
announcements and treat a Core CVE as a WAM CVE until proven otherwise.

`scripts/check_upstream_cves.py` holds every advisory Bitcoin Core has published
against the tree we build from.

### 6. Listings follow use, and none is bought

WAM settles by atomic swap: both coins move, or neither does, and nobody holds
them in between. Venues of that kind need no bridge, no wrapped token and no
deposit with a company. WAM has been in the GLEEC registry since 22 September
2026. An exchange that wants a fee for a listing does not get one from us.

### 7. Platforms

RandomX was chosen so that an ordinary computer can compete, and most ordinary
computers run Windows. A platform we leave out is hash rate this chain does not
have. So a release is built for Linux, Windows and macOS, all three, or it does
not go out.

- **Linux:** x86-64, built on Ubuntu 22.04. The same script builds the
  programs [for ARM](BUILD.md#10-building-for-linux-on-arm).
- **Windows:** x86-64. Windows Defender may stop the miner, because a program
  that opens a connection and uses every core looks like the ones that mine in
  secret. [MINE.md](MINE.md#windows) says what to do.
- **macOS:** Apple Silicon. Apple has not notarised the files, and
  [MINE.md](MINE.md) gives the one command that lets them run. On an Intel Mac,
  build from source.
