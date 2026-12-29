# Treasury ledger

Every coin that leaves the treasury, with the amount, the reason and the
transaction id. Nothing else belongs here and nothing is left out of it.

`docs/TREASURY_CUSTODY.md` promised this and named what it must contain:
*every sweep: the transaction id, the amount, the resulting balance · monthly:
what was spent and on what, in one short note · never: a key, a descriptor, or
a photograph of any part of either.*

**The address, so nothing here needs to be taken on trust:**

    WdMMqW1DcgWZ6HtyJuEMdce6QkKg4raGmE

Check any line below against your own node:

    wam-cli getrawtransaction <txid> true
    wam-cli scantxoutset start '["addr(WdMMqW1DcgWZ6HtyJuEMdce6QkKg4raGmE)"]'

The second command answers with the balance as the chain holds it. If it
disagrees with the last line of this table, this file is wrong and the chain
is right.

---

## The arithmetic anyone can repeat

Consensus rule WAM-1 pays the treasury 5% of the block subsidy — 2.5 WAM per
block at the current subsidy — once per block, for heights 1 to 400,000. So
the balance at any height is:

    2.5 × height  −  (every amount below + every fee below)
                  +  666.49347736   (see "Money that arrived", below)

The fee has a column of its own because a spend costs the treasury what it
sent *and* what it paid to send it. A fee left out of the arithmetic is a
number this file cannot be checked against, which defeats the point of it.

At height 57,308 that is `2.5 × 57308 − 62,100.00000000 − 0.73942960 +
666.49347736 = 81,835.75404776`, which is what `scantxoutset` returns, in
32,797 unspent outputs. Two independent routes to the same number, to the
last decimal place.

## Money that arrived

The third term is not income this project arranged, and the equation above
did not have it until 20 November 2026. For two months it read
`2.5 × height − spends`, and that was true until somebody started mining
into the treasury.

**666.49347736 WAM, in 372 payout batches.** Every satoshi of it was paid by
this project's own mining pool to a miner who had authorized with the
treasury address as their payout address. The pool's records and the chain
agree on the figure exactly: `wam-main:paid` held 66649347736 satoshi for
that address, and the chain holds exactly that much more than the spends
account for.

Nobody arranged it and nobody can say which of two things it was. A
deliberate gift, or — likelier — somebody who copied the address off
wamcoin.org/security, where it is printed beside the command for checking
its balance, and took it for the pool's own address. On that reading they
mined for weeks, were paid nothing, and nothing anywhere told them so. The
pool knows only an address; it has no name for them.

**It has stopped.** Since 19 November 2026 the pool refuses the treasury
address at `mining.authorize` and says why, so no one can lose their work
that way again. The figure above is therefore closed and will not grow. If
it ever does, `scripts/check_treasury_ledger.py` fails, which is how this
was found in the first place: it reported the chain holding 666.49347736
more than the ledger accounted for, which reads as a spend recorded twice.
Every row below was then checked against the chain, each one's net effect on
the treasury equalling its amount plus its fee, with every input
treasury-owned. The rows were right. The equation was short a term.

---

## Spends

