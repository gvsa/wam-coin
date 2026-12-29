'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  resolve-lost-payment.test.js -- the recovery has to leave a state the
//                                  pool can pay from
// ===========================================================================
//
//  WHAT THIS GUARDS
//
//  resolve_lost_payment.js is reached only when a payment has already gone
//  wrong, and until now nothing ran it: the one test that mentioned it
//  grepped the pool's banner for its name. So the branch an operator reaches
//  on the commonest recovery -- an interrupted run whose transaction the node
//  does have -- printed
//
//      ok    it exists. Committing it and clearing the marker.
//
//  and committed nothing. It wrote a COMMITTED line to the journal, deleted
//  the marker, deducted no balance, and put the txid in no set. reconcile()
//  calls that exact state fatal, by name -- "was committed ... and redis does
//  not have it in payments:done" -- on every payment run, for ever. The branch
//  then returned before the end-of-run reconciliation that would have said so,
//  and the operator saw green.
//
//  Reported by mpit, 10 December 2026, resent 15 December.
//
//  WHAT IT DOES NOW, AND WHY THAT IS NOT "DOING IT SILENTLY"
//
//  The marker carries the intent and the journal carries the payouts of every
//  broadcast, precisely so a recovery can finish what the run started. So it
//  finishes it, with wamCommitPayment -- the same atomic, exactly-once script
//  the pool itself would have run -- after asking the NODE whether its copy of
//  the transaction really pays what the record says. A record that disagrees
//  with the chain is a record this tool refuses, which is the only case where
//  deducting by hand was ever the right answer.
// ===========================================================================

const assert = require('assert');
const fs = require('fs');
const { PaymentJournal, reconcile } = require('../lib/journal');
const { COIN } = require('../lib/constants');
const { fakeRedis, quiet } = require('./fakePaymentPool');
const { finishCommit } = require('../scripts/resolve_lost_payment');

const GRN = '\x1b[32m', RED = '\x1b[31m', BLD = '\x1b[1m', OFF = '\x1b[0m';
let pass = 0;
const fail = [];

async function test(name, fn) {
    try { await fn(); pass++; console.log(`  ${GRN}ok${OFF}    ${name}`); }
    catch (e) { fail.push(name); console.log(`  ${RED}FAIL${OFF}  ${name}\n        ${e.message}`); }
}

const A = 'wam1qrulaxxlqf65madsmhqrevf467r6qmgdrxhf9yw';
const B = 'wam1qtekdutqnwmqwtsh4rddncxru2s0y3vp5ea7ljs';
const POOL = 'wam1q9yqz5fk4dvjs5y5xqe0hg6j9kthsmkzhq0yn2e';
const TXID = 'a'.repeat(64);
const MAIN = require('../lib/constants').ADDRESS_VERSIONS.mainnet;

/** A node that has one transaction, with the outputs it is told to have. */
function fakeNode(vout) {
    return {
        asked: 0,
        async cmd(method, params) {
            if (method !== 'getrawtransaction') return null;
            this.asked++;
            if (params[0] !== TXID) {
                throw new Error('No such mempool or blockchain transaction');
            }
            return { txid: TXID, vout };
        }
    };
}

const out = (address, wam) => ({ value: wam, scriptPubKey: { address } });

/** The pieces finishCommit takes, over one double. */
function ctxFor(redis, daemon, opts = {}) {
    const journal = new PaymentJournal(redis._journalPath, quiet);
    return {
        ctx: {
            redis, daemon, journal,
            k: (...p) => ['wam', ...p].join(':'),
            netVersions: MAIN,
            dryRun: !!opts.dryRun
        },
        journal
    };
}

