#!/usr/bin/env node
'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  resolve_lost_payment.js -- finish the recovery the pool prints
// ===========================================================================
//
//      node pool/scripts/resolve_lost_payment.js [--config pool/config.json]
//      node pool/scripts/resolve_lost_payment.js --dry-run
//
//  WHY THIS EXISTS
//
//  A payment run writes its journal line BEFORE the broadcast, on purpose:
//  if the process dies between those two instants, the line is the only
//  record that money may be in the air. The pool then printed a recovery
//  banner that ended:
//
//      If no such transaction exists, nothing was sent. Clear the
//      marker and the next run will pay normally.
//          redis-cli DEL wam:payment:inflight
//
//  That instruction is half of a recovery, and the half it leaves out is
//  the one the software checks. reconcile() in pool/lib/journal.js reads
//  "broadcast, never committed, and redis has no marker" as FATAL -- on
//  every payment run, for ever -- and _processPayments pauses instead of
//  paying. An operator who did exactly what the screen told them halts all
//  miner payouts, permanently, and the only way out is to hand-write an
//  `abandoned` line into a file format nothing documents.
//
//  The FATAL is correct and is not being softened. "Broadcast, uncommitted,
//  no marker" really can mean the coins left the wallet with nothing in
//  redis knowing it, and a pool that pays on through that state pays twice.
//  What was missing was a way to tell it the truth.
//
//  Reported by Fahrizal, 18 November 2026, with ten runs of a harness over
//  the real PaymentJournal, the real reconcile() and the real
//  _processPayments.
//
//  WHAT THIS DOES
//
//  Asks the NODE, not the operator, whether each unresolved transaction
//  exists. The node is the only thing that knows, and "I checked the
//  wallet" is a human reading a list under pressure at the hour a payment
//  run died.
//
//    the node says it does not exist   -> write the abandoned line, clear
//                                         the marker if it names that txid.
//                                         The next run pays normally, and
//                                         means it this time.
//
//    the node says it DOES exist       -> the money left, so finish the
//                                         commit the run died inside:
//                                         deduct those balances, add them to
//                                         paid, record the txid, clear the
//                                         marker -- one atomic step, and only
//                                         if the transaction pays exactly
//                                         what the record says. If it does
//                                         not, change nothing and say so.
//
//    the node cannot be asked, or is   -> change nothing. A transaction
//    still syncing, or answers in a       that cannot be found by a node
//    way this cannot read                 that has not finished syncing is
//                                         not a transaction that does not
//                                         exist.
//
//  EXIT CODES
//
//      0   nothing needed resolving, or everything resolvable was resolved
//      1   something needs a person: a transaction that does not match its
//          record, or a node that could not answer
//      2   it could not run at all (no config, no redis, no journal)
// ===========================================================================

const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const { PaymentJournal, reconcile, DEFAULT_JOURNAL } =
    require(path.join(ROOT, 'lib', 'journal'));
const { defineAtomicCommands, COMMIT_PAYMENT_NAME } =
    require(path.join(ROOT, 'lib', 'atomic'));
const { validateAddress } = require(path.join(ROOT, 'lib', 'util'));
const { COIN, ADDRESS_VERSIONS } = require(path.join(ROOT, 'lib', 'constants'));
const ShareProcessor = require(path.join(ROOT, 'lib', 'shareProcessor'));

const RED = '\x1b[31m', GRN = '\x1b[32m', YLW = '\x1b[33m',
      BLD = '\x1b[1m', DIM = '\x1b[2m', OFF = '\x1b[0m';

function usage(code) {
    console.log(`
  ${BLD}resolve_lost_payment.js${OFF} -- finish the recovery the pool prints

    node pool/scripts/resolve_lost_payment.js [options]

    --config <path>   the pool config (default: pool/config.json)
    --txid <hex>      resolve only this one
    --dry-run         say what would be written, write nothing
    --help

  Run this when the pool has paused and reconcile is complaining that a
  transaction was broadcast, never committed, and redis has no marker for
  it. It asks the node whether that transaction exists.

    it does not    the payment is recorded as abandoned and will be made again
    it does        the balances it paid are deducted, once, after checking
                   that it paid exactly what the record says

  It never sends money. --dry-run shows which of the two it would do.
`);
    process.exit(code);
}

