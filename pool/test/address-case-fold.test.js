'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  address-case-fold.test.js -- one output script is one payee
// ===========================================================================
//
//  WHAT THIS GUARDS
//
//  bech32 is case-insensitive. BIP-173 refuses a MIXED-case address and
//  accepts both all-lower and all-upper, so wam1q... and WAM1Q... are two
//  strings and one output script.
//
//  The pool keyed balances by the string a miner typed. A miner splitting his
//  hash rate across both spellings of his OWN address -- no attacker, no
//  hostile input -- accrues two balances. Both cross the payout threshold,
//  both enter one batch, and then the node refuses the batch:
//
//      rpc/rawtransaction_util.cpp, ParseOutputs:
//          CTxDestination destination{DecodeDestination(name_)};
//          if (!destinations.insert(destination).second)
//              throw ... "duplicated address: " + name_;
//
//  The set holds the decoded destination, not the text. The pool's definite-
//  refusal path leaves balances untouched by design, so the next run rebuilds
//  the identical batch and fails the same way, for ever -- taking every other
//  miner in that batch with it, up to maxPaymentRecipients of them, until an
//  operator merges the two keys in Redis by hand.
//
//  Reported by Pixel, 16 December 2026, who proved the two spellings decode to
//  one destination and said plainly he could not prove the node's refusal; and
//  by Rein, 22 December 2026, who traced the refusal to ParseOutputs. The
//  refusal above was then read out of this project's own pinned tree.
//
//  THE FOLD HAS TO BE AT EVERY DOOR, which is what the cases below are: the
//  decision (validateAddress), the gate a miner comes through
//  (validateMinerAddress), and stored data turned back into a payee (_payee).
//  A fold at one door is a fold that the next door reintroduces.
// ===========================================================================

const assert = require('assert');
const StratumServer = require('../lib/stratumServer');
const ShareProcessor = require('../lib/shareProcessor');
const { validateAddress, addressToScript } = require('../lib/util');
const { ADDRESS_VERSIONS } = require('../lib/constants');

const GRN = '\x1b[32m', RED = '\x1b[31m', BLD = '\x1b[1m', OFF = '\x1b[0m';
let pass = 0;
const fail = [];
const quiet = { info() {}, warn() {}, error() {}, debug() {} };

function test(name, fn) {
    try { fn(); pass++; console.log(`  ${GRN}ok${OFF}    ${name}`); }
    catch (e) { fail.push(name); console.log(`  ${RED}FAIL${OFF}  ${name}\n        ${e.message}`); }
}

const MAIN = ADDRESS_VERSIONS.mainnet;
const LOWER = 'wam1qrulaxxlqf65madsmhqrevf467r6qmgdrxhf9yw';
const UPPER = LOWER.toUpperCase();
const BASE58 = 'WfBfRmxKzdgXXMUQBBwSuXM61pPhExYdVr';
const TREASURY = 'WdMMqW1DcgWZ6HtyJuEMdce6QkKg4raGmE';

function server(reserved) {
    return new StratumServer({ on() {} }, {
        network: 'mainnet',
        netVersions: MAIN,
        bindAddress: '127.0.0.1',
        ports: [{ port: 0, difficulty: 1000 }],
        startDifficulty: 1000,
        reservedAddresses: reserved
    }, quiet);
}

function shares() {
    return new ShareProcessor(
        { defineCommand() {} },
        {},
        { redisPrefix: 'wam', network: 'mainnet', netVersions: MAIN },
        quiet);
}

