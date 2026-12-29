// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  ban-counts-the-right-shares.test.js
// ===========================================================================
//
//      node pool/test/ban-counts-the-right-shares.test.js
//
//  WHY THIS EXISTS
//
//  Three findings in one branch of stratumServer._onSubmit.
//
//  1. THE COUNTER THAT BANS WAS PER CONNECTION.
//
//     shares.invalid lives on the client object, so fifty bad shares and a
//     reconnect started the tally at zero. An attacker who counts to
//     forty-nine and drops the socket is never banned, and the threshold is
//     a number he chooses to stay under. The ban itself was always by IP;
//     only the counting was not. Reported by mpit, 10 December 2026, and by
//     Pixel on the 16th -- the later of the two.
//
//  2. A SHARE WE ASKED HIM TO SEND AGAIN WAS COUNTED AGAINST HIM.
//
//     The branch is every answer that is not valid. UNAVAILABLE and BUSY
//     both say "please resubmit" in their own text: the share was good, the
//     pool could not take it, and jobManager released the miner's claim so
//     he can send it again. Fifty of those during a redis blip or a RandomX
//     saturation banned the address for ten minutes -- and a legitimate farm
//     behind one NAT with it. The saturation case was CREATED by the fix for
//     dang150296's report, whose in-flight bound answers BUSY. Reported by
//     Pixel, 16 December 2026.
//
//  3. send() NEVER LOOKED AT writableLength.
//
//     A client that completes the handshake and then stops reading its
//     socket accumulates every reply and every job broadcast in this
//     process's heap. Pixel measured eight of them at 6.62 MB and climbing,
//     from one address, with no mining and no hostile payload.
//
//  WHAT IS CHECKED
//
//  The real StratumServer and the real Client, over a loopback socket, with
//  a jobManager double that answers whatever a case needs. No redis, no
//  daemon, no RandomX.
// ===========================================================================
'use strict';

const assert = require('assert');
const net = require('net');
const { EventEmitter } = require('events');

const StratumServer = require('../lib/stratumServer');
const { ADDRESS_VERSIONS } = require('../lib/constants');

const GRN = '\x1b[32m', RED = '\x1b[31m', BLD = '\x1b[1m', OFF = '\x1b[0m';
let pass = 0;
const failed = [];

const quiet = { info() {}, warn() {}, error() {}, debug() {} };

async function test(name, fn) {
    try { await fn(); pass++; console.log(`  ${GRN}ok${OFF}    ${name}`); }
    catch (e) {
        failed.push(name);
        console.log(`  ${RED}FAIL${OFF}  ${name}\n        ${e.message}`);
    }
}

// These cases are about _onSubmit and send(), not about address parsing, so
// the connection is put into the authorized state directly rather than
// through a bech32 string this file would then have to keep valid.
// address-case-fold.test.js owns the address question.
const ADDR = 'Wtestminerpayoutaddress';

function makeServer(extra = {}) {
    const jobManager = new EventEmitter();
    jobManager.currentJob = null;
    jobManager.getStatus = () => ({ currentJob: null });
    let en = 0;
    jobManager.nextExtranonce1 = () => {
        const b = Buffer.alloc(4);
        b.writeUInt32BE(++en);
        return b;
    };
    // Replaced per case.
    jobManager.processShare = async () => ({ valid: true });

    const server = new StratumServer(jobManager, {
        ports: [{ port: 0 }],
        netVersions: ADDRESS_VERSIONS.testnet,
        banDurationMs: 600000,
        ...extra
    }, quiet);
    return { server, jobManager };
}

/**
 * One client object attached to a real socket pair, without a listener.
 *
 * StratumServer.listen() binds ports; these cases are about the Client and
 * the server's tallies, so the socket is made here and handed to the same
 * code path _onConnection uses.
 */