function parseArgs(argv) {
    const out = { config: path.join(ROOT, 'config.json'), txid: null, dryRun: false };
    for (let i = 2; i < argv.length; i++) {
        const a = argv[i];
        if (a === '--help' || a === '-h') usage(0);
        else if (a === '--dry-run') out.dryRun = true;
        else if (a === '--config') out.config = argv[++i];
        else if (a === '--txid') out.txid = argv[++i];
        else { console.error(`unknown argument: ${a}`); usage(2); }
    }
    return out;
}

/**
 * Does the node have this transaction?
 *
 * true  -- it answered with one.
 * false -- it answered that it has none. An ANSWER, not a timeout.
 * null  -- it could not be asked, or said something else.
 *
 * The distinction is the whole safety of this script. Core's
 * getrawtransaction answers "No such mempool or blockchain transaction" for
 * a transaction it does not have; anything else -- a connection refused, a
 * node still loading the block index, a wallet error -- is not that answer
 * and must not be read as one.
 */
async function nodeHasTx(daemon, txid) {
    try {
        const tx = await daemon.cmd('getrawtransaction', [txid, true]);
        return tx ? true : null;
    } catch (err) {
        const msg = String((err && err.message) || err);
        if (/No such mempool or blockchain transaction/i.test(msg)
            || /No such mempool transaction/i.test(msg)) {
            // THE MEMPOOL IS NOT THE LAST WORD, AND THIS IS WHERE IT WAS
            // TREATED AS ONE.
            //
            // getrawtransaction answers "No such mempool or blockchain
            // transaction" for a transaction the NODE does not have. An
            // unconfirmed payout disappears from it the moment the node
            // restarts uncleanly -- which is the power-loss failure this
            // whole script exists for -- while the WALLET still holds the
            // sendmany result and Core rebroadcasts its own unconfirmed
            // spends without being asked.
            //
            // Reading that answer as "it was never sent" wrote an abandoned
            // line and cleared the marker, journal.js then skips an
            // abandoned entry for ever, the next run pays the same balances
            // again, and the wallet's rebroadcast and the new payment can
            // both confirm. The pool pays twice and nothing ever compares
            // the two.
            //
            // Reported by Warung Bunda Kanse Bunda on 2026-11-22, reproduced
            // against this script with a node that answers not-found and a
            // wallet that still holds the transaction: it exited 0, wrote
            // "abandoned", deleted the marker, and printed "Nothing left
            // this wallet for it" -- a sentence about a wallet it had not
            // asked. gettransaction appeared nowhere in the file.
            //
            // So the wallet is asked, and only a transaction that BOTH deny
            // may be called never-sent. A wallet that errors, or a node
            // without the wallet loaded, returns null: unknown, not absent.
            //
            // AND A NODE THAT CANNOT KNOW IS ASKED WHETHER IT CAN KNOW.
            //
            // This script's own header promises that "a transaction that
            // cannot be found by a node that has not finished syncing is not
            // a transaction that does not exist", and lists a still-syncing
            // node under "change nothing". The code never asked: there was no
            // getblockchaininfo call anywhere in the file. A node that is
            // syncing, reindexing, freshly restored, or simply behind answers
            // exactly this error for a payment confirmed in a block past its
            // tip -- and this script runs precisely after the crashes,
            // restores and reindexes that leave a node in that state.
            //
            // Measured by Radenlingga on 2026-11-26 against the repository's
            // real DaemonInterface: a node reporting blocks=500,
            // headers=900, initialblockdownload=true answered Core's verbatim
            // not-found error, and the classification returned a definitive
            // false -- abandoned, marker cleared, the whole batch paid again.
            if (!(await nodeCanKnow(daemon))) return null;
            return await walletHasTx(daemon, txid);
        }
        console.error(`  ${DIM}the node said: ${msg}${OFF}`);
        return null;
    }
}

/**
 * Is this node in a position to say a transaction does not exist?
 *
 * A node answers "no such mempool or blockchain transaction" for two very
 * different reasons: the transaction was never sent, or it is in a block
 * this node has not reached. Only the first may be acted on, and only a
 * node that is synced can tell them apart.
 *
 * Refuses on: initial block download, a tip behind the headers it has
 * already seen, or a verification progress that is not essentially one.
 * Refuses also when it cannot ask -- an unanswerable node is not a synced
 * one.
 */