(async () => {
    console.log(`\n${BLD}  the recovery has to leave a state the pool can pay from${OFF}\n`);

    await test('a transaction the node has is committed in full', async () => {
        const redis = fakeRedis({ [A]: '200000000', [B]: '100000000' });
        await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
        const daemon = fakeNode([out(A, 2), out(B, 1), out(POOL, 7.5)]);
        const { ctx, journal } = ctxFor(redis, daemon);
        journal.recordBroadcast(TXID, 300000000, { [A]: 200000000, [B]: 100000000 });

        const got = await finishCommit(ctx, TXID, [[A, 200000000], [B, 100000000]]);

        assert.strictEqual(got, 'done');
        assert.strictEqual(await redis.sismember('wam:payments:done', TXID), 1,
            'the txid went into no set, so reconcile calls this fatal on every '
            + 'payment run from now on and the pool never pays again');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A], '0',
            'the balance was not deducted, so the next run pays it a second time');
        assert.strictEqual((await redis.hgetall('wam:paid'))[B], '100000000');
        assert.strictEqual(await redis.get('wam:payment:inflight'), null,
            'the marker outlived the commit');
    });

    await test('and the journal reconciles afterwards, which is the whole point', async () => {
        const redis = fakeRedis({ [A]: '200000000' });
        await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
        const daemon = fakeNode([out(A, 2), out(POOL, 8)]);
        const { ctx, journal } = ctxFor(redis, daemon);
        journal.recordBroadcast(TXID, 200000000, { [A]: 200000000 });

        await finishCommit(ctx, TXID, [[A, 200000000]]);

        const after = await reconcile(journal, redis, 'wam:payments:done',
                                      await redis.get('wam:payment:inflight'));
        assert.deepStrictEqual(after.filter((c) => c.fatal), [],
            'the pool will still pause after the recovery that said it had '
            + 'recovered: ' + after.filter((c) => c.fatal).map((c) => c.text).join('; '));
    });

    await test('the state the old branch left really is fatal', async () => {
        // Not a hypothetical. This is exactly what `recordCommitted` plus
        // `del(payment:inflight)` and nothing else leaves behind, written out
        // here so the suite carries the defect and not only the fix.
        const redis = fakeRedis({ [A]: '200000000' });
        const { journal } = ctxFor(redis, fakeNode([]));
        journal.recordBroadcast(TXID, 200000000, { [A]: 200000000 });
        journal.recordCommitted(TXID);          // the journal says committed
        // ... and redis was never told, and the marker was deleted.

        const after = await reconcile(journal, redis, 'wam:payments:done', null);
        const fatal = after.filter((c) => c.fatal);
        assert.strictEqual(fatal.length, 1,
            'reconcile no longer objects to a journal that is ahead of the '
            + 'money, which is the only thing that was protecting the miners');
        assert.ok(/does not have it in wam:payments:done/.test(fatal[0].text));
    });

    await test('a transaction that pays someone else changes nothing', async () => {
        const redis = fakeRedis({ [A]: '200000000' });
        await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
        const daemon = fakeNode([out(B, 2), out(POOL, 8)]);     // B, not A
        const { ctx } = ctxFor(redis, daemon);

        const got = await finishCommit(ctx, TXID, [[A, 200000000]]);

        assert.strictEqual(got, 'refused');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A], '200000000',
            'it deducted a balance from a record the chain does not support');
        assert.strictEqual(await redis.sismember('wam:payments:done', TXID), 0);
        assert.ok(await redis.get('wam:payment:inflight'),
            'the marker went anyway, so nothing is left to describe what was '
            + 'broadcast');
    });

    await test('one satoshi of difference is a difference', async () => {
        const redis = fakeRedis({ [A]: '200000000' });
        const daemon = fakeNode([out(A, 1.99999999), out(POOL, 8)]);
        const { ctx } = ctxFor(redis, daemon);

        assert.strictEqual(await finishCommit(ctx, TXID, [[A, 200000000]]), 'refused');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A], '200000000');
    });

    await test('a marker written before the fold still matches the chain', async () => {
        // bech32 is case-insensitive, so a marker from before authorize began
        // folding can hold WAM1Q... where the node says wam1q.... They are one
        // output script, and refusing on the spelling would refuse a correct
        // recovery and send the operator back to deducting by hand.
        const redis = fakeRedis({ [A.toUpperCase()]: '200000000' });
        await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
        const daemon = fakeNode([out(A, 2), out(POOL, 8)]);
        const { ctx } = ctxFor(redis, daemon);

        assert.strictEqual(
            await finishCommit(ctx, TXID, [[A.toUpperCase(), 200000000]]), 'done');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A.toUpperCase()], '0');
    });

    await test('the change output back to the pool is not a mismatch', async () => {
        const redis = fakeRedis({ [A]: '200000000' });
        const daemon = fakeNode([out(POOL, 91.5), out(A, 2), out(POOL, 0.25)]);
        const { ctx } = ctxFor(redis, daemon);

        assert.strictEqual(await finishCommit(ctx, TXID, [[A, 200000000]]), 'done',
            'a transaction is refused for carrying the change it must carry');
    });

    await test('--dry-run changes nothing at all', async () => {
        const redis = fakeRedis({ [A]: '200000000' });
        await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
        const daemon = fakeNode([out(A, 2), out(POOL, 8)]);
        const { ctx } = ctxFor(redis, daemon, { dryRun: true });

        assert.strictEqual(await finishCommit(ctx, TXID, [[A, 200000000]]), 'dry');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A], '200000000');
        assert.strictEqual(await redis.sismember('wam:payments:done', TXID), 0);
        assert.ok(await redis.get('wam:payment:inflight'),
            'a dry run cleared the marker');
        assert.ok(daemon.asked > 0,
            'a dry run that does not even ask the node cannot say what it would do');
    });

    await test('running it twice deducts once', async () => {
        const redis = fakeRedis({ [A]: '200000000' });
        await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
        const daemon = fakeNode([out(A, 2), out(POOL, 8)]);
        const { ctx, journal } = ctxFor(redis, daemon);
        journal.recordBroadcast(TXID, 200000000, { [A]: 200000000 });

        await finishCommit(ctx, TXID, [[A, 200000000]]);
        const second = await finishCommit(ctx, TXID, [[A, 200000000]]);

        assert.strictEqual(second, 'done',
            'the second run reported a failure for a payment that is finished');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A], '0',
            'an operator who runs a recovery twice must not pay for it');
        assert.strictEqual((await redis.hgetall('wam:paid'))[A], '200000000');
    });

    await test('a node that cannot be asked changes nothing', async () => {
        const redis = fakeRedis({ [A]: '200000000' });
        const daemon = { async cmd() { throw new Error('connection refused'); } };
        const { ctx } = ctxFor(redis, daemon);

        assert.strictEqual(await finishCommit(ctx, TXID, [[A, 200000000]]), 'refused');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A], '200000000');
    });

    // ---- a node without txindex, which says "no such transaction" of every
    //      payment that has been confirmed ---------------------------------
    const walletOnly = (confirmations) => ({
        async cmd(method, params) {
            if (method === 'getrawtransaction') {
                throw new Error('No such mempool transaction. Use -txindex');
            }
            assert.deepStrictEqual([method, params],
                                   ['gettransaction', [TXID, true, true]]);
            return { txid: TXID, confirmations,
                     decoded: { vout: [out(A, 2), out(POOL, 8)] } };
        }
    });

    await test('a confirmed payment is finished from the wallet\'s own copy', async () => {
        const redis = fakeRedis({ [A]: '200000000' });
        await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
        const { ctx } = ctxFor(redis, walletOnly(3));

        assert.strictEqual(await finishCommit(ctx, TXID, [[A, 200000000]]), 'done',
            'the wallet that made the payment has it in a block, and the tool '
            + 'still sent for a person');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A], '0');
        assert.strictEqual(await redis.sismember('wam:payments:done', TXID), 1);
    });

    for (const [confirmations, label] of [
        [0, 'one that is in no block and no mempool'],
        [-1, 'one that lost to a conflicting spend']
    ]) {
        await test(`and ${label} deducts nothing`, async () => {
            const redis = fakeRedis({ [A]: '200000000' });
            await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
            const { ctx } = ctxFor(redis, walletOnly(confirmations));

            assert.strictEqual(await finishCommit(ctx, TXID, [[A, 200000000]]), 'refused');
            assert.strictEqual((await redis.hgetall('wam:balances'))[A], '200000000',
                'a miner was charged for a payment he has not been sent');
            assert.ok(await redis.get('wam:payment:inflight'),
                'the only record of it is gone');
        });
    }

    await test('a balance already deducted by hand is not deducted again', async () => {
        // The operator followed the old instruction before running this. The
        // commit refuses rather than driving the balance below zero, and the
        // refusal happens before the first write.
        const redis = fakeRedis({ [A]: '0' });
        await redis.set('wam:payment:inflight', JSON.stringify({ txid: TXID }));
        const daemon = fakeNode([out(A, 2), out(POOL, 8)]);
        const { ctx } = ctxFor(redis, daemon);

        assert.strictEqual(await finishCommit(ctx, TXID, [[A, 200000000]]), 'refused');
        assert.strictEqual((await redis.hgetall('wam:balances'))[A], '0',
            'it drove a hand-deducted balance below zero, which is below every '
            + 'payout threshold, so that miner is never paid again');
        assert.ok(await redis.get('wam:payment:inflight'),
            'the marker went on a commit that was refused');
    });

    console.log();
    if (fail.length) {
        console.log(`${RED}${BLD}${fail.length} failed${OFF}, ${pass} passed`);
        fail.forEach((f) => console.log(`  - ${f}`));
        process.exit(1);
    }
    console.log(`${GRN}${BLD}  ${pass} checks: the recovery finishes the commit or ` +
                `changes nothing${OFF}\n`);
})();
