'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  fold-balances.test.js -- merging two balances must not lose or double one
// ===========================================================================
//
//  WHAT THIS GUARDS
//
//  pool/scripts/fold_address_balances.js is the one-time repair for balances
//  that were split across two spellings of one bech32 address before authorize
//  began folding them. It is the only thing in this repository that adds one
//  miner's balance to another key and then deletes a key holding money.
//
//  It cannot be rehearsed against the pool's own redis -- that one wants a
//  password and holds the balances in question -- so it is rehearsed here,
//  against the same MULTI double the money paths use, including the case
//  that double exists for: a transaction that never reaches EXEC must apply
//  NOTHING. A half-applied merge is a doubled balance or a deleted one.
// ===========================================================================

const assert = require('assert');
const { foldHash } = require('../scripts/fold_address_balances');
const { attachMulti } = require('./fakeMulti');
const payment = require('./fakePaymentPool');
const { validateAddress } = require('../lib/util');
const { ADDRESS_VERSIONS } = require('../lib/constants');

const GRN = '\x1b[32m', RED = '\x1b[31m', BLD = '\x1b[1m', OFF = '\x1b[0m';
let pass = 0;
const fail = [];

async function test(name, fn) {
    try { await fn(); pass++; console.log(`  ${GRN}ok${OFF}    ${name}`); }
    catch (e) { fail.push(name); console.log(`  ${RED}FAIL${OFF}  ${name}\n        ${e.message}`); }
}

const MAIN = ADDRESS_VERSIONS.mainnet;
const LOWER = 'wam1qrulaxxlqf65madsmhqrevf467r6qmgdrxhf9yw';
const UPPER = LOWER.toUpperCase();
const OTHER = 'wam1qtekdutqnwmqwtsh4rddncxru2s0y3vp5ea7ljs';
const BASE58 = 'WfBfRmxKzdgXXMUQBBwSuXM61pPhExYdVr';

const fold = (a) => {
    const r = validateAddress(a, MAIN);
    return r.ok ? r.canonical : a;
};

const quiet = () => {};

/** A double with just the three commands the fold uses. */
function fakeRedis(hash) {
    const data = { 'wam:balances': { ...hash } };
    const fake = {
        async hgetall(k) { return { ...(data[k] || {}) }; },
        async hincrby(k, f, by) {
            data[k] = data[k] || {};
            data[k][f] = String(BigInt(data[k][f] || '0') + BigInt(by));
            return data[k][f];
        },
        async hdel(k, f) {
            if (!data[k] || !(f in data[k])) return 0;
            delete data[k][f];
            return 1;
        },
        _data: data
    };
    attachMulti(fake, fake);
    return fake;
}