async function nodeCanKnow(daemon) {
    let info;
    try {
        info = await daemon.cmd('getblockchaininfo', []);
    } catch (err) {
        console.error(`  ${DIM}the node would not say whether it is synced: ` +
                      `${String((err && err.message) || err)}${OFF}`);
        return false;
    }
    if (!info) return false;

    const behind = Number(info.headers || 0) - Number(info.blocks || 0);
    const progress = info.verificationprogress === undefined
        ? 1 : Number(info.verificationprogress);

    if (info.initialblockdownload === true || behind > 0 || progress < 0.9999) {
        console.log(`  ${YLW}!!${OFF}  this node cannot say whether a payment exists:`);
        console.log(`      blocks ${info.blocks}, headers ${info.headers}` +
                    (info.initialblockdownload ? ', still in initial block download' : '') +
                    `, progress ${progress}`);
        console.log('      A node behind its own headers answers "no such');
        console.log('      transaction" for a payment confirmed above its tip.');
        console.log('      Nothing is abandoned on that answer. Let it finish');
        console.log('      syncing and run this again.');
        return false;
    }
    return true;
}

/**
 * Does the WALLET know this transaction, whatever the mempool says?
 *
 *  false -- the wallet says it has never seen it, so with the node's
 *           not-found answer it really was never sent.
 *  true  -- the wallet holds it. It is unconfirmed, not abandoned, and Core
 *           will rebroadcast it.
 *  null  -- the wallet could not be asked. Unknown is not absent.
 */
async function walletHasTx(daemon, txid) {
    try {
        const tx = await daemon.cmd('gettransaction', [txid]);
        if (tx && tx.txid) {
            console.log(`  ${YLW}!!${OFF}  the node's mempool does not have it, but the WALLET does.`);
            console.log('      That is an unconfirmed payment, not an abandoned one --');
            console.log('      Core rebroadcasts its own unconfirmed spends. Abandoning it');
            console.log('      here would let the next run pay the same balances again.');
            return true;
        }
        return false;
    } catch (err) {
        const msg = String((err && err.message) || err);
        // -5 is Core's "Invalid or non-wallet transaction id": the wallet was
        // asked and says it does not have it. Anything else -- no wallet
        // loaded, a method the build does not have, a connection error -- is
        // not an answer.
        if (/Invalid or non-wallet transaction id/i.test(msg)) return false;
        console.error(`  ${DIM}the wallet could not be asked: ${msg}${OFF}`);
        console.error('  so this transaction stays UNRESOLVED rather than abandoned.');
        return null;
    }
}

// ===========================================================================
//  FINISHING THE COMMIT THAT DIED
// ===========================================================================
//
//  "The node has it" has one meaning and this file gave it two.
//
//  The header promises, and the fatal branch says, that a transaction the node
//  has means the money left, so nothing is changed and the balances are
//  deducted by hand. The interrupted-run branch said something else: it
//  printed "Committing it and clearing the marker", wrote a COMMITTED line to
//  the journal, deleted the marker -- and deducted no balance and put the txid
//  in no set.
//
//  That state is the exact one reconcile() calls fatal, by name:
//
//      `${txid} was committed on ... and redis does not have it in
//       payments:done. Redis is older than the money: balances it still
//       shows as owed have already been paid.`
//
//  So the branch written to rescue a paused pool paused it, permanently, and
//  returned before the end-of-run reconciliation that would have said so. The
//  operator saw a green ok. This script exists because the pool's old banner
//  did the same thing, and it did it again in its own recovery.
//
//  Reported by mpit, 10 December 2026, resent 15 December.
//
//  THE FIX IS NOT TO PRINT A DIFFERENT SENTENCE.
//
//  Hand-deduction is what Fahrizal's report was about: a half-step with no
//  documented way to complete it. The marker carries the intent and the
//  journal carries the payouts, precisely so the recovery can finish what the
//  run started -- and wamCommitPayment is the same script the pool itself
//  would have run, atomic and exactly-once by the txid.
//
//  So both branches now do the one thing the fact allows: finish the commit,
//  having asked the NODE whether its copy of the transaction really pays what
//  the record says it pays. A record that does not match the chain is a record
//  this tool refuses to act on -- which is the case a restored redis leaves
//  behind, and the only case where "deduct by hand" was ever the right answer.

