'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ---------------------------------------------------------------------------
// How the bot learns that a version is out, and what it says about it.
//
// A version is out when wamcoin.org has its files, the list of them is signed,
// and a tag says what it is. Every request is answered here, so the test runs
// without a network.
// ---------------------------------------------------------------------------

const assert = require('assert');
const https = require('https');
const { EventEmitter } = require('events');

const A = require('../announce');
const C = require('../lib/clients');
const { toTelegram } = require('../lib/markup');

let pass = 0;
const fail = [];

async function test(name, fn) {
    try { await fn(); pass++; console.log(`  \x1b[32mok\x1b[0m    ${name}`); }
    catch (e) { fail.push(name); console.log(`  \x1b[31mFAIL\x1b[0m  ${name}\n        ${e.message}`); }
}

const DOWNLOADS = 'https://wamcoin.org/downloads/';
const index = (...tags) => '<a href="../">../</a>' + tags.map((t) => `<a href="${t}/">${t}/</a>`).join('\n');
const tagJson = (name, message) => JSON.stringify({ name, message });
const NOTE = 'WAM Coin v0.1.18 \u2014 a title\n\nThe first paragraph.\n\nThe second.\n';

/** Answer every request from `pages`: a string, a status code, or silence. */
async function withPages(pages, fn) {
    const asked = [];
    const real = https.get;
    https.get = (url, opts, cb) => {
        asked.push(String(url));
        const req = new EventEmitter();
        req.destroy = () => {};
        const key = Object.keys(pages).find((k) => String(url).startsWith(k));
        setImmediate(() => {
            const page = pages[key];
            if (page === undefined) return req.emit('error', new Error('unreachable'));
            const res = new EventEmitter();
            res.statusCode = typeof page === 'number' ? page : 200;
            res.resume = () => {};
            cb(res);
            if (typeof page === 'string') res.emit('data', Buffer.from(page));
            res.emit('end');
        });
        return req;
    };
    try { return { result: await fn(), asked }; } finally { https.get = real; }
}

/** One turn of the bot, with the signature check answering `signed`. */
async function turn(pages, state, signed = 0) {
    const child = require('child_process');
    const real = child.spawnSync;
    child.spawnSync = () => ({ status: signed, stdout: signed ? '  FAIL  not signed' : '', stderr: '' });
    const rpc = {
        async call(m) {
            if (m === 'getblockchaininfo') return { blocks: 9, chain: 'main', difficulty: 1, bestblockhash: 'aa' };
            if (m === 'getmininginfo') return { networkhashps: 100 };
            if (m === 'getblockheader') return { time: Math.floor(Date.now() / 1000) };
            return null;
        }
    };
    const cfg = { heartbeatHours: 24, heartbeatHourUtc: 12, stallMinutes: 60,
                  milestoneHeights: [], announceReleases: true };
    const st = { lastHeight: 9, lastHeightAt: Date.now(), lastHeartbeatAt: Date.now(),
                 milestonesSeen: [], ...state };
    const logged = [];
    try {
        const { result, asked } = await withPages(pages, () => A.tick(cfg, rpc, st, (m) => logged.push(m)));
        return { said: result.messages, ops: result.opsOnly, st, asked, logged };
    } finally { child.spawnSync = real; }
}

const GITLAB = 'https://gitlab.com/api/';
const GITEA = 'https://gitea.com/api/';

