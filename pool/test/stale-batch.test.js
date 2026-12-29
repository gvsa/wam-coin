'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  stale-batch.test.js -- a batch decided before the right to pay it
// ===========================================================================
//
//  WHAT THIS GUARDS
//
//  The payment run read balances, built a batch, asked the node for the
//  wallet balance, and only then claimed payment:inflight with SET ... NX.
//  NX answers "is anybody paying right now?". It does not answer "is what I
//  am about to pay still true?", and nothing asked.
//
//  So process A reads balances and stalls -- a garbage collection, a blocked
//  wallet RPC, a machine that swapped. Process B runs the whole round:
//  claims, pays, commits. The commit DELETES the marker, which is exactly
//  what it should do. A wakes up and its NX SUCCEEDS, because B released it,
//  and A broadcasts a batch built from balances that have since been paid.
//  wamCommitPayment then deducted them a second time without ever comparing
//  the amount to what was owed, so the balance went negative -- and a
//  negative balance is below every payout threshold, so that miner is never
//  paid again and nothing says why.
//
//  NX could not have stopped it: the marker was genuinely free. What was
//  stale was the decision.
//
//  Reported by Pixel, 16 December 2026, reproduced locally against one redis
//  and two processes: 2 WAM owed, paid, then 0, then -2, with two broadcasts
//  in the journal.
//
//  HOW THE RACE IS DRIVEN HERE
//
//  Not by sleeping and hoping. The stall is placed exactly where the report
//  places it -- inside the wallet-balance call, which is the one round trip
//  between the balances read and the claim -- and the test waits until A is
//  parked there before letting B run at all. Both pools share one redis and
//  one broadcast log, because the real pair share one redis and one wallet.
// ===========================================================================

const assert = require('assert');
// From the pool's own module, not from the double: a name read from the
// double and missing there is `undefined`, and `redis[undefined] = wrapper`
// wraps nothing while every assertion below still runs.
const { CLAIM_PAYMENT_NAME } = require('../lib/atomic');
const { fakeRedis, fakeDaemon, makePool: make } = require('./fakePaymentPool');

const GRN = '\x1b[32m', RED = '\x1b[31m', BLD = '\x1b[1m', OFF = '\x1b[0m';
let pass = 0;
const fail = [];

async function test(name, fn) {
    try { await fn(); pass++; console.log(`  ${GRN}ok${OFF}    ${name}`); }
    catch (e) { fail.push(name); console.log(`  ${RED}FAIL${OFF}  ${name}\n        ${e.message}`); }
}

/** Two daemons over one broadcast log, the way two pools share one wallet. */
function pair() {
    const sent = [];
    const a = fakeDaemon(); a.sent = sent;
    const b = fakeDaemon(); b.sent = sent;
    return { a, b, sent };
}

