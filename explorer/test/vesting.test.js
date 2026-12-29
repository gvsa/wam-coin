// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  vesting.test.js -- a founder tranche opens with the chain, not the clock
// ===========================================================================
//
//  When the node does not answer getsupplyinfo the explorer works the figure
//  out for itself, and it used this machine's clock. A tranche can be spent
//  once the chain's MEDIAN time is past its date, some ten minutes after a
//  clock gets there, and for that long the page said 400,000 WAM could move
//  when no block would have carried it.
//
//  Reported by Yoga Pebriana, 28 November 2026.
// ===========================================================================

'use strict';

const assert = require('assert');
const Collector = require('../lib/collector');
const { PREMINE_UNLOCK_TIMES, COIN } = require('../lib/constants');

const GRN = '\x1b[32m', RED = '\x1b[31m', BLD = '\x1b[1m', OFF = '\x1b[0m';
let pass = 0;
const fail = [];

function test(name, fn) {
    try { fn(); pass++; console.log(`  ${GRN}ok${OFF}    ${name}`); }
    catch (e) { fail.push(name); console.log(`  ${RED}FAIL${OFF}  ${name}\n        ${e.message}`); }
}

const quiet = { info() {}, warn() {}, error() {}, debug() {} };
const TRANCHE = 400000 * COIN;

/** What the page would say with the node's answer missing. */
const vesting = (medianTime) =>
    new Collector({}, quiet)._supply(67000, null, medianTime).vesting;

console.log(`\n${BLD}  a founder tranche opens with the chain, not the clock${OFF}\n`);

test('each tranche opens the second after the median reaches its date', () => {
    PREMINE_UNLOCK_TIMES.forEach((date, i) => {
        assert.strictEqual(vesting(date - 1).unlocked, i * TRANCHE);
        assert.strictEqual(vesting(date).unlocked, i * TRANCHE);
        assert.strictEqual(vesting(date + 1).unlocked, (i + 1) * TRANCHE);
        assert.strictEqual(vesting(date + 1).schedule[i].unlocked, true);
    });
});

test('and a clock that is years ahead opens nothing', () => {
    const real = Date.now;
    Date.now = () => (PREMINE_UNLOCK_TIMES[4] + 86400) * 1000;
    try {
        const v = vesting(PREMINE_UNLOCK_TIMES[0] - 600);
        assert.strictEqual(v.unlocked, 0);
        assert.strictEqual(v.locked, 5 * TRANCHE);
    } finally { Date.now = real; }
});

test('open and locked always add up to the reserve', () => {
    for (const t of [0, ...PREMINE_UNLOCK_TIMES.map((d) => d + 1)]) {
        const v = vesting(t);
        assert.strictEqual(v.unlocked + v.locked, v.total);
    }
});

if (fail.length) {
    console.log(`\n${RED}${BLD}${fail.length} failed${OFF}, ${pass} passed\n`);
    process.exit(1);
}
console.log(`\n${GRN}${BLD}${pass} passed${OFF}\n`);
