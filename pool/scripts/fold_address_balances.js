#!/usr/bin/env node
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  fold_address_balances.js -- merge balances held under two spellings of
//                              one address
// ===========================================================================
//
//      node pool/scripts/fold_address_balances.js [--config pool/config.json]
//      node pool/scripts/fold_address_balances.js --write
//
//  IT PRINTS AND CHANGES NOTHING UNLESS YOU PASS --write. This moves money
//  records. seed_block_counters.js is the other way round, with --dry-run
//  opt-in, and that is right for a counter the dashboard reads; it is not
//  right for the hash that decides what a miner is owed.
//
//  WHY THIS EXISTS
//
//  bech32 is case-insensitive, so wam1q... and WAM1Q... are two strings and
//  one output script. The pool keyed balances by the string a miner typed, so
//  one miner could hold two balances -- and a payment batch carrying both is
//  refused by the node for ever:
//
//      rpc/rawtransaction_util.cpp, ParseOutputs:
//          if (!destinations.insert(destination).second)
//              throw ... "duplicated address: " + name_;
//
//  The definite-refusal path leaves balances untouched by design, so the next
//  run rebuilds the identical batch and fails the same way, taking every
//  other miner in that batch with it, until somebody merges the keys by hand.
//  This is that hand, written down.
//
//  Reported by Pixel, 16 December 2026, and by Rein, 22 December 2026.
//
//  THE CODE FIX IS NOT THIS SCRIPT. authorize now folds before a share is
//  recorded and _payee folds stored payout tables as they credit, so no new
//  split key can appear. The split keys ALREADY in redis are what this is
//  for, and it only ever needs to run once.
//
//  WHAT IT DOES NOT TOUCH
//
//  Not the live round, not blocks:pending, not blocks:maturing. Those carry
//  worker names, and _payee folds them at the moment they become balances --
//  which is the only moment that matters. Rewriting them here would be a
//  second implementation of the same rule, and the pool has paid for second
//  implementations before.
//
//  SAFETY
//
//  Each merge is one MULTI: the add to the canonical key and the removal of
//  the variant commit together or not at all. An interrupted run cannot
//  double a balance or lose one. A value that is not a whole number of
//  satoshi stops the whole script before anything is written, because a
//  balance this code cannot read is a balance it must not rewrite.
// ===========================================================================

'use strict';

const fs = require('fs');
const path = require('path');
const Redis = require('ioredis');

const { validateAddress } = require('../lib/util');
const { ADDRESS_VERSIONS } = require('../lib/constants');

const GRN = '\x1b[32m', RED = '\x1b[31m', YEL = '\x1b[33m', BLD = '\x1b[1m', OFF = '\x1b[0m';

const HASHES = ['balances', 'paid'];

/**
 * Group every stored spelling under the one it folds to.
 *
 * Exported and pure so the merge can be tested without a redis: the live
 * one on this machine wants a password, and a script that moves balances
 * must not be first exercised on the pool that holds them.
 */
function groupByCanonical(fields, fold) {
    const byCanonical = new Map();
    for (const f of fields) {
        const c = fold(f);
        if (!byCanonical.has(c)) byCanonical.set(c, []);
        byCanonical.get(c).push(f);
    }
    return byCanonical;
}

/**
 * Fold one hash. Returns {fields, groups, moved, refused}.
 *
 * @param redis  anything with hgetall() and multi().hincrby().hdel().exec()
 * @param key    the full redis key, prefix included
 * @param fold   address -> canonical address
 * @param opts   {write, say} -- say defaults to console.log
 */