(async () => {
    console.log(`\n${BLD}  a batch decided before the right to pay it${OFF}\n`);

    await test('the stale batch pays nobody, and no balance goes negative', async () => {
        const redis = fakeRedis({ addr1: '200000000' });
        const { a, b, sent } = pair();

        // A stalls inside the wallet-balance call: the one round trip the
        // report names, between the balances read and the claim.
        let release, parked;
        const stalled = new Promise((r) => { release = r; });
        const atGate = new Promise((r) => { parked = r; });
        a.getBalance = async () => { parked(); await stalled; return 1000000; };

        const spA = make(redis, a);
        const spB = make(redis, b);

        const runA = spA.processPayments();
        await atGate;                      // A has read balances and built its batch

        await spB.processPayments();       // B runs the whole round and releases the marker
        assert.strictEqual(sent.length, 1, 'B did not pay');
        assert.strictEqual((await redis.hgetall('wam:balances')).addr1, '0',
            'B did not deduct');
        assert.strictEqual(await redis.get('wam:payment:inflight'), null,
            'B left its marker behind');

        release();
        await runA;

        assert.strictEqual(sent.length, 1,
            `the stale batch was broadcast too: ${sent.length} payments for one `
            + 'owed balance, out of the pool\'s own wallet');
        assert.strictEqual((await redis.hgetall('wam:balances')).addr1, '0',
            'the stale batch was deducted a second time. A negative balance is '
            + 'below every payout threshold, so that miner is never paid again '
            + 'and nothing says why.');
    });

    await test('and the stale batch does not take the marker either', async () => {
        const redis = fakeRedis({ addr1: '200000000' });
        const { a, b } = pair();
        let release, parked;
        const stalled = new Promise((r) => { release = r; });
        const atGate = new Promise((r) => { parked = r; });
        a.getBalance = async () => { parked(); await stalled; return 1000000; };

        const spA = make(redis, a);
        const runA = spA.processPayments();
        await atGate;
        await make(redis, b).processPayments();
        release();
        await runA;

        assert.strictEqual(await redis.get('wam:payment:inflight'), null,
            'a batch that paid nothing left a marker standing, which the next '
            + 'start-up reads as an unfinished run and pauses the pool for');
        assert.ok(!spA.paused,
            'a run that lost a race is not a fault: pausing would stop a pool '
            + 'that is working, and there is nothing for a human to check');
    });

    await test('a marker taken during the wallet call is not overwritten', async () => {
        // The property the plain NX already had, kept. The marker appears
        // AFTER the top-of-function check and BEFORE the claim, which is the
        // window NX was added for.
        const redis = fakeRedis({ addr1: '200000000' });
        const daemon = fakeDaemon();
        daemon.getBalance = async () => {
            await redis.set('wam:payment:inflight', '{"startedAt":1,"total":1}', 'NX');
            return 1000000;
        };
        const sp = make(redis, daemon);
        await sp.processPayments();

        assert.strictEqual(daemon.sent.length, 0, 'it paid over another run');
        assert.strictEqual(await redis.get('wam:payment:inflight'),
            '{"startedAt":1,"total":1}',
            'the other run\'s marker was overwritten, so whatever it broadcast '
            + 'is no longer described by anything');
    });

    await test('a balance exactly equal to the payout still claims', async () => {
        // The boundary. A refusal here would stop every full payout, which is
        // most of them: the batch pays what the balance holds.
        const redis = fakeRedis({ addr1: '100000000' });
        const daemon = fakeDaemon();
        await make(redis, daemon).processPayments();

        assert.strictEqual(daemon.sent.length, 1,
            'owed == amount was refused, which refuses an ordinary payout');
        assert.strictEqual((await redis.hgetall('wam:balances')).addr1, '0');
    });

    await test('a balance that disappears before the claim pays nobody', async () => {
        const redis = fakeRedis({ addr1: '200000000' });
        const daemon = fakeDaemon();
        daemon.getBalance = async () => {
            delete redis._hashes['wam:balances'].addr1;
            return 1000000;
        };
        const sp = make(redis, daemon);
        await sp.processPayments();

        assert.strictEqual(daemon.sent.length, 0,
            'it paid an address that no longer owes anything at all');
        assert.strictEqual(await redis.get('wam:payment:inflight'), null);
    });

    await test('the commit refuses a deduction that would go below zero', async () => {
        // The last gate. wamClaimPayment is what stops a stale batch being
        // broadcast; this is what the ledger does if one arrives anyway --
        // an operator script, a restored redis, a hand-edited balance. By then
        // the money is on the network, so it refuses and fetches a human
        // rather than guessing, which is this pool's standing trade: the safe
        // failure is a delayed payment and the unsafe one is a duplicate.
        const redis = fakeRedis({ addr1: '200000000' });
        const daemon = fakeDaemon();
        const claim = redis[CLAIM_PAYMENT_NAME];
        redis[CLAIM_PAYMENT_NAME] = async (...args) => {
            const got = await claim(...args);
            redis._hashes['wam:balances'].addr1 = '0';   // paid behind its back
            return got;
        };
        const sp = make(redis, daemon);
        await sp.processPayments();

        assert.strictEqual(daemon.sent.length, 1, 'the payment was not sent');
        assert.strictEqual((await redis.hgetall('wam:balances')).addr1, '0',
            'the commit drove the balance below zero');
        assert.strictEqual(await redis.sismember('wam:payments:done', 'txid-1'), 0,
            'a refused commit recorded itself as done');
        assert.ok(await redis.get('wam:payment:inflight'),
            'the commit was refused and the marker went anyway, so nothing is '
            + 'left to tell the next run what was broadcast');
        assert.strictEqual(sp.paused, true,
            'the money is on the network and the books would not follow: that '
            + 'stops payments and fetches an operator');
    });

    await test('an ordinary round is untouched by any of it', async () => {
        const redis = fakeRedis({ addr1: '500000000', addr2: '300000000' });
        const daemon = fakeDaemon();
        const sp = make(redis, daemon);
        await sp.processPayments();

        assert.strictEqual(daemon.sent.length, 1);
        assert.strictEqual((await redis.hgetall('wam:balances')).addr1, '0');
        assert.strictEqual((await redis.hgetall('wam:balances')).addr2, '0');
        assert.strictEqual((await redis.hgetall('wam:paid')).addr2, '300000000');
        assert.strictEqual(await redis.get('wam:payment:inflight'), null);
        assert.ok(!sp.paused);
    });

    console.log();
    if (fail.length) {
        console.log(`${RED}${BLD}${fail.length} failed${OFF}, ${pass} passed`);
        fail.forEach((f) => console.log(`  - ${f}`));
        process.exit(1);
    }
    console.log(`${GRN}${BLD}  ${pass} checks: the batch is checked where it is claimed${OFF}\n`);
})();
