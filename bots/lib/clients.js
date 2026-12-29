'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ---------------------------------------------------------------------------
// What the announcement bot reads: a WAM node, the download page, and the tag
// that says what a release is.
//
// Where it *writes* is in sinks.js. Reading and writing are separated because
// the credentials are: this file holds RPC access to a local node, that one
// holds the keys to public channels, and they should not be able to leak into
// each other's errors.
//
// Both are a dozen lines of `http`. Neither needs a dependency, and for a
// process that holds channel credentials and runs unattended, every dependency
// it does not have is one that cannot be compromised on its behalf.
// ---------------------------------------------------------------------------

const http = require('http');
const https = require('https');

/** JSON-RPC to wamd. Throws on anything that is not a clean result. */
class NodeRpc {
    constructor({ host = '127.0.0.1', port, user, password, wallet = null, timeout = 15000 }) {
        Object.assign(this, { host, port, user, password, wallet, timeout });
        this.id = 0;
    }

    call(method, params = []) {
        return new Promise((resolve, reject) => {
            const body = JSON.stringify({ jsonrpc: '2.0', id: ++this.id, method, params });
            const auth = Buffer.from(`${this.user}:${this.password}`).toString('base64');

            const req = http.request({
                host: this.host,
                port: this.port,
                method: 'POST',
                path: this.wallet ? `/wallet/${encodeURIComponent(this.wallet)}` : '/',
                headers: {
                    'Content-Type': 'application/json',
                    'Content-Length': Buffer.byteLength(body),
                    Authorization: `Basic ${auth}`
                },
                timeout: this.timeout
            }, (res) => {
                const chunks = [];
                res.on('data', (c) => chunks.push(c));
                res.on('end', () => {
                    const text = Buffer.concat(chunks).toString('utf8');
                    if (res.statusCode === 401) {
                        return reject(new Error('RPC authentication failed -- check rpcuser/rpcpassword'));
                    }
                    let parsed;
                    try {
                        parsed = JSON.parse(text);
                    } catch {
                        return reject(new Error(`non-JSON reply from wamd: ${text.slice(0, 160)}`));
                    }
                    if (parsed.error) return reject(new Error(parsed.error.message || 'RPC error'));
                    resolve(parsed.result);
                });
            });

            req.on('timeout', () => req.destroy(new Error('RPC timed out')));
            req.on('error', reject);
            req.write(body);
            req.end();
        });
    }
}

/** The text at a URL, or null for anything but a plain 200. */
function fetchText(url, timeout = 15000) {
    return new Promise((resolve) => {
        const req = https.get(url, {
            headers: { 'User-Agent': 'wam-announce' }, timeout
        }, (res) => {
            if (res.statusCode !== 200) { res.resume(); return resolve(null); }
            const chunks = [];
            res.on('data', (c) => chunks.push(c));
            res.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
            res.on('error', () => resolve(null));
        });
        // Nothing here may stop the chain announcements.
        req.on('timeout', () => { req.destroy(); resolve(null); });
        req.on('error', () => resolve(null));
    });
}

/** Is release a newer than release b? As numbers: v0.1.10 is after v0.1.9. */
function newerRelease(a, b) {
    const [x, y] = [a, b].map((v) => String(v).replace(/^v/, '').split('.').map(Number));
    for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i];
    return false;
}

/** The newest version that can be downloaded, as 'v0.1.18', or null. */
async function newestDownload(base) {
    const index = await fetchText(base);
    const found = [...String(index || '').matchAll(/href="(v\d+\.\d+\.\d+)\/"/g)];
    return found.map((m) => m[1])
        .reduce((best, v) => (!best || newerRelease(v, best) ? v : best), null);
}

// The message of a release's tag is its note. Asked of the first home, and of
// the second when the first does not answer.
const TAGS = [
    'https://gitlab.com/api/v4/projects/WAMCoin%2Fwam-coin/repository/tags/',
    'https://gitea.com/api/v1/repos/WAMCoin/wam-coin/tags/'
];

/** What the tag says, or null while no home has the tag. */
async function tagMessage(tag) {
    for (const home of TAGS) {
        try {
            const found = JSON.parse(await fetchText(home + tag));
            if (found && found.name === tag && found.message) {
                // GitLab hands over the tag's signature with its words.
                return found.message.split(/^-----BEGIN [A-Z]+ SIGNATURE-----/m)[0];
            }
        } catch { /* not JSON: ask the next */ }
    }
    return null;
}

module.exports = { NodeRpc, newestDownload, newerRelease, tagMessage };