/** The payouts this record says were paid, as address -> satoshi. */
function payoutsOf(source) {
    const p = source && source.payouts;
    if (!p || typeof p !== 'object') return null;
    const out = Object.entries(p).filter(([, v]) => Number.isFinite(Number(v)));
    return out.length ? out : null;
}

/**
 * Does the node's own copy of this transaction pay what the record says?
 *
 * Returns { ok: true, outputs } or { ok: false, why }, with `unknown` set when
 * the chain could not be asked rather than when it disagreed. An output the
 * node cannot name, or an amount that differs by a single satoshi, is a no:
 * the amounts here are about to be deducted from what miners are owed.
 *
 * Addresses are compared folded. A marker written before authorize began
 * folding bech32 can hold WAM1Q... where the node says wam1q..., and the two
 * are one output script -- refusing on that would refuse a correct recovery.
 */
async function txPaysWhatWeThink(daemon, txid, payouts, netVersions) {
    let tx;
    try {
        tx = await daemon.cmd('getrawtransaction', [txid, true]);
    } catch (err) {
        // A node without txindex says this of every confirmed transaction, and
        // the wallet that made the payment still has it. Its copy counts only
        // once it is in a block: a payment that is in no block and no mempool
        // has not gone anywhere yet, and one whose inputs were spent by another
        // never will -- deducting for either would take from a miner what he
        // was not sent.
        let own = null;
        try {
            own = await daemon.cmd('gettransaction', [txid, true, true]);
        } catch { /* the node's own answer is the one to report */ }
        if (!own || !own.decoded) {
            return { ok: false, unknown: true, why: 'the node said: ' +
                String((err && err.message) || err) };
        }
        if (own.confirmations < 0) {
            return { ok: false, why: 'another transaction spent the same coins ' +
                'and is in the chain, so nobody was paid by this one' };
        }
        if (!own.confirmations) {
            return { ok: false, unknown: true, why: 'it is in no block, and this ' +
                'node\'s mempool does not have it. The wallet does, and sends ' +
                'it again by itself.' };
        }
        tx = own.decoded;
    }
    if (!tx || !Array.isArray(tx.vout)) {
        return { ok: false, unknown: true, why: 'the node returned no outputs for it' };
    }

    const fold = (a) => {
        const r = validateAddress(String(a), netVersions);
        return r.ok ? r.canonical : String(a);
    };

    // One script can hold more than one output in a transaction, so they add.
    const onChain = new Map();
    for (const out of tx.vout) {
        const spk = out && out.scriptPubKey;
        const addr = spk && (spk.address
            || (Array.isArray(spk.addresses) && spk.addresses[0]));
        if (!addr) continue;
        const sats = Math.round(Number(out.value) * COIN);
        const key = fold(addr);
        onChain.set(key, (onChain.get(key) || 0) + sats);
    }

    for (const [address, amount] of payouts) {
        const key = fold(address);
        const paid = onChain.get(key);
        if (paid === undefined) {
            return { ok: false, why: `the transaction pays nothing to ${address}` };
        }
        if (paid !== Math.round(Number(amount))) {
            return { ok: false, why: `the transaction pays ${paid} satoshi to ` +
                `${address} and the record says ${Math.round(Number(amount))}` };
        }
    }
    return { ok: true, outputs: tx.vout.length };
}

/**
 * Finish the commit for a transaction the node has.
 *
 * Redis first, then the journal line. journal.js says why: redis ahead of the
 * journal costs nothing and reconcile writes the missing line itself, while a
 * journal line ahead of redis is the fatal this whole fix is about.
 *
 * Returns 'done', 'dry' (--dry-run: it said what it would do), or
 * 'refused' (nothing was changed and it needs a person).
 */
