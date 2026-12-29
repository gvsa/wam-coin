'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  fakePaymentPool.js -- one double for the whole payment path
// ===========================================================================
//
//  WHY THIS FILE EXISTS
//
//  The third time. fakeAtomic.js was written because five doubles each had
//  their own idea of what an atomic script does; fakeMulti.js because five
//  had their own MULTI. This is the ioredis double those scripts run inside:
//  balances, the markers, the journal, and an HINCRBY that REFUSES a field
//  holding a non-integer, the way a real server does.
//
//  That last one is not a detail. It is the failure the payment tests are
//  about, and a double that cannot produce it cannot be used to ask what
//  happens next. A second copy of this would be a second chance to leave it
//  out, and a double that cannot fail lets every test above it pass while
//  proving nothing.
//
//  The payment journal goes to a throwaway directory, one file per double:
//  the default lives inside the pool's own tree and a suite must not write
//  there.
// ===========================================================================

const fs = require('fs');
const os = require('os');
const path = require('path');
const ShareProcessor = require('../lib/shareProcessor');
const { attachAtomic, attachSet, attachUnsupported,
        CLAIM_AND_RECORD_NAME, RECORD_BLOCK_NAME, CREDIT_MATURED_NAME,
        CREDIT_SHARE_NAME } = require('./fakeAtomic');
const { attachMulti } = require('./fakeMulti');

const quiet = { info() {}, warn() {}, error() {}, debug() {} };

const JOURNALS = fs.mkdtempSync(path.join(os.tmpdir(), 'wam-payment-pool-'));
let journalSeq = 0;
process.on('exit', () => fs.rmSync(JOURNALS, { recursive: true, force: true }));

/**
 * Enough of ioredis to drive the payment path, with one thing modelled that
 * the other payment doubles in this directory do not model: HINCRBY REFUSES
 * a field that does not hold an integer, the way a real server does. That is
 * the failure the whole file is about, and a double that cannot produce it
 * cannot be used to ask what happens next.
 */
function fakeRedis(balances = {}) {
    const hashes = { 'wam:balances': { ...balances }, 'wam:paid': {} };
    const strings = {};
    const lists = {};
    const sets = {};

    const r = {
        _strings: strings,
        _lists: lists,
        _hashes: hashes,
        _journalPath: path.join(JOURNALS, `j${++journalSeq}.journal`),
        async hgetall(k) { return { ...(hashes[k] || {}) }; },
        async get(k) { return strings[k] ?? null; },
        async del(k) { delete strings[k]; },
        async sismember(k, v) { return sets[k] && sets[k].has(v) ? 1 : 0; },
        async scard(k) { return sets[k] ? sets[k].size : 0; },
        // Redis counts the stop index from the end when it is negative, and
        // -1 means the last element. slice(a, -1 + 1) is the empty array,
        // which is how a double answers "nothing was written" to a question
        // about something that was.
        async lrange(k, a, b) {
            const l = lists[k] || [];
            return l.slice(a, b < 0 ? l.length + b + 1 : b + 1);
        },
        // The one command that refuses. Redis answers "hash value is not an
        // integer" and applies nothing -- and inside a MULTI it answers that
        // while the commands after it run regardless.
        async hincrby(k, f, by) {
            hashes[k] = hashes[k] || {};
            const held = hashes[k][f];
            if (held !== undefined && !/^-?\d+$/.test(String(held))) {
                throw new Error('ERR hash value is not an integer');
            }
            hashes[k][f] = String((parseInt(held || '0', 10)) + Number(by));
            return Number(hashes[k][f]);
        },
        async lpush(k, v) { (lists[k] = lists[k] || []).unshift(v); return lists[k].length; },
        async ltrim(k, a, b) {
            const l = lists[k] || [];
            lists[k] = l.slice(a, b < 0 ? l.length + b + 1 : b + 1);
            return 'OK';
        }
    };

    const asMap = (bag, k) => {
        bag[k] = bag[k] || {};
        return {
            get: (f) => bag[k][f],
            set: (f, v) => { bag[k][f] = String(v); },
            has: (f) => Object.prototype.hasOwnProperty.call(bag[k], f),
            delete: (f) => delete bag[k][f],
            clear: () => { bag[k] = {}; }
        };
    };
    // SET ... NX is a claim, not an announcement: one definition,
    // in fakeAtomic.js, so no double here can grant it twice.
    attachSet(r, strings);
    attachAtomic(r,
        (k) => asMap(hashes, k),
        (k) => (lists[k] = lists[k] || []),
        {
            members: (k) => {
                if (!sets[k]) sets[k] = new Set();
                return sets[k];
            },
            unset: (k) => { delete strings[k]; }
        });
    // So that this file can be run against the shareProcessor as it was.
    attachMulti(r);
    attachUnsupported(r, 'it models balances and the payment batch, not block maturation',
                      [CLAIM_AND_RECORD_NAME, RECORD_BLOCK_NAME,
                       CREDIT_MATURED_NAME, CREDIT_SHARE_NAME]);
    return r;
}

function fakeDaemon() {
    return {
        sent: [],
        async getBalance() { return 1000000; },
        async cmd(method, params) {
            switch (method) {
                case 'createrawtransaction':
                    this.sent.push(params[1]);
                    return 'raw' + this.sent.length;
                case 'fundrawtransaction':
                    return { hex: 'funded' + this.sent.length };
                case 'signrawtransactionwithwallet':
                    return { complete: true, hex: 'signed' + this.sent.length };
                case 'decoderawtransaction':
                    return { txid: `txid-${this.sent.length}` };
                case 'sendrawtransaction':
                    return `txid-${this.sent.length}`;
                case 'getrawtransaction': {
                    const e = new Error('No such mempool or blockchain transaction');
                    e.ambiguous = false;
                    throw e;
                }
                default:
                    return null;
            }
        }
    };
}

function makePool(redis, daemon, cfg = {}) {
    return new ShareProcessor(redis, daemon, {
        redisPrefix: 'wam', rewardMode: 'pplns', minimumPayoutWam: 1,
        paymentJournal: redis._journalPath, ...cfg
    }, quiet);
}

module.exports = { fakeRedis, fakeDaemon, makePool, quiet, JOURNALS };