(async () => {
    console.log(`\n${BLD}  one output script is one payee${OFF}\n`);

    // -- the reason the fold is needed at all --------------------------------

    test('both spellings build the SAME output script, byte for byte', () => {
        const a = addressToScript(LOWER, MAIN);
        const b = addressToScript(UPPER, MAIN);
        assert.ok(a.equals(b),
            'if these differed there would be no bug and no need for any of '
            + 'this. They do not differ, which is why two balance keys become '
            + 'one duplicated address and the node refuses the batch.');
    });

    // -- door 1: the decision ------------------------------------------------

    test('both spellings validate', () => {
        assert.strictEqual(validateAddress(LOWER, MAIN).ok, true);
        assert.strictEqual(validateAddress(UPPER, MAIN).ok, true,
            'BIP-173 accepts an all-upper-case bech32 address and so does the '
            + 'node, so a pool that refuses it turns away a legitimate miner');
    });

    test('and both fold to one canonical spelling', () => {
        const lo = validateAddress(LOWER, MAIN);
        const up = validateAddress(UPPER, MAIN);
        assert.strictEqual(lo.canonical, up.canonical,
            'the two spellings are still two identities, so they are still '
            + 'two balance keys and the payment batch still dies');
        assert.strictEqual(up.canonical, LOWER,
            'the canonical form is the lower-case one: it is what the node '
            + 'prints, and the pool has years of balances already keyed that '
            + 'way');
    });

    test('base58 is NOT folded -- its case carries the checksum', () => {
        const r = validateAddress(BASE58, MAIN);
        assert.strictEqual(r.ok, true);
        assert.strictEqual(r.canonical, BASE58,
            'lower-casing a base58check address destroys it. Paying to the '
            + 'folded form would pay nobody.');
    });

    test('mixed case is still refused', () => {
        const mixed = LOWER.slice(0, 20) + LOWER.slice(20).toUpperCase();
        assert.strictEqual(validateAddress(mixed, MAIN).ok, false,
            'BIP-173 refuses mixed case because the checksum cannot be '
            + 'computed over it unambiguously. Folding must not become a way '
            + 'in for addresses the node itself would reject.');
    });

    // -- door 2: the gate a miner comes through ------------------------------

    test('the miner gate hands back the canonical spelling', () => {
        const s = server([]);
        const r = s.validateMinerAddress(UPPER);
        assert.strictEqual(r.ok, true);
        assert.strictEqual(r.canonical, LOWER,
            'authorize stores whatever this returns, so a gate that returns '
            + 'the typed spelling puts the typed spelling in the PPLNS '
            + 'window, the payout table, balances and paid');
    });

    test('a reserved BECH32 address is blocked in either case', () => {
        const s = server([LOWER]);
        assert.strictEqual(s.validateMinerAddress(LOWER).ok, false);
        assert.strictEqual(s.validateMinerAddress(UPPER).ok, false,
            'an exact string match lets the upper-case spelling of a reserved '
            + 'address walk past the list that exists to stop it');
    });

    test('and a reserved address written upper-case in the config still blocks', () => {
        const s = server([UPPER]);
        assert.strictEqual(s.validateMinerAddress(LOWER).ok, false,
            'the fold has to be on both sides. An operator who pastes the '
            + 'upper-case form into reservedAddresses would otherwise have a '
            + 'list that blocks nothing.');
    });

    test('the base58 treasury address is still reserved', () => {
        // The regression that matters: this is the one entry the shipped
        // config carries, and folding must not have moved it.
        const s = server([TREASURY]);
        assert.strictEqual(s.validateMinerAddress(TREASURY).ok, false);
    });

    test('an unparseable reserved entry still blocks its literal form', () => {
        const s = server(['not-an-address']);
        assert.strictEqual(s.validateMinerAddress('not-an-address').ok, false,
            'a junk entry must not be silently dropped from the list');
    });

    // -- door 3: stored data turned back into a payee ------------------------

    test('a stored worker name folds to the canonical payee', () => {
        const sp = shares();
        assert.strictEqual(sp._payee(`${UPPER}.rig1`), LOWER,
            'payout tables written before the fold existed -- and any sitting '
            + 'in blocks:pending or blocks:maturing right now -- would mint '
            + 'the second balance key all over again when they credit');
    });

    test('two workers that are one address credit ONE key', () => {
        const sp = shares();
        const table = { [`${LOWER}.rig1`]: 100, [`${UPPER}.rig2`]: 250 };
        const byPayee = new Map();
        for (const [worker, amount] of Object.entries(table)) {
            const k = sp._payee(worker);
            byPayee.set(k, (byPayee.get(k) || 0) + amount);
        }
        assert.strictEqual(byPayee.size, 1,
            'this is the batch that createrawtransaction refuses for ever');
        assert.strictEqual(byPayee.get(LOWER), 350,
            'folding must add the two balances, not drop one of them');
    });

    test('and the fold does not wait to be told which network it is on', () => {
        // Only server.js fills netVersions in. Without it every address failed
        // to validate, every address was "returned unchanged", and both
        // spellings went into one batch again, with the fold in place and
        // nothing said about it.
        const bare = new ShareProcessor({ defineCommand() {} }, {}, { redisPrefix: 'wam' }, quiet);
        assert.strictEqual(bare._payee(UPPER), LOWER,
            'a missing setting switched the last defence off, in silence');
        assert.strictEqual(bare._payee(`${UPPER}.rig`), LOWER);
        assert.strictEqual(bare._payee(LOWER), LOWER);
    });

    test('an address that cannot be read is returned unchanged', () => {
        const sp = shares();
        assert.strictEqual(sp._payee('wreckage.rig1'), 'wreckage',
            'guessing at an address that failed to decode is how a payout '
            + 'reaches nobody. A corrupted table must stay visibly corrupted.');
    });

    console.log();
    if (fail.length) {
        console.log(`${RED}${BLD}${fail.length} failed${OFF}, ${pass} passed`);
        fail.forEach((f) => console.log(`  - ${f}`));
        process.exit(1);
    }
    console.log(`${GRN}${BLD}  ${pass} checks: two spellings cannot become two payees${OFF}\n`);
})();