async function finishCommit(ctx, txid, payouts) {
    const { redis, daemon, journal, k, netVersions, dryRun } = ctx;

    const match = await txPaysWhatWeThink(daemon, txid, payouts, netVersions);
    if (!match.ok && match.unknown) {
        console.log(`  ${YLW}!!${OFF}  this payment cannot be checked against the chain yet.`);
        console.log(`      ${match.why}`);
        console.log('      NOTHING HAS BEEN CHANGED, and payouts stay paused until');
        console.log('      it has been checked. Run this again when the node can');
        console.log('      answer.');
        return 'refused';
    }
    if (!match.ok) {
        console.log(`  ${RED}FAIL${OFF}  the record and the chain do not agree.`);
        console.log(`      ${match.why}`);
        console.log('      NOTHING HAS BEEN CHANGED. A record that does not');
        console.log('      match the chain is a record this tool will not');
        console.log('      deduct balances from -- which is what a redis');
        console.log('      restored from an older snapshot looks like.');
        return 'refused';
    }

    const total = payouts.reduce((a, [, v]) => a + Math.round(Number(v)), 0);
    if (dryRun) {
        console.log(`  ${DIM}--dry-run: would commit ${txid}: ` +
                    `${payouts.length} payee(s), ${(total / COIN).toFixed(8)} ` +
                    `WAM, deducted from balances and added to paid${OFF}`);
        return 'dry';
    }

    const entry = JSON.stringify({
        txid, time: Date.now(), total, recipients: payouts.length,
        payouts: Object.fromEntries(payouts),
        by: 'resolve_lost_payment.js'
    });

    let committed;
    try {
        committed = Number(await redis[COMMIT_PAYMENT_NAME](
            k('payments:done'), k('balances'), k('paid'), k('payments'),
            k('payment:inflight'), k('payment:postponed'),
            txid, entry, String(ShareProcessor.PAYMENTS_LIST_LIMIT),
            ...ShareProcessor.flatPayouts(payouts)));
    } catch (err) {
        console.log(`  ${RED}FAIL${OFF}  the commit was refused and nothing was changed.`);
        console.log(`      ${String((err && err.message) || err)}`);
        console.log('      The refusal happened before the first write, so the');
        console.log('      marker still stands and the balances still carry');
        console.log('      these amounts. Repair what the message names and');
        console.log('      run this again.');
        return 'refused';
    }

    if (committed !== 1) {
        // The txid was already in payments:done, and the only way it gets
        // there is this script. So the commit had already been applied and
        // only the journal line was missing.
        console.log(`  ${GRN}ok${OFF}    it was already committed in redis; ` +
                    'only the journal line was missing.');
    } else {
        console.log(`  ${GRN}ok${OFF}    committed: ${payouts.length} payee(s), ` +
                    `${(total / COIN).toFixed(8)} WAM deducted from balances ` +
                    'and added to paid.');
    }

    try {
        journal.recordCommitted(txid);
    } catch (err) {
        console.log(`  ${YLW}!!${OFF}  the journal line could not be written ` +
                    `(${String((err && err.message) || err)}).`);
        console.log('      Redis is ahead of the journal, which costs nothing:');
        console.log('      the next reconciliation finds the txid in');
        console.log(`      ${k('payments:done')} and writes the line itself.`);
    }
    return 'done';
}

