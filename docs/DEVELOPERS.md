# Build on WAM

WAM is free software under the MIT licence, the same as Bitcoin Core. You may
take it, change it, run it, publish what you make of it, and sell it. You need
nobody's permission for that, ours included. The licence asks for one thing: that
its text, the file [COPYING](../COPYING), goes with every copy.

## What is open to you

**Your own copy.** Fork the repository on
[GitLab](https://gitlab.com/WAMCoin/wam-coin),
[GitHub](https://github.com/WAMcoin-official/wamcore) or
[Gitea](https://gitea.com/WAMCoin/wam-coin), or keep it on your own disk. The
three are the same, commit for commit.

**Your own build.** Publish it under your own name, signed with your own key.
Say that it is yours, so that nobody takes it for ours.

**Your own service.** Run a node, a [pool](POOL_OPERATOR.md), an explorer or an
Electrum server. There is nothing to register and nobody to ask.

**Your own program.** The node answers the same calls as Bitcoin Core v28.1, so
what speaks to Bitcoin can be taught to speak to WAM. The numbers it needs are
on [one page](LISTING_PACKAGE.md).

One thing nobody can do alone, and neither can we: change the rules of the
chain. The 22,000,000 cap, the halving, the founder's lock, the treasury rule
and RandomX are checked by every node in every block. A version with other
rules is another coin.

## Where to begin

On Ubuntu 22.04 or 24.04:

```bash
git clone https://gitlab.com/WAMCoin/wam-coin.git && cd wam-coin
./install.sh --build-only
```

Then a private chain on your own machine. Nobody else is on it, its coins are
worth nothing, and a block comes when you ask for one:

```bash
wamd -regtest -daemon
wam-cli -regtest -rpcwait createwallet dev
wam-cli -regtest -generate 101
wam-cli -regtest getbalance
```

The last line answers `47.50000000`: your first block, less the treasury's 2.5,
ready to spend after a hundred more. `wam-cli -regtest stop` ends it.

Then read, in this order:

1. `python3 scripts/patch_upstream.py --list` prints every change WAM makes to
   Bitcoin Core, and why. It takes a quarter of an hour, and then you know what
   this coin is.
2. [CONTRIBUTING.md](../CONTRIBUTING.md): how the source is put together, and
   what a change has to pass.
3. [BUILD.md](BUILD.md): building each program.
4. [ROADMAP.md](ROADMAP.md): where this goes.

## Work that is paid

The treasury pays for work that makes WAM easier to use, to mine and to build
on. [The list](#the-list) names the pieces and what each one is paid. The amount
is for the finished piece, however long it takes you.

**The list is a beginning, not a limit.** You want to build something else that
is useful to WAM? That is open too. Tell us what it is before you begin, and we
agree on the amount.

**Take it.** Say which piece you want, in an
[issue](https://gitlab.com/WAMCoin/wam-coin/-/work_items) or on
[Discord](https://discord.gg/Gxvmrjy9Qb). One piece goes to one person, or one
team, and nobody holds two at a time. We write here that it is taken.

**Show it.** Something every two weeks, even if it is half done. After two weeks
of silence the piece is open again.

**Finish it.** It is finished when it does what its entry says, on our machine
as well as on yours, and when it is merged here, or published under an open
licence if it belongs to another project. Use the tools you like, and be ready
to explain every line.

**Be paid.** On the Friday after. Send your WAM address to WAM Core on Discord,
in a private message. The payment is published in [the ledger](TREASURY_LEDGER.md)
with your name, what you built and the amount. The name is required. No identity
document is.

The amounts can change. They fall by half when the block reward does, because
the treasury then receives half as much. A piece you have already taken keeps
its amount.

Work that was not agreed on before it began is welcome, and it is not paid. Nor
does the treasury pay for a change to the rules of the chain, for being listed
anywhere, or for translation.

A security hole is another matter. It goes to us in private, and it has
[its own table](../SECURITY.md).

## The list

A piece with no name beside it is open.

| Work | What it gives | WAM |
|---|---|---|
| [A payment gateway for shops](#a-payment-gateway-for-shops) | a shop can take payment in WAM | 1,000 |
| [The first four shops](#the-first-four-shops) | real shops that sell with that gateway | 500 each |
| [A light wallet for the computer](#a-light-wallet-for-the-computer) | it opens without downloading the chain | 2,000 |
| [Mining with one button](#mining-with-one-button) | anybody can mine without typing a command | 1,500 |
| [XMRig mines WAM](#xmrig-mines-wam) | people mine with the program they already have | 1,500 |
| [Addresses in the explorer](#addresses-in-the-explorer) | anybody can look up what an address has received | 1,000 |
| [A map of the network](#a-map-of-the-network) | how many nodes there are, and in which countries | 800 |
| [An installer for Windows](#an-installer-for-windows) | the wallet installs like any other program | 500 |
| [A node in one command](#a-node-in-one-command) | a node runs on any server, with Docker | 400 |
| [Libraries for programmers](#libraries-for-programmers) | WAM in JavaScript and in Python | 400 |
| [WAM in winget and Homebrew](#wam-in-winget-and-homebrew) | install it and update it by its name | 200 |
| [A first small piece](#a-first-small-piece) | a day's work, to get to know the code | 100 |
| [A pool nobody owns](#a-pool-nobody-owns) | every block pays its miners directly | agreed on first |

Two pieces are not code. A coin lives where people know it and use it:

| Work | What it gives | WAM |
|---|---|---|
| [A guide, or a video](#a-guide-or-a-video) | it teaches one thing, from beginning to end | 200 |
| [A group in your city, or in your language](#a-group-in-your-city-or-in-your-language) | people who mine, run nodes or build together | 1,000 |

### A payment gateway for shops

You buy something in an online shop, and at the end you choose to pay in WAM.
The page shows a code and an amount. You scan the code with your wallet and
send. The shop sees the payment arrive, and sends you what you bought. The
program that does this for the shop is called a payment gateway. Without one, a
shop has to give out an address by hand and watch its wallet.

[BTCPay Server](https://btcpayserver.org) is such a gateway. It is free software
that the shop runs for itself: the coins go from the buyer straight to the
shop's own wallet, with no company in between. It works with shops made in
WooCommerce, and as a till on a tablet. It does not know WAM yet, and three
steps are left:

1. the few lines that
   [NBXplorer](https://github.com/btcpayserver/NBXplorer/blob/master/CONTRIBUTING.md)
   asks for. NBitcoin, the library under both, has known WAM since
   NBitcoin.Altcoins 6.0.15;
2. a [plugin](https://docs.btcpayserver.org/Development/Altcoins/), which is how
   BTCPay takes a new coin;
3. a recipe for Docker, so that a shop can run a WAM node beside it.

Finished when, on a private chain, a shop makes an order in WAM, the buyer scans
the code and pays, and the order counts as paid after as many blocks as the shop
has chosen. The shop writes its own price. A guide takes the owner of a shop
through every step, the plugin is public, and all three steps have been offered
to those projects.

### The first four shops

This piece follows the one above. The gateway is a tool, and a tool is worth
something once somebody uses it. When it works, 500 WAM go to whoever brings a
shop that sells with it, and that holds for each of the first four shops. You do
not have to be the one who built the gateway, and you do not have to be a
programmer.

You find the shop, set the gateway up together with its owner, and show them how
it is used. The 500 are for that work, and they are yours. The shop is paid
nothing for it: we pay nobody to accept WAM.

Finished when the shop has sold something for WAM on the real network, and we
have bought something there ourselves. It has to be a real shop. It was selling
to people before it took WAM, and it belongs neither to us nor to you.

### A light wallet for the computer

The wallet we publish is a whole node. It downloads every block and checks it,
which is the safest way, and the first time it takes a while. A light wallet
keeps your keys on your computer and asks a server for the rest, so it opens in
seconds. [Electrum](https://electrum.org) is such a wallet for Bitcoin. It is
free software, and other coins have made their own from it. The servers it needs
are already running for WAM.

Finished when it runs on Windows, Linux and macOS under WAM's name and icon,
makes a wallet and brings it back from its words, receives and sends WAM, checks
the proof of work of the blocks it is told about with RandomX, and knows more
than one server, in different hands.

### Mining with one button

Today you open a terminal and type [several commands](MINE.md), and many people
stop there. This is a window instead: a button that starts, the same button
stops, and you see what you have found.

Finished when somebody who has never opened a terminal can install it on Windows
and mine, alone on their own node or on a pool they type in. It shows the speed,
and the blocks or shares found. It runs the node and the miner that we publish,
and checks their signature first. It mines only after the button is pressed.
Taking it off the computer leaves the wallet where it is.

### XMRig mines WAM

Many people who mine with a processor already run [XMRig](https://xmrig.com). It
knows RandomX, but it looks for the nonce at byte 39 of the header, where Monero
keeps it. WAM has Bitcoin's header of 80 bytes, with the nonce at byte 76. XMRig
already mines one coin with that header, Raptoreum, and speaks Bitcoin's stratum
to its pools. So both halves are there, and nobody has joined them.
What a WAM pool sends is written at the top of
[stratumServer.js](../pool/lib/stratumServer.js).

Finished when a public branch of XMRig builds on Linux and Windows and mines on
a WAM pool, its shares are accepted before and after the RandomX key changes,
and the change has been offered to XMRig. What they answer is theirs. On a
private chain the key changes every 64 blocks, so you can watch it happen.

### Addresses in the explorer

The [explorer](../explorer/README.md) finds a block or a transaction. It does
not find an address, so nobody can look up their own payments in it. The node
keeps no index of addresses. An Electrum server does, and one can stand beside
the explorer.

Finished when an address shows its balance and its transactions, a wrong one
gets a clear answer, the limit on requests covers the new page too, there are
tests for it, and the explorer still needs no npm package.

### A map of the network

How many nodes does WAM have, in how many countries, and which versions do they
run? The explorer shows only what its own node is connected to. For Bitcoin,
[Bitnodes](https://bitnodes.io) asks every node it finds for the others it
knows, and so it sees them all.

Finished when a program does the same for WAM, and asks each node at most once
an hour. A page shows how many answered, their versions and their countries, and
the power of the network from the first block to today. It never shows the
address of a node, because that is somebody's home. Anybody can run it on a
server of their own, and there are tests for it.

### An installer for Windows

The wallet for Windows is a zip file. You unpack it, and every new version is
one more folder. Bitcoin Core has a recipe for an installer, `share/setup.nsi.in`,
and in our tree it still carries Bitcoin's names: it would put WAM in a folder
called Bitcoin.

Finished when it is built on Linux with the other Windows files, carries WAM's
name and icon, puts a new version in the place of the old one, and can be
removed again. None of this may touch the folder that holds the wallet.

### A node in one command

A recipe for Docker: one command, and a node is running and syncing. There is
none in the repository, and the payment gateway needs one too.

Finished when it takes our signed release and stops if the signature is wrong,
the node runs as an ordinary user, the chain outlives the container, the RPC
port is closed to the outside, and a test in the repository shows all of that.

### Libraries for programmers

A program in C# finds WAM ready in NBitcoin. In JavaScript and in Python
everybody starts by copying the address prefixes and the ports by hand, and a
prefix copied wrong sends coins nowhere.

Finished when a small package for each language is public, on npm and on PyPI. It
makes and checks every kind of WAM address and answers as the node does, a
payment signed with it is accepted on a private chain, and an example of ten
lines shows how to use it.

### WAM in winget and Homebrew

On Windows `winget install`, and on a Mac `brew install`, fetch a program by its
name, check it, and update it later. Neither of them knows WAM.

Finished when our own signed files install, update and come off again that way on
both, and a new release needs no more than its number and its checksums. If the
main list of Homebrew does not take a program this young, a list of our own is
enough.

### A first small piece

You are new here? Begin with something that fits in a day. Three are waiting:

- Pressing Tab completes the commands of `wam-cli` in the terminal. Bitcoin Core
  has this, and in our tree it still answers to Bitcoin's name.
- `man wamd` and `man wam-cli` open a manual page. Our files carry none.
- The wallet has an entry and an icon in the menu of a Linux desktop. Today you
  start it from the folder it was unpacked in.

You found another one? Tell us first, as with everything here.

### A pool nobody owns

An ordinary pool is not what is meant. Ours is [open](POOL_OPERATOR.md), and
whoever has a server can run a copy of it. Such a pool holds its miners' coins
until it pays them, the miners trust whoever runs it, and when its server stops,
it stops. [P2Pool](https://github.com/SChernykh/p2pool) does without that for
Monero: the miners keep a small chain of shares among themselves, and every
block pays all of them directly. WAM allows the same. The first transaction of a
block has to pay the treasury its share, and may divide the rest among as many
addresses as it likes.

Finished when, on a private chain, several miners with no server between them
find blocks that pay each of them by the work done, a node that lies about its
work is refused, and it runs on Linux and Windows. We agree on the amount with
whoever takes it, before they begin.

### A guide, or a video

It teaches one thing, and teaches it right: how to mine, how to open a wallet and
keep a copy of it, how to run a node. In any language, and in your own words.
Say first which one you want to make, so that two people do not make the same.

Finished when somebody who has never done it follows it to the end and it works,
and when it is open to everybody. Whoever is paid for a guide or a video says so
in it. One of our own pages in another language is a translation, and is not
paid.

### A group in your city, or in your language

People who meet, in a room or in a chat, to mine, to run nodes or to build on
WAM. A group of programmers is one too.

Finished when, three months after it began, it is still alive: people ask and
answer there, and at least five of them mine, run a node or build. We come and
see. Nobody is paid for a number of members, followers or likes, or for a word
about the price.