(async () => {
    console.log('\n=== the newest version is the newest one that can be downloaded ===');

    await test('read as numbers, so v0.1.18 is after v0.1.9', async () => {
        const { result } = await withPages({ [DOWNLOADS]: index('v0.1.9', 'v0.1.18', 'v0.1.17') },
            () => C.newestDownload(DOWNLOADS));
        assert.strictEqual(result, 'v0.1.18');
    });
    await test('a page with no version, an error, or no answer is null', async () => {
        for (const pages of [{ [DOWNLOADS]: '<h1>soon</h1>' }, { [DOWNLOADS]: 503 }, {}]) {
            const { result } = await withPages(pages, () => C.newestDownload(DOWNLOADS));
            assert.strictEqual(result, null);
        }
    });

    console.log('\n=== its tag says what it is, from either home ===');

    await test('GitLab answers', async () => {
        const { result, asked } = await withPages({ [GITLAB]: tagJson('v0.1.18', NOTE) }, () => C.tagMessage('v0.1.18'));
        assert.strictEqual(result, NOTE);
        assert.strictEqual(asked.length, 1);
    });
    await test('GitLab does not, so Gitea is asked', async () => {
        for (const down of [undefined, 500, '<html>sign in</html>']) {
            const pages = { [GITEA]: tagJson('v0.1.18', NOTE) };
            if (down !== undefined) pages[GITLAB] = down;
            const { result } = await withPages(pages, () => C.tagMessage('v0.1.18'));
            assert.strictEqual(result, NOTE, `with GitLab answering ${down}`);
        }
    });
    await test('neither has the tag', async () => {
        const { result } = await withPages({ [GITLAB]: 404, [GITEA]: 404 }, () => C.tagMessage('v0.1.18'));
        assert.strictEqual(result, null);
    });
    await test('the signature on a tag is not part of its words', async () => {
        const signed = NOTE + '-----BEGIN SSH SIGNATURE-----\nU1NI\n-----END SSH SIGNATURE-----\n';
        const { result } = await withPages({ [GITLAB]: tagJson('v0.1.18', signed) }, () => C.tagMessage('v0.1.18'));
        assert.strictEqual(result, NOTE);
    });

    console.log('\n=== one turn of the bot ===');

    const out = { [DOWNLOADS]: index('v0.1.17', 'v0.1.18'), [GITLAB]: tagJson('v0.1.18', NOTE) };

    await test('a new version is announced once', async () => {
        const r = await turn(out, { lastReleaseTag: 'v0.1.17' });
        assert.strictEqual(r.said.length, 1);
        const text = toTelegram(r.said[0]);
        for (const want of ['WAM Coin v0.1.18 \u2014 a title', 'The first paragraph.', 'The second.',
                            'https://wamcoin.org/downloads/v0.1.18/',
                            'https://gitlab.com/WAMCoin/wam-coin/-/tags/v0.1.18']) {
            assert.ok(text.includes(want), `the message lacks ${want}\n${text}`);
        }
        assert.strictEqual(r.st.lastReleaseTag, 'v0.1.18');
        const again = await turn(out, { lastReleaseTag: r.st.lastReleaseTag });
        assert.strictEqual(again.said.length, 0);
        assert.strictEqual(again.asked.length, 1, 'no home is asked when nothing is new');
    });
    await test('what was out before the bot started is not news', async () => {
        const r = await turn(out, {});
        assert.strictEqual(r.said.length, 0);
        assert.strictEqual(r.st.lastReleaseTag, 'v0.1.18');
    });
    await test('files without a tag wait for it', async () => {
        const r = await turn({ ...out, [GITLAB]: 404, [GITEA]: 404 }, { lastReleaseTag: 'v0.1.17' });
        assert.strictEqual(r.said.length, 0);
        assert.strictEqual(r.st.lastReleaseTag, 'v0.1.17', 'it would never be announced');
        assert.ok(r.logged.some((l) => /not tagged yet/.test(l)));
    });
    await test('a server that is behind does not announce the version before', async () => {
        const r = await turn({ ...out, [DOWNLOADS]: index('v0.1.17') }, { lastReleaseTag: 'v0.1.18' });
        assert.strictEqual(r.said.length, 0);
        assert.strictEqual(r.st.lastReleaseTag, 'v0.1.18');
    });
    await test('a list that does not verify goes to the operator, once', async () => {
        const r = await turn(out, { lastReleaseTag: 'v0.1.17' }, 1);
        assert.strictEqual(r.said.length, 1);
        assert.ok(r.ops.has(r.said[0]), 'it was addressed to the public');
        assert.strictEqual(r.st.lastReleaseTag, 'v0.1.17');
        const again = await turn(out, r.st, 1);
        assert.strictEqual(again.said.length, 0);
    });
    await test('a tag with nothing to say stops no other message', async () => {
        const r = await turn({ ...out, [GITLAB]: tagJson('v0.1.18', 'only a title\n') }, { lastReleaseTag: 'v0.1.17' });
        assert.strictEqual(r.said.length, 0);
        assert.strictEqual(r.st.lastReleaseTag, 'v0.1.17');
        assert.ok(r.logged.some((l) => /no notes to announce/.test(l)));
    });
    await test('no answer from the download page is not an event', async () => {
        const r = await turn({}, { lastReleaseTag: 'v0.1.17' });
        assert.strictEqual(r.said.length, 0);
        assert.strictEqual(r.st.lastReleaseTag, 'v0.1.17');
    });

    console.log('\n=== the announcement says which kind it is ===');

    await test('before 1.0 it says so, and does not call the chain a test', () => {
        const said = toTelegram(A.releaseMessage({
            tag: 'v0.1.0', name: 'WAM Coin v0.1.0', url: 'https://x/y', body: 'notes', prerelease: true
        }));
        assert.ok(said.includes('<i>Pre-1.0 \u2014 the chain is live, the software is still young.</i>'), said);
        assert.ok(!/testnet/i.test(said), said);
    });
    await test('after it, no such line', () => {
        const said = toTelegram(A.releaseMessage({
            tag: 'v1.0.0', name: 'v1.0.0', url: 'https://x/y', body: 'what changed', prerelease: false
        }));
        assert.ok(!said.includes('Pre-1.0'), said);
    });

    console.log('\n' + '='.repeat(66));
    if (fail.length === 0) {
        console.log(`\x1b[32m${pass} passed\x1b[0m`);
    } else {
        console.log(`\x1b[31m${fail.length} failed\x1b[0m, ${pass} passed`);
        fail.forEach((f) => console.log(`  - ${f}`));
    }
    console.log('='.repeat(66));
    process.exit(fail.length === 0 ? 0 : 1);
})();