// Every branch returns the exit code rather than setting a variable the end
// of the function will read.
//
// IT WAS A VARIABLE, AND FIVE BRANCHES RETURNED BEFORE ANYTHING READ IT. A
// `return` inside a try runs the finally and leaves the function: the
// `process.exit(exitCode)` that stood after the try never ran for any of them,
// so "the node could not answer, this stays UNRESOLVED" -- which the header
// promises is exit 1 -- exited 0, and so did every other early branch. A
// script run from a runbook or a unit file reports by its exit code, and this
// one reported success for the states it exists to refuse.
async function main(argv = process.argv) {
    const args = parseArgs(argv);

    let config;
    try {
        config = JSON.parse(fs.readFileSync(args.config, 'utf8'));
    } catch (err) {
        console.error(`\n  cannot read ${args.config}: ${err.message}\n`);
        return 2;
    }

    // DEFAULT_JOURNAL, not a second guess at it. This script looked in
    // pool/payment.journal while the pool writes pool/state/payments.journal,
    // so on a live pool it found nothing, said "nothing to resolve" and
    // exited 0 -- telling an operator the recovery had worked when it had
    // not looked at the journal at all.
    const journalPath = config.paymentJournal || DEFAULT_JOURNAL;
    if (!fs.existsSync(journalPath)) {
        console.log(`\n  no journal at ${journalPath}: nothing to resolve\n`);
        return 0;
    }

    // Required lazily so --help works without a redis module present.
    const Redis = require('ioredis');
    const Daemon = require(path.join(ROOT, 'lib', 'daemon'));

    const quiet = { info() {}, warn() {}, error() {}, debug() {} };
    const prefix = config.redisPrefix || 'wam';
    const k = (...p) => [prefix, ...p].join(':');

    const redis = new Redis(config.redis || {});
    // config.daemonS. Every config this project ships -- example, mainnet,
    // testnet -- writes the plural, because a pool can be given more than one
    // node. Read as the singular it was undefined, the constructor threw "at
    // least one daemon must be configured", and this script exited 2 before
    // printing a single line about the journal it had just found.
    //
    // Which means the one recovery the pool's own pause banner tells the
    // operator to run has never started on any shipped config. Their
    // remaining choices were to hand-edit redis and delete the journal entry
    // -- the sequence that causes the double payment this journal exists to
    // prevent -- or to leave the money lost.
    //
    // Nothing caught it because nothing runs this file: it is reached only
    // when a payment has already gone wrong, and a singular read of a plural
    // key is invisible to every test that does not execute this exact line
    // against a real config. scripts/check_pool_config_keys.py now refuses
    // the shape, and scripts/test/test_pool_scripts_start.sh runs every
    // operator script in this directory once against a shipped config.
    //
    // Reported by mpit, 26 November 2026, with the fix.
    const daemon = new Daemon(config.daemons, quiet);
    const journal = new PaymentJournal(journalPath, quiet);

    // The same script the pool's own commit uses. Taught to this client here
    // because this tool now FINISHES a commit rather than announcing one, and
    // a recovery that deducted balances with anything less than the atomic,
    // exactly-once command would be a new way to pay twice.
    defineAtomicCommands(redis);

    const netVersions = ADDRESS_VERSIONS[config.network];
    if (!netVersions) {
        console.error(`\n  ${RED}config.network is '${config.network}', which ` +
                      `this build does not know, so an address on the chain ` +
                      `cannot be compared with one in the record. Refusing to ` +
                      `resolve anything.${OFF}\n`);
        await redis.quit();
        return 2;
    }

    const ctx = { redis, daemon, journal, k, netVersions, dryRun: args.dryRun };

    let exitCode = 0;
    try {
        const inflightRaw = await redis.get(k('payment:inflight'));
        let inflightTxid = null;
        if (inflightRaw) {
            try { inflightTxid = JSON.parse(inflightRaw).txid || null; }
            catch { inflightTxid = null; }
        }

        const complaints = await reconcile(journal, redis, k('payments:done'),
                                           inflightRaw);
        const fatal = complaints.filter((c) => c.fatal);

        // The journal's own entries, because a complaint is a sentence and the
        // payouts are not in it. recordBroadcast keeps them for every
        // transaction it writes, which is what makes finishing the commit
        // possible without asking a person to retype amounts.
        let journalEntries = new Map();
        try {
            journalEntries = journal.read().entries || new Map();
        } catch (err) {
            console.log(`  ${YLW}!!${OFF}  the journal's entries could not be ` +
                        `read back (${String((err && err.message) || err)}), so ` +
                        'nothing can be finished from them.');
        }

        console.log(`\n${BLD}  payments the journal cannot account for${OFF}\n`);

        // A MARKER WITH NO FATAL COMPLAINT IS THE STATE THIS SCRIPT IS FOR.
        //
        // It used to print "nothing is unresolved" and exit 0 here, on
        // exactly the two states whose banner sends the operator to this
        // script:
        //
        //   - an interrupted run: the marker is present and a broadcast line
        //     was written but never committed. journal.js skips the line
        //     whose txid matches the marker, so it raises no complaint at
        //     all, let alone a fatal one.
        //   - a crash between the NX claim and the journal write: a marker
        //     and nothing else.
        //
        // In both, this said everything was resolved, left payment:inflight
        // untouched, and shareProcessor paused again on the next sweep and
        // printed the same banner. The only exit that worked was the manual
        // `redis-cli DEL payment:inflight` the banner forbids. Miner payouts
        // stay halted indefinitely while the recovery tool reports success.
        //
        // Reported by Warung Bunda Kanse Bunda on 2026-11-22, reproduced
        // against this script with a file-backed mock redis in both states:
        // exit 0, "nothing is unresolved", marker intact.
        //
        // So the marker itself is now a case. It is asked about, answered
        // and cleared here, or it is said plainly that it could not be --
        // never called resolved.
        // A MARKER WITH NO TXID AT ALL: NOTHING COULD HAVE BEEN SENT.
        //
        // _processPayments claims payment:inflight with SET NX before the
        // create, fund and sign RPCs, and only adds the txid afterwards. A
        // crash anywhere in that window leaves a marker with no txid and no
        // journal line -- a state in which, by construction, no transaction
        // was ever broadcast.
        //
        // The pool pauses on that marker at startup and on every tick, for
        // ever, and this script could not clear it: there was no txid to ask
        // the node about, so reconcile raised nothing, so the zero-fatal
        // early return printed "nothing is unresolved" and exited 0. The only
        // way out was the manual DEL that every banner forbids.
        //
        // Measured by Radenlingga on 2026-11-26 against the real
        // ShareProcessor: reconcile complaints [], fatal 0, startupReconcile
        // false, paused true, marker still present after a payment tick.
        //
        // There is nothing to ask anybody. The intent is recorded so the
        // history keeps the fact that a run began and died, and the marker is
        // cleared so the pool can pay again.
        if (!fatal.length && inflightRaw && !inflightTxid) {
            console.log(`  ${YLW}!!${OFF}  a payment marker is present with NO transaction id.`);
            console.log('      The run died between claiming the marker and');
            console.log('      building the transaction, so nothing was broadcast:');
            console.log('      there is no txid because none was ever created.');
            console.log();
            if (args.dryRun) {
                console.log(`  ${DIM}--dry-run: would record the dead run and clear the marker${OFF}\n`);
                return exitCode;
            }
            let intent = {};
            try { intent = JSON.parse(inflightRaw) || {}; } catch { /* shape is the point */ }
            journal.recordDeadRun(intent);
            await redis.del(k('payment:inflight'));
            console.log(`  ${GRN}ok${OFF}    recorded and cleared. Payouts can run again.`);
            console.log('      The balances it was going to pay are still owed');
            console.log('      and the next run will pay them.');
            console.log();
            return exitCode;
        }

        if (!fatal.length && inflightTxid) {
            console.log(`  ${YLW}!!${OFF}  a payment marker is present and the journal raises nothing:`);
            console.log(`      ${inflightTxid}`);
            console.log('      That is an interrupted run. Asking the node and the wallet.');
            console.log();
            const known = await nodeHasTx(daemon, inflightTxid);
            if (args.dryRun && known !== true) {
                console.log(`  ${DIM}--dry-run: the node/wallet answer was ` +
                            `${known === false ? 'never sent' : 'unknown'}` +
                            `; nothing was written${OFF}\n`);
                if (known === null) exitCode = 1;
                return exitCode;
            }
            if (known === true) {
                // The money left. Finish the commit the run died inside, from
                // the intent the marker carries -- which is what the marker
                // carries it for. Printing "committing it" and deleting the
                // marker committed nothing and halted payouts for ever.
                let intent = {};
                try { intent = JSON.parse(inflightRaw) || {}; } catch { /* below */ }
                const payouts = payoutsOf(intent);
                if (!payouts) {
                    console.log(`  ${RED}FAIL${OFF}  it exists, and the marker does not ` +
                                'say what it paid.');
                    console.log('      NOTHING HAS BEEN CHANGED. Without the payouts there');
                    console.log('      is nothing to deduct, and guessing them is how a');
                    console.log('      miner is paid the wrong amount. The journal line for');
                    console.log(`      ${inflightTxid} carries them if the broadcast was`);
                    console.log('      recorded; otherwise this needs a person.');
                    exitCode = 1;
                } else if (await finishCommit(ctx, inflightTxid, payouts)
                           === 'refused') {
                    exitCode = 1;
                }
            } else if (known === false) {
                console.log(`  ${GRN}ok${OFF}    neither the node nor the wallet has it: it was never sent.`);
                journal.recordAbandoned(inflightTxid,
                    'operator ran resolve_lost_payment.js on an interrupted run; ' +
                    'the node and its wallet both answered that no such ' +
                    'transaction exists');
                await redis.del(k('payment:inflight'));
            } else {
                console.log(`  ${RED}FAIL${OFF}  it could not be established either way.`);
                console.log('      The marker is LEFT IN PLACE and payouts stay paused.');
                console.log('      That is the safe end of this: run again when the node');
                console.log('      and its wallet can both answer.');
                exitCode = 1;
            }
            console.log();
            return exitCode;
        }

        if (!fatal.length) {
            console.log(`  ${GRN}nothing is unresolved${OFF}`);
            for (const c of complaints) console.log(`  ${DIM}${c.text}${OFF}`);
            console.log();
            return exitCode;
        }

        for (const c of fatal) {
            const m = /^([0-9a-f]{64})/.exec(c.text);
            const txid = m && m[1];
            if (!txid) {
                console.log(`  ${YLW}!!${OFF}  ${c.text}`);
                console.log('      this one names no transaction, so it needs a person');
                exitCode = 1;
                continue;
            }
            if (args.txid && txid !== args.txid) continue;

            console.log(`  ${txid}`);
            const has = await nodeHasTx(daemon, txid);

            if (has === true) {
                // THE SAME FACT AS THE BRANCH ABOVE, SO THE SAME ANSWER.
                //
                // This said "Nothing has been changed ... Deduct by hand, then
                // clear the marker -- that is the other branch of the banner
                // and no tool should do it for you." It was honest and it was
                // the wrong answer: hand-deduction with a half-cleared marker
                // is the sequence that produced the double payment this
                // journal exists to prevent, and the banner it deferred to is
                // the banner this script was written to replace.
                //
                // The journal keeps the payouts of every broadcast for exactly
                // this. Where it does not -- an entry from before that, or a
                // damaged line -- there is nothing to finish and it still
                // needs a person.
                console.log(`  ${YLW}the node has this transaction. It was sent.${OFF}`);
                const payouts = payoutsOf(journalEntries.get(txid));
                if (!payouts) {
                    console.log('      Nothing has been changed. The journal does not say');
                    console.log('      what it paid, so there is nothing to deduct and');
                    console.log('      guessing is how a miner is paid the wrong amount.');
                    console.log('      This one needs a person.\n');
                    exitCode = 1;
                    continue;
                }
                if (await finishCommit(ctx, txid, payouts) === 'refused') {
                    exitCode = 1;
                }
                console.log();
                continue;
            }

            if (has === null) {
                console.log(`  ${YLW}the node could not answer about it.${OFF}`);
                console.log('      Nothing has been changed. A node that is still syncing,');
                console.log('      or not reachable, has not told you the transaction does');
                console.log('      not exist. Run this again when it can answer.\n');
                exitCode = 1;
                continue;
            }

            if (args.dryRun) {
                console.log(`  ${DIM}--dry-run: would write an abandoned line for it` +
                            `${inflightTxid === txid ? ', and clear the marker' : ''}${OFF}\n`);
                continue;
            }

            journal.recordAbandoned(txid,
                'operator ran resolve_lost_payment.js; the node answered that ' +
                'no such transaction exists');
            if (inflightTxid === txid) {
                await redis.del(k('payment:inflight'));
                console.log(`  ${GRN}resolved${OFF}: abandoned in the journal, marker cleared`);
            } else {
                console.log(`  ${GRN}resolved${OFF}: abandoned in the journal` +
                            `${inflightRaw ? ' (the marker names another txid and was left alone)' : ''}`);
            }
            console.log('      Nothing left this wallet for it. The next payment run');
            console.log('      will pay the balances that are still owed.\n');
        }

        // Say what the pool will see on its next run, rather than leaving
        // the operator to find out by watching it pause again.
        const after = await reconcile(journal, redis, k('payments:done'),
                                      await redis.get(k('payment:inflight')));
        const stillFatal = after.filter((c) => c.fatal);
        if (stillFatal.length) {
            console.log(`  ${YLW}${stillFatal.length} complaint(s) remain, so the pool ` +
                        `will still pause${OFF}`);
            for (const c of stillFatal) console.log(`      ${c.text}`);
            exitCode = 1;
        } else if (!args.dryRun) {
            console.log(`  ${GRN}${BLD}the journal reconciles; the next payment run will ` +
                        `pay${OFF}`);
        }
        console.log();
    } finally {
        redis.disconnect();
    }
    return exitCode;
}

module.exports = { main, finishCommit, txPaysWhatWeThink, payoutsOf };

if (require.main === module) {
    main().then((code) => process.exit(code)).catch((err) => {
        console.error(`\n  ${RED}${err.stack || err.message}${OFF}\n`);
        process.exit(2);
    });
}