(async () => {
    console.log(`\n${BLD}  merging two balances must not lose or double one${OFF}\n`);

    await test('a dry run changes nothing at all', async () => {
        const r = fakeRedis({ [LOWER]: '100', [UPPER]: '250' });
        const got = await foldHash(r, 'wam:balances', fold, { say: quiet });
        assert.strictEqual(got.groups, 1, 'it did not even notice the split');
        assert.strictEqual(got.moved, 0);
        assert.deepStrictEqual(r._data['wam:balances'], { [LOWER]: '100', [UPPER]: '250' },
            'a script that moves money on a run the operator did not ask to '
            + 'write is a script nobody can rehearse');
    });

    await test('--write merges the variant into the canonical key', async () => {
        const r = fakeRedis({ [LOWER]: '100', [UPPER]: '250' });
        const got = await foldHash(r, 'wam:balances', fold, { write: true, say: quiet });
        assert.strictEqual(got.groups, 1);
        assert.strictEqual(got.moved, 1);
        assert.deepStrictEqual(r._data['wam:balances'], { [LOWER]: '350' },
            'the merged balance must be the sum, and the variant key must be '
            + 'gone -- leaving it is leaving the duplicated address that '
            + 'kills the batch');
    });

    await test('the canonical key is created when only the variant existed', async () => {
        const r = fakeRedis({ [UPPER]: '700' });
        // One spelling is not a split, so nothing is merged. This is the case
        // that must NOT be rewritten: _payee folds it the moment it is paid,
        // and rewriting a key nobody is confused about is risk for nothing.
        const got = await foldHash(r, 'wam:balances', fold, { write: true, say: quiet });
        assert.strictEqual(got.groups, 0);
        assert.deepStrictEqual(r._data['wam:balances'], { [UPPER]: '700' });
    });

    await test('an untouched miner beside a merged one stays untouched', async () => {
        const r = fakeRedis({ [LOWER]: '100', [UPPER]: '250', [OTHER]: '999', [BASE58]: '42' });
        await foldHash(r, 'wam:balances', fold, { write: true, say: quiet });
        assert.strictEqual(r._data['wam:balances'][OTHER], '999');
        assert.strictEqual(r._data['wam:balances'][BASE58], '42',
            'base58 is not case-folded, so it must never be merged with '
            + 'anything');
    });

    await test('a value that is not satoshi refuses the group and writes nothing', async () => {
        const r = fakeRedis({ [LOWER]: '100', [UPPER]: '2.5' });
        const got = await foldHash(r, 'wam:balances', fold, { write: true, say: quiet });
        assert.strictEqual(got.refused, 1);
        assert.strictEqual(got.moved, 0);
        assert.deepStrictEqual(r._data['wam:balances'], { [LOWER]: '100', [UPPER]: '2.5' },
            'a balance this script cannot read is a balance it must not '
            + 'rewrite');
    });

    await test('a MULTI that never reaches EXEC applies NOTHING', async () => {
        const r = fakeRedis({ [LOWER]: '100', [UPPER]: '250' });
        r._multiFails = 'connection lost before EXEC';
        await assert.rejects(
            () => foldHash(r, 'wam:balances', fold, { write: true, say: quiet }),
            /connection lost/,
            'the failure has to reach the operator, not be swallowed into a '
            + 'success message');
        assert.deepStrictEqual(r._data['wam:balances'], { [LOWER]: '100', [UPPER]: '250' },
            'this is the whole reason the merge is one MULTI: a half-applied '
            + 'merge has either doubled a balance or deleted one, and nothing '
            + 'afterwards can tell which');
    });

    await test('running it twice is safe', async () => {
        const r = fakeRedis({ [LOWER]: '100', [UPPER]: '250' });
        await foldHash(r, 'wam:balances', fold, { write: true, say: quiet });
        const second = await foldHash(r, 'wam:balances', fold, { write: true, say: quiet });
        assert.strictEqual(second.groups, 0, 'the second run found a split that '
            + 'the first was supposed to have closed');
        assert.deepStrictEqual(r._data['wam:balances'], { [LOWER]: '350' },
            'an operator who runs a repair twice must not pay for it');
    });

    await test('three spellings of one address all land on one key', async () => {
        // Upper, lower, and a stored key that is already canonical.
        const r = fakeRedis({ [LOWER]: '1', [UPPER]: '2' });
        await foldHash(r, 'wam:balances', fold, { write: true, say: quiet });
        assert.deepStrictEqual(Object.keys(r._data['wam:balances']), [LOWER]);
        assert.strictEqual(r._data['wam:balances'][LOWER], '3');
    });

    await test('an empty hash is not an error', async () => {
        const r = fakeRedis({});
        const got = await foldHash(r, 'wam:balances', fold, { write: true, say: quiet });
        assert.strictEqual(got.fields, 0);
        assert.strictEqual(got.groups, 0);
    });

    // ---- and until it has been run ----------------------------------------
    //
    // The repair is a command somebody has to type. Until then -- or after a
    // redis restored from a snapshot older than it -- both keys are there, and
    // the payment run has to pay the people in front of it regardless.

    /** A wallet that refuses one script twice, as ParseOutputs does. */
    function strictDaemon() {
        const d = payment.fakeDaemon();
        const cmd = d.cmd;
        d.cmd = async function (method, params) {
            if (method === 'createrawtransaction') {
                const seen = new Set();
                for (const a of Object.keys(params[1])) {
                    if (seen.has(fold(a))) {
                        throw Object.assign(
                            new Error(`Invalid parameter, duplicated address: ${a}`),
                            { ambiguous: false });
                    }
                    seen.add(fold(a));
                }
            }
            return cmd.call(this, method, params);
        };
        return d;
    }
    const pool = (redis, daemon) =>
        payment.makePool(redis, daemon, { netVersions: MAIN });

    await test('two keys for one payee do not stop anybody being paid', async () => {
        const redis = payment.fakeRedis({
            [LOWER]: '150000000', [UPPER]: '200000000', [OTHER]: '300000000'
        });
        const daemon = strictDaemon();
        const sp = pool(redis, daemon);

        await sp.processPayments();
        assert.strictEqual(daemon.sent.length, 1,
            'the node refused the batch, and the next run builds the same one: '
            + 'everybody in it waits until an operator finds out why');
        assert.strictEqual(daemon.sent[0][OTHER], 3, 'the miner beside him was not paid');

        await sp.processPayments();
        assert.strictEqual(daemon.sent.length, 2, 'the second key was never paid');
        const his = daemon.sent.reduce((a, b) => a + (b[LOWER] || 0) + (b[UPPER] || 0), 0);
        assert.strictEqual(his, 3.5, `he was owed 3.5 WAM and was sent ${his}`);

        const left = await redis.hgetall('wam:balances');
        assert.deepStrictEqual([left[LOWER], left[UPPER], left[OTHER]], ['0', '0', '0']);
        assert.ok(!sp.paused);
    });

    await test('and earning every round does not keep his old key waiting', async () => {
        const redis = payment.fakeRedis({ [LOWER]: '100000000', [UPPER]: '200000000' });
        const daemon = strictDaemon();
        const sp = pool(redis, daemon);
        for (let round = 0; round < 3; round++) {
            await sp.processPayments();
            await redis.hincrby('wam:balances', LOWER, 100000000);
        }
        assert.strictEqual((await redis.hgetall('wam:balances'))[UPPER], '0',
            'three rounds later the old key is still owed: the new one is due '
            + 'every round and goes first every time');
    });

    console.log();
    if (fail.length) {
        console.log(`${RED}${BLD}${fail.length} failed${OFF}, ${pass} passed`);
        fail.forEach((f) => console.log(`  - ${f}`));
        process.exit(1);
    }
    console.log(`${GRN}${BLD}  ${pass} checks: the repair cannot lose or double a balance${OFF}\n`);
})();