function fakeSocket(ip = '203.0.113.7') {
    const s = new EventEmitter();
    s.destroyed = false;
    s.writableLength = 0;
    s.remoteAddress = ip;
    s.written = [];
    s.write = (chunk) => {
        s.written.push(chunk);
        s.writableLength += Buffer.byteLength(chunk);
        return s.writableLength < 65536;
    };
    s.setKeepAlive = () => {};
    s.setNoDelay = () => {};
    s.setEncoding = () => {};
    s.setTimeout = () => {};
    s.pause = () => {};
    s.resume = () => {};
    s.destroy = () => { s.destroyed = true; s.emit('close'); };
    s.end = () => { s.destroyed = true; };
    return s;
}

function connect(server, ip) {
    const sock = fakeSocket(ip);
    server._onConnection(sock, { port: 3333 });
    const client = [...server.clients.values()].pop();
    return { sock, client };
}

function authorize(client) {
    client.authorized = true;
    client.address = ADDR;
    client.workerName = `${ADDR}.rig1`;
    client.subscribed = true;
    client.extranonce1 = Buffer.from([1, 2, 3, 4]);
    // The real factory: onShare pushes into timeBuffer, so a hand-made state
    // crashes the valid-share path.
    client.varDiffState = client.server.varDiff.createState(1);
}

async function submit(client, n) {
    for (let i = 0; i < n; i++) {
        // mining.submit is [worker, jobId, extranonce2, ntime, nonce]; the
        // handler skips the first and refuses fewer than five.
        await client._onSubmit(2, [ADDR, 'j1', '00000000', '00000000', '00000000']);
    }
}

