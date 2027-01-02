'use strict';
// Copyright (c) 2027 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  page.test.js -- the explorer's page says a small difficulty, and fits a phone
// ===========================================================================
//
//      node explorer/test/page.test.js
//
//  The page cut every difficulty to two decimals, and this chain's is about
//  0.001, so it told every visitor "difficulty 0". The pool's page had the same
//  fault and was repaired in November 2026; the explorer's was not.
//
//  The page was also as wide as its widest table. A grid column of `1fr` does
//  not become narrower than what stands in it, so on a phone half of every
//  panel was off the screen.
//
//  There is no browser here. The functions are lifted out of the page and run;
//  the style sheet is read.
// ===========================================================================

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const GRN = '\x1b[32m', RED = '\x1b[31m', BLD = '\x1b[1m', OFF = '\x1b[0m';
let pass = 0;
const fail = [];

function test(name, fn) {
    try { fn(); pass++; console.log(`  ${GRN}ok${OFF}    ${name}`); }
    catch (e) { fail.push(name); console.log(`  ${RED}FAIL${OFF}  ${name}\n        ${e.message}`); }
}

const ROOT = path.join(__dirname, '..', '..');
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8').replace(/\r/g, '');
const bare = (js) => js.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*\n/gm, '');

/** One top-level function of a page, as text. */
function lift(rel, name) {
    const js = bare(read(rel));
    const at = js.indexOf(`\nfunction ${name}(`);
    assert(at >= 0, `${rel} has no function ${name}`);
    return js.slice(at + 1, js.indexOf('\n}\n', at) + 2);
}

console.log(`\n${BLD}the explorer's page${OFF}\n`);

const PAGE = 'explorer/web/app.js';

test('a small difficulty is shown as a number, not as 0', () => {
    const difficulty = vm.runInNewContext(`(${lift(PAGE, 'difficulty')})`);
    // The page writes numbers the way the reader's own machine does, so what is
    // expected is written by this machine too: 0.00123 here, 0,00123 there.
    const own = (v, digits) => v.toLocaleString(undefined, { minimumFractionDigits: digits });
    for (const [value, shown] of [[0.001229650859087547, own(0.00123, 5)],
        [0.00024414, own(0.000244, 6)], [0, '0'], [1234.5678, own(1234.57, 2)],
        [null, '—'], [undefined, '—'], ['', '—'], ['x', '—']]) {
        assert.strictEqual(difficulty(value), shown, `${value} is shown as ${difficulty(value)}`);
    }
});

test('and every difficulty on the page goes through it', () => {
    const used = bare(read(PAGE)).match(/\S*\w\.difficulty\b/g) || [];
    assert(used.length >= 2, `only ${used.length} difficulties found`);
    const not = used.filter((u) => !/difficulty\(\w+\.difficulty$/.test(u));
    assert.deepStrictEqual(not, [], `not through difficulty(): ${not.join(', ')}`);
});

test('the pool\'s page has the same function', () => {
    assert.strictEqual(lift(PAGE, 'difficulty'), lift('pool/web/app.js', 'difficulty'));
});

for (const rel of ['explorer/web/style.css', 'pool/web/style.css']) {
    test(`${rel}: no column is held open by what stands in it`, () => {
        const css = read(rel).replace(/\/\*[\s\S]*?\*\//g, '');
        const wrong = [];
        for (const [, selector, body] of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
            const columns = /grid-template-columns:\s*([^;]+);/.exec(body);
            if (/display:\s*grid/.test(body) && !columns && !/place-items/.test(body)) {
                wrong.push(`${selector.trim()} names no columns`);
            }
            if (columns && /\dfr|auto\b(?!-)/.test(columns[1].replace(/minmax\([^)]*\)/g, ''))) {
                wrong.push(`${selector.trim()}: ${columns[1]}`);
            }
        }
        assert.deepStrictEqual(wrong, [], wrong.join('; '));
    });
}

test('every wide table can be moved sideways inside its panel', () => {
    const html = read('explorer/web/index.html');
    const tables = html.match(/<table class="data[\s\S]*?>/g) || [];
    const held = html.match(/<div class="tablewrap">\s*<table class="data/g) || [];
    assert(tables.length > 0 && held.length === tables.length,
        `${held.length} of ${tables.length} tables are in a .tablewrap`);
});

console.log();
if (fail.length) {
    console.log(`${RED}${BLD}${fail.length} failed${OFF}, ${pass} passed\n`);
    process.exit(1);
}
console.log(`${GRN}${BLD}${pass} passed${OFF}\n`);