async function foldHash(redis, key, fold, opts = {}) {
    const write = !!opts.write;
    const say = opts.say || ((s) => console.log(s));

    const all = await redis.hgetall(key) || {};
    const fields = Object.keys(all);
    const out = { fields: fields.length, groups: 0, moved: 0, refused: 0 };
    if (fields.length === 0) {
        say(`  ${key}: empty`);
        return out;
    }

    const split = [...groupByCanonical(fields, fold).entries()]
        .filter(([, v]) => v.length > 1);
    say(`  ${key}: ${fields.length} key(s), ` +
        `${split.length} address(es) held under more than one spelling`);

    for (const [canonical, variants] of split) {
        out.groups++;
        // Read every value BEFORE writing anything: a value this script
        // cannot read is a balance it must not rewrite, and finding that out
        // halfway through a hash is finding it out too late.
        const parsed = [];
        let bad = false;
        for (const v of variants) {
            if (!/^-?\d+$/.test(String(all[v]))) {
                say(`    ${RED}REFUSED${OFF} ${v} holds ${JSON.stringify(all[v])}, ` +
                    `which is not a whole number of satoshi. Nothing in this ` +
                    `group was changed.`);
                bad = true;
                out.refused++;
                break;
            }
            parsed.push([v, BigInt(all[v])]);
        }
        if (bad) continue;

        const total = parsed.reduce((a, [, n]) => a + n, 0n);
        say(`    ${canonical}`);
        for (const [v, n] of parsed) {
            say(`      ${v === canonical ? 'keep ' : 'merge'} ` +
                `${String(n).padStart(16)}  ${v}`);
        }
        say(`      ${BLD}total${OFF} ${String(total).padStart(16)}`);

        if (!write) continue;

        // One MULTI per address: the increment and the removals commit
        // together. An interrupted run leaves every balance whole.
        const m = redis.multi();
        let staged = 0;
        for (const [v, n] of parsed) {
            if (v === canonical) continue;
            m.hincrby(key, canonical, String(n));
            m.hdel(key, v);
            staged++;
        }
        const res = await m.exec();
        const err = (res || []).find((e) => e && e[0]);
        if (err) {
            throw new Error(`redis refused the merge for ${canonical}: ` +
                            `${err[0].message}`);
        }
        out.moved += staged;
    }
    return out;
}

async function main() {
    const args = process.argv.slice(2);
    const write = args.includes('--write');
    const cfgIdx = args.indexOf('--config');
    const cfgPath = cfgIdx >= 0 ? args[cfgIdx + 1]
                                : path.join(__dirname, '..', 'config.json');

    const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
    const prefix = cfg.redisPrefix || 'wam';
    const netVersions = ADDRESS_VERSIONS[cfg.network];
    if (!netVersions) {
        console.error(`${RED}config.network is '${cfg.network}', which this build ` +
                      `does not know. Refusing to fold addresses for a network ` +
                      `whose versions cannot be read.${OFF}`);
        process.exit(2);
    }

    const fold = (address) => {
        const r = validateAddress(address, netVersions);
        return r.ok ? r.canonical : address;
    };

    const r = new Redis(cfg.redis || {});
    const tot = { groups: 0, moved: 0, refused: 0 };

    console.log(`\n${BLD}  folding case-variant payout addresses${OFF}`);
    console.log(`  redis prefix ${prefix}, network ${cfg.network}`);
    console.log(write ? `  ${YEL}--write: changes WILL be committed${OFF}\n`
                      : `  ${GRN}dry run: nothing will be changed. Pass --write to apply.${OFF}\n`);

    try {
        for (const name of HASHES) {
            const got = await foldHash(r, `${prefix}:${name}`, fold, { write });
            tot.groups += got.groups;
            tot.moved += got.moved;
            tot.refused += got.refused;
        }
    } finally {
        await r.quit();
    }

    console.log();
    if (tot.groups === 0) {
        console.log(`${GRN}${BLD}  nothing to fold: every address is held under one ` +
                    `spelling${OFF}\n`);
    } else if (!write) {
        console.log(`${YEL}${BLD}  ${tot.groups} address(es) would be merged. ` +
                    `Nothing was changed -- pass --write to apply.${OFF}\n`);
    } else {
        console.log(`${GRN}${BLD}  ${tot.groups} address(es) merged, ${tot.moved} ` +
                    `variant key(s) removed${OFF}\n`);
    }
    if (tot.refused) {
        console.log(`${RED}  ${tot.refused} group(s) were refused and left exactly ` +
                    `as they were.${OFF}\n`);
    }
    process.exit(tot.refused ? 1 : 0);
}

module.exports = { foldHash, groupByCanonical, HASHES };

if (require.main === module) {
    main().catch((e) => {
        console.error(`${RED}${e.stack || e.message}${OFF}`);
        process.exit(1);
    });
}