(async () => {
    console.log(`\n${BLD}  a ban counts what the miner did wrong${OFF}\n`);

    // ---- 1. the tally survives a reconnect -------------------------------
    await test('fifty bad shares and a new socket do not reset the count',
               async () => {
        const { server, jobManager } = makeServer();
        jobManager.processShare = async () => ({
            valid: false, error: [23, 'share above target', null], ourFault: false
        });

        // Forty across one connection, then the attacker drops it.
        const a = connect(server, '203.0.113.7');
        authorize(a.client);
        await submit(a.client, 40);
        assert.ok(!server.bans.has('203.0.113.7'), 'banned too early');
        a.client.disconnect();

        // And twenty more from a fresh one. Per connection that is 20 and
        // nothing happens; per address it is 60 and the ban is due.
        const b = connect(server, '203.0.113.7');
        authorize(b.client);
        await submit(b.client, 20);

        assert.ok(server.bans.has('203.0.113.7'),
            'the tally restarted with the socket, so an attacker who counts '
            + 'to forty-nine and reconnects is never banned and the threshold '
            + 'is a number he picks');
        server.close();
    });

    // The other half of mpit's sentence: "other already-open connections from
    // the same IP are not dropped either".
    await test('and the ban closes every connection the address holds',
               async () => {
        const { server, jobManager } = makeServer();
        jobManager.processShare = async () => ({
            valid: false, error: [23, 'share above target', null], ourFault: false
        });
        const his = [1, 2, 3, 4, 5].map(() => connect(server, '203.0.113.8'));
        const other = connect(server, '198.51.100.8');
        for (const c of [...his, other]) authorize(c.client);

        await submit(his[0].client, 51);

        assert.ok(server.bans.has('203.0.113.8'), 'fifty-one did not ban');
        const open = his.filter((c) => !c.sock.destroyed).length;
        assert.strictEqual(open, 0,
            `${open} of his connections are still open under the ban, and go on `
            + 'submitting for as long as he keeps them open');
        assert.ok(!other.sock.destroyed,
            'somebody else was disconnected for it');
        assert.strictEqual(server.clients.size, 1);
        server.close();
    });

    await test('and connecting is not something we remember a stranger for',
               async () => {
        const { server } = makeServer();
        for (let i = 0; i < 2000; i++) {
            connect(server, `10.${i >> 16 & 255}.${i >> 8 & 255}.${i & 255}`)
                .sock.destroy();
        }
        assert.strictEqual(server.strikes.size, 0,
            `${server.strikes.size} tallies for addresses that never sent a `
            + 'share: the size of that map is a stranger\'s to choose');
        server.close();
    });

    // ---- 2. a refusal that is ours is not his ----------------------------
    for (const [label, error] of [
        ['BUSY', [20, 'verification queue full, please resubmit', null]],
        ['UNAVAILABLE', [20, 'share not recorded, please resubmit', null]]
    ]) {
        await test(`two hundred ${label} refusals ban nobody`, async () => {
            const { server, jobManager } = makeServer();
            jobManager.processShare = async () => ({
                valid: false, error, ourFault: true
            });

            const c = connect(server, '198.51.100.9');
            authorize(c.client);
            await submit(c.client, 200);

            assert.ok(!server.bans.has('198.51.100.9'),
                `${label} says "please resubmit" in its own text: the share `
                + 'was good and the pool could not take it. Banning for it '
                + 'takes out a legitimate farm behind one NAT, for ten '
                + 'minutes, during the fault that caused it');
            assert.strictEqual(c.client.shares.invalid, 0,
                'it was counted as an invalid share');
            assert.strictEqual(c.client.shares.deferred, 200,
                'and not counted anywhere an operator can see it');
            server.close();
        });
    }

    await test('and a real bad share still bans, mixed in with them',
               async () => {
        const { server, jobManager } = makeServer();
        let ours = true;
        jobManager.processShare = async () => (ours
            ? { valid: false, error: [20, 'verification queue full, please resubmit', null], ourFault: true }
            : { valid: false, error: [23, 'share above target', null], ourFault: false });

        const c = connect(server, '198.51.100.10');
        authorize(c.client);
        await submit(c.client, 100);          // ours: no ban
        assert.ok(!server.bans.has('198.51.100.10'));
        ours = false;
        await submit(c.client, 60);           // his: the ban is due

        assert.ok(server.bans.has('198.51.100.10'),
            'the deferred refusals made the pool forgiving of real garbage');
        server.close();
    });

    await test('and a farm with one broken rig is not banned on the ratio',
               async () => {
        // Sixty bad shares against a thousand good ones is a broken rig, and
        // the ratio is what tells it from an attacker. Both are counted per
        // address now, so the ratio has to be counted there too.
        const { server, jobManager } = makeServer();
        let good = true;
        jobManager.processShare = async () => (good
            ? { valid: true }
            : { valid: false, error: [23, 'share above target', null], ourFault: false });

        const c = connect(server, '198.51.100.11');
        authorize(c.client);
        await submit(c.client, 1000);
        good = false;
        await submit(c.client, 60);

        assert.ok(!server.bans.has('198.51.100.11'),
            'a farm sending a thousand good shares and sixty bad ones was '
            + 'banned, because only the bad ones were counted against the '
            + 'address');
        server.close();
    });

    // ---- what an address has shown, and what the queue does with it ---------
    const { WORKED, UNKNOWN, RUBBISH } = require('../lib/verifyQueue');
    assert.strictEqual(new Set([WORKED, UNKNOWN, RUBBISH]).size, 3, 'there are not three standings');
    const bad = { valid: false, error: [23, 'share above target', null], ourFault: false };

    await test('an address is known by its work, and by its rubbish', async () => {
        const { server, jobManager } = makeServer();
        const seen = [];
        let answer = bad;
        jobManager.processShare = async (s) => { seen.push(s.standing); return answer; };
        const { client } = connect(server, '203.0.113.21');
        authorize(client);
        await submit(client, 6);
        assert.deepStrictEqual(seen, [UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN, RUBBISH],
            'a few bad shares are a rig finding its feet, and after them a stranger is not one');
        server.close();
    });

    // Two hundred addresses, each with one share it had really worked for,
    // took 62 of 149 shares away from eight miners in the laboratory: one good
    // share had bought nine looks at rubbish, all of them in the front row.
    await test('and one good share buys one bad one, not nine', async () => {
        const { server, jobManager } = makeServer();
        const seen = [];
        let answer = { valid: true };
        jobManager.processShare = async (s) => { seen.push(s.standing); return answer; };
        const { client } = connect(server, '203.0.113.24');
        authorize(client);
        await submit(client, 1);
        answer = bad;
        await submit(client, 10);
        assert.deepStrictEqual(seen, [UNKNOWN, WORKED, ...Array(8).fill(UNKNOWN), RUBBISH]);
        // And a miner is somebody who sends more work than rubbish.
        const farm = connect(server, '203.0.113.25').client;
        authorize(farm);
        answer = { valid: true };
        await submit(farm, 40);
        answer = bad;
        await submit(farm, 30);
        assert.strictEqual(server.standing('203.0.113.25'), WORKED, 'a farm lost its place to one broken rig');
        server.close();
    });

    await test('a miner is still a miner when the tally starts again', async () => {
        const { server, jobManager } = makeServer({ strikeWindowMs: 1000 });
        jobManager.processShare = async () => ({ valid: true });
        const { client } = connect(server, '203.0.113.22');
        authorize(client);
        await submit(client, 1);
        const s = server.strikes.get('203.0.113.22');
        s.since -= 5000;
        server.forget();
        assert.strictEqual(server.standing('203.0.113.22'), WORKED,
            'every ten minutes the miners would stand in line with the crowd');
        const again = server.strikes.get('203.0.113.22');
        again.lastValid -= 5000;
        again.since -= 5000;
        server.forget();
        assert.strictEqual(server.strikes.size, 0, 'and one who left is remembered for ever');
        server.close();
    });

    await test('hanging up does not buy another two hundred and forty lines', async () => {
        const { server } = makeServer();
        const line = JSON.stringify({ id: 1, method: 'mining.extranonce.subscribe' }) + '\n';
        let read = 0;
        for (let i = 0; i < 40; i++) {
            const { sock, client } = connect(server, '203.0.113.23');
            if (sock.destroyed) continue;
            for (let n = 0; n < 200 && !sock.destroyed; n++) { client._onData(line); read++; }
            sock.destroy();
        }
        assert.ok(read <= 1000, `${read} lines were read from one address in one instant`);
        const other = connect(server, '198.51.100.23');
        assert.ok(!other.sock.destroyed, 'somebody else was refused for it');
        // A farm that is working may talk as much as its connections allow,
        // and that is a number too: one good share is not a season ticket.
        server.strike('203.0.113.23', 'valid');
        assert.ok(!connect(server, '203.0.113.23').sock.destroyed, 'a farm was cut off mid-work');
        read = 0;
        for (let i = 0; i < 400; i++) {
            const { sock, client } = connect(server, '203.0.113.23');
            if (sock.destroyed) continue;
            for (let n = 0; n < 200 && !sock.destroyed; n++) { client._onData(line); read++; }
            sock.destroy();
        }
        assert.ok(read > 20000 && read <= 128 * 240 + 200,
            `${read} lines were read from an address that has 128 connections of 240`);
        server.close();
    });

    await test('and an IPv6 customer is his network, not one address in it', async () => {
        const { server, jobManager } = makeServer();
        jobManager.processShare = async () => bad;
        for (let i = 1; i <= 60; i++) {
            const c = connect(server, `2001:db8:7:9::${i.toString(16)}`);
            if (c.sock.destroyed) break;
            authorize(c.client);
            await submit(c.client, 1);
        }
        assert.ok(connect(server, '2001:db8:7:9:abcd::1').sock.destroyed,
            'sixty addresses out of one /64 are sixty strangers');
        assert.ok(!connect(server, '2001:db8:7:a::1').sock.destroyed, 'his neighbour is banned too');
        server.close();
    });

    // ---- 3. what he sends is not what we send back -----------------------
    //
    // Pixel's measurement used the unknown-method reply as the amplifier: a
    // 16 KB name came back as a 16 KB reply. The id comes back in EVERY reply,
    // so it was the same amplifier with a method we do know.
    await test('a page of method name is not a page of reply', async () => {
        const { server } = makeServer();
        const c = connect(server, '203.0.113.30');
        c.client._onData(JSON.stringify({ id: 1, method: 'm'.repeat(16000) }) + '\n');
        c.client._onData(JSON.stringify({ id: 2, method: [['x']] }) + '\n');
        await new Promise((r) => setImmediate(r));
        assert.strictEqual(c.sock.written.length, 2, 'it was not answered');
        const longest = Math.max(...c.sock.written.map((w) => w.length));
        assert.ok(longest < 256, `the reply is ${longest} bytes long`);
        assert.ok(!c.sock.destroyed, 'a typing error is not an attack');
        server.close();
    });

    for (const [label, line] of [
        ['a page of id', JSON.stringify({ id: 'i'.repeat(16000), method: 'mining.multi_version' })],
        ['an id that is a list', '{"id":[[[1]]],"method":"mining.multi_version"}'],
        ['a bare null', 'null'],
        ['a bare list', '[1,2,3]']
    ]) {
        await test(`${label} is not stratum, and closes the connection`, async () => {
            const errors = [];
            const { server } = makeServer();
            server.log = { ...quiet, error: (m) => errors.push(m) };
            const c = connect(server, '203.0.113.31');
            c.client._onData(line + '\n');
            await new Promise((r) => setImmediate(r));
            assert.ok(c.sock.destroyed, 'the connection is still open');
            assert.strictEqual(c.sock.written.length, 0, 'and it was answered');
            assert.deepStrictEqual(errors, [],
                'and a stranger wrote to the error log');
            server.close();
        });
    }

    await test('and the ids real miners use are answered as they came', async () => {
        const { server } = makeServer();
        const c = connect(server, '203.0.113.32');
        const ids = [1, 0, 'c0a80001-7d3f-4b1a-9f00-6a1b2c3d4e5f', null];
        for (const id of ids) {
            c.client._onData(JSON.stringify({ id, method: 'mining.multi_version' }) + '\n');
        }
        await new Promise((r) => setImmediate(r));
        assert.deepStrictEqual(c.sock.written.map((w) => JSON.parse(w).id), ids);
        server.close();
    });

    // ---- 4. a client that will not read is closed ------------------------
    await test('a client that never reads its socket is disconnected',
               async () => {
        const { server } = makeServer({ sendLimitBytes: 4096 });
        const c = connect(server, '203.0.113.20');
        // The socket accepts writes and never drains, which is what a stopped
        // client looks like from here.
        for (let i = 0; i < 500 && !c.sock.destroyed; i++) {
            c.client.send({ id: null, method: 'mining.notify', params: ['x'.repeat(64)] });
        }
        assert.ok(c.sock.destroyed,
            'the queue grew without bound in this process. A stratum client '
            + 'that is not reading is not mining, so there is nothing the '
            + 'memory is protecting');
        assert.ok(c.sock.writableLength > 4096,
            'the fixture never reached the bound, so the case proves nothing');
        server.close();
    });

    await test('and a client that drains is left alone', async () => {
        const { server } = makeServer({ sendLimitBytes: 4096 });
        const c = connect(server, '203.0.113.21');
        for (let i = 0; i < 500; i++) {
            c.client.send({ id: null, method: 'mining.notify', params: ['x'] });
            c.sock.writableLength = 0;            // the kernel took it
        }
        assert.ok(!c.sock.destroyed,
            'a miner reading its socket normally was disconnected, which is '
            + 'worse than the fault');
        server.close();
    });

    await test('and the bound is not reached by an ordinary session',
               async () => {
        const { server } = makeServer();        // the shipped default
        const c = connect(server, '203.0.113.22');
        authorize(c.client);
        // A day of job broadcasts at one every two minutes, with nothing
        // draining at all -- which no real client does.
        for (let i = 0; i < 720 && !c.sock.destroyed; i++) {
            c.client.send({ id: null, method: 'mining.notify',
                            params: ['j' + i, '00'.repeat(32)] });
        }
        assert.ok(!c.sock.destroyed,
            `the default bound (${c.client.sendLimit}) is tighter than a day `
            + 'of undrained job broadcasts, so it would close honest miners');
        server.close();
    });

    console.log();
    if (failed.length) {
        console.log(`${RED}${BLD}  ${failed.length} failed${OFF}`);
        for (const f of failed) console.log(`        ${f}`);
        process.exit(1);
    }
    console.log(`${GRN}${BLD}  ${pass} passed: the ban is for what he sent, `
                + `not for what we could not take${OFF}\n`);
})();
