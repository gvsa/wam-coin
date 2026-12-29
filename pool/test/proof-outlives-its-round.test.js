'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  One unit of work is counted once, whatever became of the block after it
// ===========================================================================
//
//      node pool/test/proof-outlives-its-round.test.js
//
//  A share is counted once because the pool remembers its proof of work. That
//  memory used to end with the round: recording a block emptied it, and kept
//  the PPLNS window those shares were counted in. When the block then left
//  the chain and the tip was the old one again, the pool handed out the same
//  work a second time, the old header was valid for it, and the same proof
//  was counted again -- for the miner who had kept his shares, out of the
//  others' part of the window.
//
//  Reported by Sayuri Jo on 8 December 2026.
//
//  The real JobManager and the real ShareProcessor are driven here, over a
//  double for redis and one for RandomX. The scripts themselves are run
//  against a real redis by atomic-against-redis.test.js.
// ===========================================================================

const assert = require('assert');
const crypto = require('crypto');
const fs = require('fs');
const Module = require('module');
const os = require('os');
const path = require('path');

// The addon is not built on every machine, and this is not about hashing. One
// header gives one hash, always above any block's target and below the share's.
const load = Module._load;
Module._load = function (request, parent, isMain) {
    if (!/native$/.test(request)) return load(request, parent, isMain);
    return {
        configure() {},
        async hash(_seed, header) {
            const h = crypto.createHash('sha256').update(header).digest();
            h[31] = 0x01;
            return h;
        }
    };
};
const JobManager = require('../lib/jobManager');
Module._load = load;

const ShareProcessor = require('../lib/shareProcessor');
const { NTIME_ROLL_SECONDS, PROOF_MEMORY_SECONDS } = require('../lib/constants');
const { attachAtomic } = require('./fakeAtomic');
const { attachMulti } = require('./fakeMulti');

const GRN = '\x1b[32m', RED = '\x1b[31m', BLD = '\x1b[1m', OFF = '\x1b[0m';
let pass = 0;
const fail = [];

async function test(name, fn) {
    try { await fn(); pass++; console.log(`  ${GRN}ok${OFF}    ${name}`); }
    catch (e) { fail.push(name); console.log(`  ${RED}FAIL${OFF}  ${name}\n        ${e.message}`); }
}

const quiet = { info() {}, warn() {}, error() {}, debug() {} };
const RPC = JSON.parse(fs.readFileSync(
    path.join(__dirname, 'fixtures', 'blocktemplate.mainnet.json'), 'utf8'));

const OLD_TIP = RPC.previousblockhash;
const BLOCK_1 = 'c1'.repeat(32), BLOCK_2 = 'c2'.repeat(32);
const NTIME_REFUSED = 26, DUPLICATE = 22;

const journals = fs.mkdtempSync(path.join(os.tmpdir(), 'wam-proof-'));

/** A pool, a node whose tip and clock are ours, and two miners. */
function pool(rewardMode = 'pplns') {
    const hashes = new Map(), lists = new Map(), sets = new Map(), plain = new Map();
    const of = (m, k, make) => { if (!m.has(k)) m.set(k, make()); return m.get(k); };
    const hash = (k) => of(hashes, k, () => new Map());
    const list = (k) => of(lists, k, () => []);
    const set = (k) => of(sets, k, () => new Set());
    const redis = {
        async hgetall(k) { return Object.fromEntries(hash(k)); },
        async hexists(k, f) { return hash(k).has(f) ? 1 : 0; },
        async sismember(k, v) { return set(k).has(v) ? 1 : 0; },
        async lrange(k, a, b) { return list(k).slice(a, b === -1 ? undefined : b + 1); },
        async get(k) { return plain.has(k) ? plain.get(k) : null; }
    };
    attachAtomic(redis, hash, list, {
        members: set,
        zadd() { /* the hash-rate set is not read here */ },
        drop(k) { for (const m of [hashes, lists, sets, plain]) m.delete(k); },
        fee(k, n) { plain.set(k, String(Number(plain.get(k) || 0) + n)); }
    });
    attachMulti(redis);

    const accounts = new ShareProcessor(redis, {},
        { redisPrefix: 'wam', coinbaseMaturity: 100, rewardMode,
          paymentJournal: path.join(journals, `${rewardMode}-${crypto.randomUUID()}.log`) },
        quiet);
    accounts.setNetworkDifficulty(20);

    const node = { tip: OLD_TIP, slowBy: 0 };
    const jobs = new JobManager(
        { async getBlockTemplate() {
            return { ...JSON.parse(JSON.stringify(RPC)), previousblockhash: node.tip,
                     curtime: Math.floor(Date.now() / 1000) - node.slowBy };
        } },
        { poolAddress: 'wam1qrulaxxlqf65madsmhqrevf467r6qmgdrxhf9yw',
          netVersions: { bech32: 'wam', pubKeyHash: 0x49, scriptHash: 0x05 },
          coinbaseSignature: '/WAM/' }, quiet);
    jobs._record = (share) => accounts.recordShare(share);

    return {
        redis, node, list,
        round: () => Object.fromEntries(hash('wam:round')),
        window: () => list('wam:pplns').map((e) => JSON.parse(e).w),
        /** The node's tip moves, and the pool sees it. */
        async tip(hashOfTip) { node.tip = hashOfTip; await jobs.refreshTemplate(true); },
        async found(blockHash) {
            const record = await accounts.recordBlock({
                blockHash, height: RPC.height, worker: 'Whonest.rig',
                coinbaseValue: 5000000000, distributableValue: 4750000000,
                devFeeAmount: 250000000 });
            assert.ok(record, 'the block was not recorded, so nothing here means anything');
        },
        send(worker, nonce, nTime) {
            return jobs.processShare({
                jobId: jobs.currentJob.jobId, extranonce1: Buffer.from('aabbccdd', 'hex'),
                extranonce2Hex: '00000001', nTimeHex: nTime.toString(16).padStart(8, '0'),
                nonceHex: nonce.toString(16).padStart(8, '0'), workerName: worker,
                difficulty: 1e-8, ipAddress: '127.0.0.1' });
        }
    };
}