| date | amount | fee | to | reason | txid |
|---|---|---|---|---|---|
| 2026-09-22 | **500.00000000 WAM** | `0.00599480` | `WgsySSWQr1tRyjwj3S53XbiVz9yEUCCK9t` | Coin for an atomic-swap test on GLEEC PR #2034, at the maintainer's own request. Not a listing fee: none was asked for and none was paid, and the decision to merge is his. | txid `ac06a7af6d87eed56fda28898e483d67b1033365f4d5f744e59ec5f80b5f0605` |
| 2026-10-01 | **10.00000000 WAM** | `0.00019320` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Security bounty to chovy, accepted 16 September 2026: the pool accounting finding — the same pending block could mature more than once, crediting miner balances twice out of the operator's own wallet, plus two further manifestations of the same fault. Classified at 10,000 WAM under the tiers published at the time. Paid in nine transactions because consensus pays the treasury 2.5 WAM per block, so its balance is thousands of small outputs: 10,000 in one transaction would be about 4,000 inputs and 590 KB, six times the standard size limit, which no node would relay. 1 of 9 — the test payment, sent first and confirmed received before the rest. | txid `871e0f9e6e431ba2bae5a35777a8f739c83b8ceafc55a4fe94c5317a3262b5bd` |
| 2026-10-01 | **1248.75000000 WAM** | `0.01484520` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Same bounty, 2 of 9. | txid `a52d1d2f77ca2160d3126aaa41d1dc2a3ede4d23acf6661f0d7cd51b58b69f51` |
| 2026-10-01 | **1248.75000000 WAM** | `0.01484520` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Same bounty, 3 of 9. | txid `7f34f4e1e07e01b12595a6d74bf511003f06422d2e26e1b51a04948840d3f1d4` |
| 2026-10-01 | **1248.75000000 WAM** | `0.01484520` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Same bounty, 4 of 9. | txid `b0031f8c0ee779e2d2d4a20d30c763b0b482d6b7b3c55386264395eec78a13af` |
| 2026-10-01 | **1248.75000000 WAM** | `0.01484520` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Same bounty, 5 of 9. | txid `1692852e9ce0063b77b1ec81924017dfce1406fda5a68cb80e70c57196b39899` |
| 2026-10-01 | **1248.75000000 WAM** | `0.01484520` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Same bounty, 6 of 9. | txid `390d112403b914545f721d4328b032c7ae2d7a019ff7b96948ca7da16575e9fc` |
| 2026-10-01 | **1248.75000000 WAM** | `0.01484520` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Same bounty, 7 of 9. | txid `1bfef00cf093fdbdfb04e23f3d2c2ed261fec4160db06a09598117425501ca04` |
| 2026-10-01 | **1248.75000000 WAM** | `0.01484520` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Same bounty, 8 of 9. | txid `e8ace6f3a2a951e24be887d7a10b8773e9b4269e4911dd5ce43256d95029a666` |
| 2026-10-02 | **1248.75000000 WAM** | `0.01484520` | `WcQCFiCzwikQTTmPeafn73e3asC32ofyLr` | Same bounty, 9 of 9. | txid `7c87c49a9bd35d0b75d4271febb3cb864d104068285bafbc4ab8f6b59ae19fa3` |
| 2026-10-11 | **10.00000000 WAM** | `0.00019320` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Security bounty to Alboy, findings WAM-F5 and WAM-F6, accepted 11 October 2026. WAM-F5 is the pool crediting one RandomX solution once per live job instead of once; WAM-F6 is a consensus field that no network assigned, read in three consensus paths. Classified at 10,000 WAM for WAM-F5 under the published tiers. WAM-F6 sits in the hardening rung at 250 WAM and has not been claimed. 1 of 9 — the test payment, sent first and confirmed received before the rest. | txid `a2754907f887e65bbafffed62564e5ac4848962e99afad6a01760be1011b54b0` |
| 2026-10-11 | **1248.75000000 WAM** | `0.01484520` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Same bounty, 2 of 9. | txid `ccd6de28e9b31a2e209749250736729ad04205a05152f97cf4506ac9ce60d3be` |
| 2026-10-11 | **1248.75000000 WAM** | `0.01481560` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Same bounty, 3 of 9. | txid `38fb1bc2156e0b89dd50f8a33a8011ce578147d3b3351c7b4b45d87a7a2acfa7` |
| 2026-10-11 | **1248.75000000 WAM** | `0.01484520` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Same bounty, 4 of 9. | txid `1f9cce2a6f7673776fcb9d00c224fafd1a7ab316ed1d830a997d178bc15371b6` |
| 2026-10-11 | **1248.75000000 WAM** | `0.01484520` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Same bounty, 5 of 9. | txid `f45a75635195a6acbe035038bedff52d9264ca52b2ac4dc0d751bdcc181901ff` |
| 2026-10-11 | **1248.75000000 WAM** | `0.01484520` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Same bounty, 6 of 9. | txid `2570f0c5799ce0aa010942c8427db500ed6c2f988311797876b0227b45eb2535` |
| 2026-10-11 | **1248.75000000 WAM** | `0.01484520` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Same bounty, 7 of 9. | txid `0495e63eaeb38e1e5992c9501fe13a4ff45ef8edc9ecff078c3670c8d9d4d61b` |
| 2026-10-11 | **1248.75000000 WAM** | `0.01484520` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Same bounty, 8 of 9. | txid `7436e0bd60b0374df73e600959d47c7d3481dac60a40f0ac03560a833d0f9efc` |
| 2026-10-11 | **1248.75000000 WAM** | `0.01484520` | `WZSY6XFjmsef7Xb2E7DLhnkeU44bYyTLrA` | Same bounty, 9 of 9. | txid `b5d7710f76e7f247625cd04da5b1e7a3dc5c64f454f7bcf05dbcec7c2d851266` |
| 2026-10-13 | **1000.00000000 WAM** | `0.01191480` | `wam1q03z5vzzkz03a5nq986y9n49u6ku28rvcw5p0mz` | Security bounty to Smooth Jazz Crypto (@smoothjazcrypto), accepted 12 October 2026: the pool deleted a matured block from its pending state before writing any durable record of it, and the round's shares are deleted when that state is written — so an interruption between the two destroyed the only surviving statement of what each miner was owed. Classified at 1,000 WAM under the denial-of-service rung, as a judgement: the mechanism is the credit ledger, the impact is one block in a window no attacker can cause. One transaction, 402 inputs. | txid `867bffa18cafda9a82349125a2c1e15828a095ffe584b44dfa63d90d722dab70` |
| 2026-10-15 | **250.00000000 WAM** | `0.00303480` | `WRRXkrgxGkhePeBgFf4Xn1LYP8HfGKPzGh` | Security bounty to ahten (@ahteen66), accepted 15 October 2026: `addressToScript` in `pool/lib/util.js` tested whether an address looked like bech32 before trying to decode it as base58, so about one valid base58 address in twenty was refused as a segwit address for another chain -- including this treasury address itself, which decodes cleanly as version 73. A miner whose address matched was disconnected at `mining.authorize`; an operator whose `poolAddress` matched could not start his pool. No funds were at risk. The same fault had been fixed in the miner on 19 September and the pool was never updated with it. Classified at 250, the hardening rung, which is where the reporter classified it. One transaction of 102 inputs, in block 21,114. | txid `2ba6139518819ffeee0a15d4075680f04fa00a4730859cbe206ea4b1c57c2d12` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01221080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Security bounty to bobbyning, accepted 7 November 2026: the pool broadcast a payment, wrote its in-flight marker, and then committed the balance decrements in an ioredis pipeline — whose `exec()` resolves with the per-command error rather than throwing it. A failed commit therefore left every balance standing, nothing paused, and the next run ten minutes later paid the same miners again from the same balances. The marker written for exactly this was read in one place, `startupReconcile`, so it only ever spoke after a restart. Classified at 10,000 WAM under the published tiers, which is where the reporter classified it, plus 250 at the hardening rung for a separate finding: a share whose accounting failed was answered `valid:true` on its first submission, so the miner was told accepted while his work was credited to nothing. Paid in ten transactions because consensus pays the treasury 2.5 WAM per block and it is never consolidated, so its balance is thousands of small outputs: 10,250 in one transaction would be about 4,100 inputs and 591 KB, six times the standard size limit, which no node would relay. All ten are in block 37,299. 1 of 10. | txid `e8885d4fe2535f00afa121b8890390a0c2180f7924d24bfdb58e2b151e4651b3` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01221080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 2 of 10. | txid `3e7d1d74bd82b089afbaeb938774345e83c4e6ab6fca1069acadf11ab754bbd9` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01221080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 3 of 10. | txid `578ebaef27ae2edd451b7e68733cef3d7da289600c403cdec1ccce81514f082a` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01221080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 4 of 10. | txid `cc774c4ffff0bdfc10d41a0fa9862d7bb6f5fde66c7b5a918dc2d6f5e6b1d102` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01221080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 5 of 10. | txid `e4ec12c4a3a15603a325f3d7089809cc632f0fc2320686124a453c5e400871e1` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01221080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 6 of 10. | txid `f5d87fafb5284aeca83ea5931b91ee268f2971a477225af482d18393f38aebac` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01218120` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 7 of 10. | txid `d616a50b1f7464d0dea9181b332a566013dacb91ddfb55c61634680536876a6b` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01209240` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 8 of 10. | txid `c0cbd210bfb31481fefa2e85258899c17f1f9cad81af5a13679a46c72a6c26dd` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01221080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 9 of 10. | txid `4a7cdfad30e52783a34f898771ac7b518e8b9e02a5dd19b8f2620804ed11e95b` |
| 2026-11-08 | **1025.00000000 WAM** | `0.01221080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Same bounty, 10 of 10. | txid `b51311e341bcbbc1fa5e0b3a77e39874cddd9e827107e64cacea3fea29cfa509` |
| 2026-11-09 | **900.00000000 WAM** | `0.01073080` | `wam1qt54j2luencxehpq89n9ta4csfq3qq00t274w5e` | Security bounty to bobbyning, three findings accepted 8 November 2026, each a different component and a different root cause, and each classified at the rung the reporter named himself. 400 for a denial of service on the node's headers path, where verifying one header costs this chain about twenty milliseconds of RandomX against the microsecond a double-SHA256 costs Bitcoin, and a punished address could reconnect and buy it again without limit. 250 for the treasury comment in `src/wam/chainparams.cpp`, which described the value underneath it as the opposite of what it decodes to. 250 for the reference miner hanging and growing without bound on one hostile `getblocktemplate` field. Measured on isolated regtest instances and his own machines; nothing was run against the live network. One transaction of 362 inputs, in block 38,089. | txid `262f1813d6483d5b1f7bec160d932f1120bf7bc4874d788edbdeef72e3361a0c` |
| 2026-11-09 | **800.00000000 WAM** | `0.00954680` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Security bounty to Radenlingga (@stokraden45506), two findings accepted 9 November 2026, 400 each at the denial-of-service rung. The first: `recordBlock` committed a found block as four commands in a redis pipeline and never read the replies, so a refused write could destroy the round while the payout table was never written, and the function reported success. The second, found the next morning by reading the fix for the first: the 8 November change that made the miner's `AsInt()` refuse an impossible number refused it by throwing, and the stratum path caught nothing — so one line from a hostile pool, or from anyone on a path this miner speaks no TLS over, ended the process. Both reproduced against this repository's own sources on 127.0.0.1; nothing touched the live pool or the network. One transaction of 322 inputs, in block 38,089. | txid `c3429df273b5e5eb03cb4c35271e9396cd634498ab902196c72ede83cc08fd15` |
| 2026-11-09 | **250.00000000 WAM** | `0.00303480` | `Wd2cHTHQFNVKdoZJQJcPd1KvPTkPESjDPE` | Security bounty to 0xzerocomp, accepted 8 November 2026: the block spool was emptied at the start of the window it exists to cover, so the one crash it was built to survive — between the node accepting a block and the payout record being written — lost the block anyway. Reported with a harness driving the real JobManager. One transaction of 102 inputs, in block 38,089. | txid `1a5498938994237fe6ce9bc5c87767521bd52befc0b980a4e6563d1670ecdc33` |
| 2026-11-13 | **400.00000000 WAM** | `0.00481080` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Security bounty to Radenlingga (Discord), accepted 12 November 2026: the WAM-027 discouraged-peer guard covered HEADERS messages only, so a compact block announcement from a punished address reached the same RandomX verification unguarded -- about twenty milliseconds with `cs_main` held, per announcement, without limit. Found by reading the v0.1.14 release tree and reproduced structurally against a build tree materialised exactly as the release is built. Classified at 400 WAM, the denial-of-service rung, which is the rung the reporter named and the rung the 8 November finding was given: the same impact, reached through a new root cause. | txid `28a67ee033913738bcc62124d70f0c7c107532960bdd55bae058c82d9fa155d9` |
| 2026-11-13 | **250.00000000 WAM** | `0.00303480` | `WQhRvciS2AXqSzGvXnrj9B5WyydZfaSAih` | Security bounty to 0xpack, accepted 12 November 2026: unauthenticated stratum log injection. The pool logged the miner-supplied address and worker label verbatim and the logger appended a newline without stripping control characters, so any stranger who could open a TCP connection could write standalone lines in the operator's log, in its exact format -- including timestamped `[ERROR]` lines of the kind the payment path writes. Classified at 250 WAM, the hardening rung, which is the rung the reporter named. | txid `3b15fbffd9ceb0b4091fc6bcb8a178ce2198f9f088cbc04703febdd1ac3de169` |
| 2026-11-22 | **1190.00000000 WAM** | `0.01416440` | `wam1qv87mh5vct0jtm4ezjve5f3mvj7vmv7wfgszrem` | Security bounty to Fahrizal, seven findings accepted 18 November 2026, each classified at a row of the table published on 8 November. 2,000 at the consensus-split rung: `fetch-upstream.sh` pinned nothing, so whoever could move the upstream tag chose the code this project patches its consensus onto. 1,500 at the theft rung for `psbt_rehearsal.sh` printing the founder key when an import fails — that rung and not the top one, because it was printed locally by a script we run ourselves rather than disclosed to a remote caller. 1,000 at the credit rung for a block that had lost its race being recorded anyway, which destroyed the live round's payout table and paid nobody. 400 each, at the denial-of-service rung, for the parked block's only record being freed although its accounting had failed, for the printed recovery procedure stopping every payment for ever if followed, and for one explorer request costing the node 9,986 RPC calls. 250 for the consensus gate reading a comment instead of code. Paid in five transactions of 478 inputs each, because the treasury is paid 2.5 WAM a block and is never consolidated. 1 of 5. | txid `bc19cf8cf75adf55544dda2d661e32c4784a4e55a58461503875866d14c5453c` |
| 2026-11-22 | **1190.00000000 WAM** | `0.01416440` | `wam1qv87mh5vct0jtm4ezjve5f3mvj7vmv7wfgszrem` | Same bounty, 2 of 5. | txid `fc69ef34dee3109c8a053046a9ffcf1ad6771476da4644167f8f88828feaadfd` |
| 2026-11-22 | **1190.00000000 WAM** | `0.01416440` | `wam1qv87mh5vct0jtm4ezjve5f3mvj7vmv7wfgszrem` | Same bounty, 3 of 5. | txid `f90f9f1a7bdb0ff75fcb1ebfa29659cadeea79246ae6c143a7f26c7b4c314252` |
| 2026-11-22 | **1190.00000000 WAM** | `0.01416440` | `wam1qv87mh5vct0jtm4ezjve5f3mvj7vmv7wfgszrem` | Same bounty, 4 of 5. | txid `c6d43d8c470608b023878eba2f80f8f1e9c832f22d9bef579fb2d8f6fbccb152` |
| 2026-11-22 | **1190.00000000 WAM** | `0.01416440` | `wam1qv87mh5vct0jtm4ezjve5f3mvj7vmv7wfgszrem` | Same bounty, 5 of 5. | txid `9ba0a9738af170ecdf020f583b1117193dcec3f31cfab84ff7351a0347c66857` |
| 2026-11-22 | **987.50000000 WAM** | `0.01176680` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Security bounty to Warung Bunda Kanse Bunda (`xcuan`), a twenty-one-finding report accepted 13 November 2026, classified by the severities he gave it himself. Fourteen carried a defect; seven were informational and pay nothing, because nothing was wrong in them. 400 each for the three in the money path: `wamCreditMatured` took its exactly-once marker before the checks that can refuse, so a refused credit left the block marked credited with nobody paid and every later call answering "already credited"; `payment:inflight` was written with a plain SET a hundred and thirty lines after the read that asks whether a payment is already in the air, so two pool processes against one redis could build and broadcast the same batch and pay the same miners twice; and a refused credit stranded the block, its evidence kept for a replay by hand that did not exist. 250 each for the eleven smaller ones: two shapes of credential exposure in the world-readable `/proc/<pid>/cmdline`, three privacy findings — the explorer's machine id was a plain hash of a /24 and therefore tabulable, the stratum log mapped every payout address to an IP at INFO on every authorize, and `/api/*` had no rate limit at all while `/api/payments` publishes the txids the chain names every recipient from — and six published figures that were wrong about this repository. Paid in four transactions. 1 of 4. | txid `ec0d0a91fa8c4367d86305f405ee6fc5f0cb570c63ca46f0fbf89cc79008e1d5` |
| 2026-11-22 | **987.50000000 WAM** | `0.01161880` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Same bounty, 2 of 4. | txid `853ca34ac8a23ec6611deb49b13bed8405dc3598d7d73a2546371549b7f98eb8` |
| 2026-11-22 | **987.50000000 WAM** | `0.01173720` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Same bounty, 3 of 4. | txid `46f077b6d420fe2be2228c8b27f5d4aca71264e226a7f6c989608f3afc2ddba3` |
| 2026-11-22 | **987.50000000 WAM** | `0.01176680` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Same bounty, 4 of 4. | txid `5dde2b65ca6ec36967b9c40898cb74fe591a565d06f8ccc7df232718dae05a08` |
| 2026-11-22 | **1025.00000000 WAM** | `0.01221080` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Security bounty to Radenlingga (@stokraden45506), seven findings on the pool's web tier accepted 14 November 2026, each reproduced twice against the live site with ordinary GET requests, no payout path touched and the payout-address redaction checked and found intact. 400 each for two unguarded reads — `rx.seedHeight` and `h.problems`, both guarding the test and not the call — either of which throws inside the dashboard's refresh, where the handler that catches it reports the whole dashboard as unreachable and blames a server that is up. 250 each for the other five: every miner's difficulty printed as `0`, because `toLocaleString` caps fraction digits at three and every vardiff value this pool assigns is far below that, so the column carried no information at all; the pending badge counting to 100 when a coinbase is spendable at 101 and the pool credits there; no compression on a payload of about 184 KB refreshed every eight seconds, which is roughly 2 GB a day for one open tab, paid by the miner and by this pool both; `/api/miner` refusing the `address.rig` form this pool teaches on its own front page and prints back in its own table; and `Access-Control-Allow-Origin: *` on every reply, which let any page a miner visited read this API from their address. 1 of 2. | txid `986216abc34d74b78d390d3c329ace7b3153092e11b83617b18d92819f6773be` |
| 2026-11-22 | **1025.00000000 WAM** | `0.01221080` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Same bounty, 2 of 2. | txid `9d926da4da9643edd5fee84e03f05ab8412c568006e57ef3253fca331c11bffd` |
| 2026-11-22 | **950.00000000 WAM** | `0.01132280` | `wam1qqzgtzs3xzxmuhzm06kellnmd7v03t9h43kukfh` | Security bounty to Martam, two findings accepted 13 November 2026. 1,500 at the theft rung for the release gate: `solo_gate.sh` downloaded a key from the website, verified the release against that key and then executed the binaries, as root, on a daily timer, on a host carrying a mainnet node — so whoever served the website chose what ran as root on this project's own infrastructure. 400 at the denial-of-service rung for stopping a miner at zero hash from the wire with 908 bytes a second. He reported that one first; the same thing arrived again on 18 November and is recorded as the duplicate it was, and paid nothing. 1 of 2. | txid `7da5bdb2f4c3119f786a1db33e1eaf8bfb791244edac8ee40ef57ca24da79f77` |
| 2026-11-22 | **950.00000000 WAM** | `0.01132280` | `wam1qqzgtzs3xzxmuhzm06kellnmd7v03t9h43kukfh` | Same bounty, 2 of 2. | txid `b3810857534f09f47d5fe86b12c922f30d461f937bcf0deebd0fb3487581f678` |
| 2026-11-22 | **250.00000000 WAM** | `0.00303480` | `WfBfRmxKzdgXXMUQBBwSuXM61pPhExYdVr` | Security bounty to cx, accepted 12 November 2026: the check that guards this project's published bounty figures added up `SECURITY.md`'s own entries and then asked whether `SECURITY.md`'s prose agreed with them, so a page wrong in two places agreed with itself and passed, and a payment missing from the entries was missing from the total compared against them. The authority is this ledger now, which is the only one of the three that can be checked against something outside the repository. Classified at 250, the hardening rung. One transaction of 102 inputs. | txid `8a3563691866bd74a4d92e98c1bac745ef17a2258d62d764175a1ff21f277649` |
| 2026-12-07 | **400.00000000 WAM** | `0.00481080` | `WdjqrHdXG1RTGABuxFDYzw8xheND5V3sMJ` | Security bounty to Doms99, accepted 26 November 2026: a block's RandomX seed is a property of the branch being verified, and the fixed seed list pinned two heights of a branch this chain is not on — so the seed the active chain needs could be evicted by a branch nobody follows. Reported with the functional test that is now `test/functional/feature_wam_seed_thrash.py`. Classified at 400, the denial-of-service rung. One transaction of 162 inputs, in block 57,259. | txid `65363e122df1176dd89838b6c4ad6cc700679da62d5b280f37d826bf1215986f` |
| 2026-12-07 | **610.00000000 WAM** | `0.00729720` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Security bounty to Warung Bunda Kanse Bunda (`xcuan`), eight findings accepted 22 November 2026 from a review of the v0.1.15 diff — only code that release introduced, and all eight held against the tree. 1,000 at the credit rung: `resolve_lost_payment.js` read "never sent" from the mempool without asking the wallet, so the same balances went out twice. 400 each at the denial-of-service rung for a presynced header able to claim 2^255 work, which left the floor that prices header spam pricing nothing, and for the same recovery tool printing "nothing is unresolved" and exiting 0 on the state its own banner points it at. 250 each for five at the hardening rung, each written out in `SECURITY.md`. Paid in five transactions of 246 inputs each, because consensus pays the treasury 2.5 WAM a block and it is never consolidated. 1 of 5. | txid `9adb4a76c31f7b134647a352e47b8a7d1bcac87a78b4261e5a66fa50993509b5` |
| 2026-12-07 | **610.00000000 WAM** | `0.00729720` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Same bounty, 2 of 5. | txid `c993c99c9fb5330a2e15671df32fd4b90aa2cb6be9b0e896475285f9168adf00` |
| 2026-12-07 | **610.00000000 WAM** | `0.00729720` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Same bounty, 3 of 5. | txid `f2424407af67468a703c5f5917deaa985a95ce2b87a8dbcbf8aab4c752cf8b8b` |
| 2026-12-07 | **610.00000000 WAM** | `0.00729720` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Same bounty, 4 of 5. | txid `7c2e60d0924f187f01d2d3425a251fc737f88f0f181e5805c085ff56fada41d6` |
| 2026-12-07 | **610.00000000 WAM** | `0.00729720` | `wam1qk5pzqmvpwwzlfqrxf9g38r4q8pjjh8v4zc9v6r` | Same bounty, 5 of 5. | txid `f2c65b675e7a4b4eba097715df409f2c319badfd1d50557c6617bb020fe12001` |
| 2026-12-07 | **1300.00000000 WAM** | `0.01546680` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Security bounty to Radenlingga (@stokraden45506), seventeen findings accepted 26 November 2026, each sent with a harness that measured rather than argued. 1,000 each at the credit rung for a stale sweep resurrecting a block another sweep had claimed and for `_drainMaturing` applying a frozen payout record without asking the chain. 400 each at the denial-of-service rung for five more, among them a reply ceiling that bounded the wire and not the parse, and an explorer with no rate limit at all. 250 each for ten at the hardening rung, each written out in `SECURITY.md`. Twenty were sent: three of them had been reported four days earlier by Warung Bunda Kanse Bunda and pay nothing, because one payment goes per finding to whoever was first. Paid in five transactions, four of 522 inputs and one of 521. 1 of 5. | txid `f17a7471cf9660c0643251343b3f5ac60b7d62853cc2205f238b066f8d42b7c9` |
| 2026-12-07 | **1300.00000000 WAM** | `0.01546680` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Same bounty, 2 of 5. | txid `dbc0c054162f888e7da08f60d8de8f25ad0f90322007c02afc23320c407b7176` |
| 2026-12-07 | **1300.00000000 WAM** | `0.01546680` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Same bounty, 3 of 5. | txid `e13884ea4d6c3f37b5fa824bf6fbeaf2ceea563904882a7585227214c2f0b414` |
| 2026-12-07 | **1300.00000000 WAM** | `0.01543720` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Same bounty, 4 of 5. | txid `9993823e920af2690122caf5dc05ec67fd2135180f7fd5d420975f31c34ad027` |
| 2026-12-07 | **1300.00000000 WAM** | `0.01546680` | `WSMbshr6iKbzQBEbk1WK5UxDcp2EK5Vszb` | Same bounty, 5 of 5. | txid `98695da5531c9eac0eb5abf9dbfe7e257e2690e8feb1ac3c4757aff77b987ebd` |
| 2026-12-07 | **1150.00000000 WAM** | `0.01369080` | `WWsLapT4Y7xyWVhsaqKBK72xVjGHdY9RBW` | Security bounty to Yoga Pebriana (`mpit`), twelve findings — ten accepted 26 November 2026, one on 27 November and one on 28 November. 400 each at the denial-of-service rung for three: `set_seedhash` with the height left off capturing the miner on a dead key for the epoch, the phone having no rekey cooldown while the desktop's deferred rekey was never ported, and three published upstream Core fixes absent from this tree, one of them a remote crash. That last is 400 and not the 2,000 a consensus split or a remote crash is worth: he read the published advisory list and found our tree short of it rather than discovering a vulnerability, and the rung is what the absence left standing. 250 each for nine at the hardening rung, each written out in `SECURITY.md`. His rungs were sent to him in writing on 27 November, before any of this was paid. Paid in three transactions of 462 inputs each. 1 of 3. | txid `bdd9abfc7e37465621370073eb921622d50d12d35571c1e270c4b11040993fd7` |
| 2026-12-07 | **1150.00000000 WAM** | `0.01369080` | `WWsLapT4Y7xyWVhsaqKBK72xVjGHdY9RBW` | Same bounty, 2 of 3. | txid `e35dc6c0f6c726da668ed065b4f86d2d1b6a66ba7fd8455d1b0fa41aa9ba4031` |
| 2026-12-07 | **1150.00000000 WAM** | `0.01369080` | `WWsLapT4Y7xyWVhsaqKBK72xVjGHdY9RBW` | Same bounty, 3 of 3. | txid `67381810cfcacf864441e9bf994828d6e63d715ac7da0f6ac699641b0650b628` |

The treasury is paid one output per block and never consolidated, so every
spend above is built from 2.5 WAM outputs and nothing else: the 500 WAM line
took 202 of them and 29,974 bytes, and each 10 WAM line takes 6 and 960. That
is also why a bounty leaves in instalments rather than at once — 10,000 WAM in
one transaction is about 4,000 inputs and 590 KB, six times the standard size
limit, and no node would relay it.

**Balance after the last line:** `81,169.26057040 WAM` — what consensus paid
in less what this table sent and spent on fees — at height 57,308. The chain
holds `81,835.75404776` in 32,797 unspent outputs at that height, which is
this figure plus the 666.49347736 that arrived from outside and is accounted
for above.

**The fourteen rows of 22 November 2026 were written on 5 December
2026, thirteen days after that money left.** They are the reason this file is the authority: the chain
held 14,100.16781360 WAM less than the rows above accounted for, and
`scripts/check_treasury_ledger.py` had been saying so on every sweep since the
day of the payment. Nothing was lost and nothing was double-spent — five
bounties were paid and none of them was written down. The figures here were
not retyped from a plan: each of the fourteen transactions was found by
walking blocks 45,924 to 47,962 and keeping every transaction with an input
the treasury owned, and the fourteen fees add to 0.16781360 exactly, which is
the whole of the difference the check was reporting.

**The fourteen rows of 7 December 2026 were written the same day, and the
figures in them were not retyped from the plans either.** Every txid, fee,
input count and block height above was read back off the chain after the last
transaction confirmed, and the fourteen fees add to 0.15967360, which is the
whole of the difference between what the treasury held before the payment and
what it holds now. The part numbers are the signed plans' own: each file's
hash is the transaction id beside it.

---

## What this was, and what it was not

The 2026-09-22 line is the **first movement of the treasury since block 1**.
Until that day every coin WAM-1 had ever paid it was still sitting where it
arrived — 4,946 outputs, none of them spent, which anybody could and did
verify. Everything after it is a security bounty, and there has been nothing
else.

It was not a payment for a listing. The rule against those is in
`docs/LISTING_PACKAGE.md` and has not changed: this project does not pay a
platform to be listed. What was sent is the coin needed to *run* a test — a
maintainer who holds none of a coin cannot trade it against anything — and he
asked for it himself, in public, on a pull request he had opened and fixed on
his own initiative.

## How it was signed

The treasury is a single key until the 2-of-3 arrangement exists, so the key
never touched a networked machine:

1. the transaction was built on the node, where the chain is
2. it was signed on a machine with its network interface switched off
3. the signature was carried back and broadcast

`scripts/treasury_spend.py` does the three steps. It refuses to sign a
transaction that disagrees with its plan, or whose coins are not worth what the
plan says they are, and it refuses to send a signed one whose destination,
amount, change address, input count or fee disagrees with the plan it was built
from.

## Still outstanding

**The first sweep to a 2-of-3 address is due 2026-09-29**, fourteen days after
launch, as `docs/TREASURY_CUSTODY.md` states. It has not happened. Until it
does, this balance sits behind one key, and that is written here rather than
left for someone to notice.