(async () => {
    console.log(`\n${BLD}  one unit of work, counted once${OFF}\n`);

    const realNow = Date.now;
    let clock = 1798000000;
    Date.now = () => clock * 1000;

    /** Two shares at the old tip; then our block, and the tip is back. */
    async function replayAfter(blocks, rewardMode) {
        const p = pool(rewardMode);
        await p.tip(OLD_TIP);
        const ahead = clock + NTIME_ROLL_SECONDS;
        assert.strictEqual((await p.send('Wgreedy.rig', 7, ahead)).valid, true);
        assert.strictEqual((await p.send('Whonest.rig', 8, clock)).valid, true);
        for (const b of blocks) {
            await p.found(b);
            clock += 5;
            await p.tip(b);
        }
        clock += 5;
        await p.tip(OLD_TIP);
        return { p, answer: await p.send('Wgreedy.rig', 7, ahead) };
    }

    await test('a proof counted before our block is not counted again after it', async () => {
        const { p, answer } = await replayAfter([BLOCK_1]);
        assert.deepStrictEqual(p.window(), ['Whonest.rig', 'Wgreedy.rig'],
            'one unit of work holds two entries in the window');
        assert.strictEqual(answer.valid, false);
        assert.strictEqual(answer.error[0], DUPLICATE,
            `the miner was answered ${JSON.stringify(answer.error)}`);
    });

    await test('nor after two of our blocks', async () => {
        const { p, answer } = await replayAfter([BLOCK_1, BLOCK_2]);
        assert.strictEqual(answer.valid, false);
        assert.strictEqual(p.window().length, 2);
    });

    await test('nor in a pool that pays by the round', async () => {
        const { p, answer } = await replayAfter([BLOCK_1], 'prop');
        assert.strictEqual(answer.valid, false);
        assert.deepStrictEqual(p.round(), {},
            'the new round was opened with work of the old one');
    });

    await test('new work at the old tip is counted', async () => {
        const { p } = await replayAfter([BLOCK_1]);
        assert.strictEqual((await p.send('Whonest.rig', 9, clock)).valid, true,
            'honest work was refused as a duplicate');
        assert.strictEqual(p.window().length, 3);
    });

    await test('the memory is bounded by time', async () => {
        const p = pool();
        await p.tip(OLD_TIP);
        await p.send('Whonest.rig', 1, clock);
        await p.send('Whonest.rig', 2, clock);
        assert.strictEqual(p.redis._proofs('wam:pow:credited').size, 2);
        clock += PROOF_MEMORY_SECONDS;
        await p.tip(OLD_TIP);
        await p.send('Whonest.rig', 3, clock);
        assert.strictEqual(p.redis._proofs('wam:pow:credited').size, 1,
            'proofs that no job can take any more are still held');
    });

    await test('and no header lives longer than the memory of it', async () => {
        const p = pool();
        await p.tip(OLD_TIP);
        const latest = clock + NTIME_ROLL_SECONDS;
        const tooFar = await p.send('Wgreedy.rig', 7, latest + 1);
        assert.strictEqual(tooFar.valid, false);
        assert.strictEqual(tooFar.error[0], NTIME_REFUSED,
            'a header may be dated further ahead than the memory allows for');
        assert.strictEqual((await p.send('Wgreedy.rig', 7, latest)).valid, true);

        // The slowest clock a node can have and still follow the chain: two
        // hours, Core's MAX_FUTURE_BLOCK_TIME.
        p.node.slowBy = 2 * 60 * 60;
        clock += PROOF_MEMORY_SECONDS + 1;
        await p.found(BLOCK_1);
        await p.tip(BLOCK_1);
        await p.tip(OLD_TIP);
        const late = await p.send('Wgreedy.rig', 7, latest);
        assert.strictEqual(late.valid, false);
        assert.strictEqual(late.error[0], NTIME_REFUSED,
            'the proof has been forgotten and its header is still taken');
    });

    Date.now = realNow;
    fs.rmSync(journals, { recursive: true, force: true });

    console.log();
    if (fail.length) {
        console.log(`${RED}${BLD}${fail.length} failed${OFF}, ${pass} passed`);
        fail.forEach((f) => console.log(`  - ${f}`));
        process.exit(1);
    }
    console.log(`${GRN}${BLD}  ${pass} checks: a proof outlives its round${OFF}\n`);
})();
