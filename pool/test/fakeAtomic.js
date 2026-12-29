'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  fakeAtomic.js -- one definition of the atomic claim for the test doubles
// ===========================================================================
//
//  WHY THIS FILE EXISTS
//
//  Six test files build their own Redis double, each knowing the subset of
//  commands its own test needs. On 2026-10-12 the pool started requiring one
//  more -- wamClaimAndRecord, the script that moves a block out of
//  blocks:pending and records the evidence in the same breath -- and all six
//  stopped at the constructor with the same message.
//
//  That is the guard working: pool/lib/atomic.js refuses a client that cannot
//  run the script, because a fallback to the two-command version is the
//  defect reachable by configuration. But six copies of the fix would be six
//  chances to write it differently, in doubles whose whole job is to behave
//  like the thing they stand in for.
//
//  So the command has one definition here, and two shapes:
//
//    attachAtomic      -- the real behaviour, over the double's own store
//    attachUnsupported -- a method that THROWS when called
//
//  The second is for doubles that do not model blocks:pending at all. A stub
//  that quietly returned 1 would let a test pass while proving nothing, which
//  is the failure this project has been bitten by more than once: a check
//  that could not look, reporting that it had looked. If one of those tests
//  ever does reach maturation, it stops and says the double is the problem.
// ===========================================================================

const { SCRIPTS, CLAIM_AND_RECORD_NAME, CLAIM_FROM_LIST_AND_RECORD_NAME,
        REWRITE_IF_PENDING_NAME, RECORD_BLOCK_NAME, CREDIT_MATURED_NAME,
        CREDIT_SHARE_NAME, CLAIM_PAYMENT_NAME,
        COMMIT_PAYMENT_NAME } = require('../lib/atomic');

/**
 * Give a double the real commands, over the maps it already uses.
 *
 * @param fake    the double
 * @param hash    (key) => Map, the double's own hash store
 * @param list    (key) => Array, the double's own list store
 * @param store   optional hooks for the keys wamRecordBlock destroys and
 *                counts, for doubles that do not keep them as hashes:
 *
 *                  drop(key)     remove a key from every store this double
 *                                has. Default: hash(key).clear().
 *                  fee(key, n)   add n to a plain integer key. Default:
 *                                nothing, which is honest only because a
 *                                double with no fee store has nothing that
 *                                could read a fake answer back.
 *
 * Atomic for free: there is no await inside either of them, so nothing can
 * interleave between the lines. That is exactly the property the Lua scripts
 * buy on a real server, and it is the whole point of both.
 */
function attachAtomic(fake, hash, list, store) {
    // The credit script touches a counter and a set that most doubles do
    // not model. They are kept here so every double gets the behaviour
    // without each one growing two more stores it never reads.
    const counters = new Map();
    const setStore = new Map();
    const ownSets = (k) => {
        if (!setStore.has(k)) setStore.set(k, new Set());
        return setStore.get(k);
    };
    if (typeof hash !== 'function' || typeof list !== 'function') {
        throw new Error('attachAtomic needs the double\'s hash and list accessors');
    }
    fake[CLAIM_AND_RECORD_NAME] =
        async (pendingKey, listKey, field, evidence) => {
            if (!hash(pendingKey).delete(field)) return 0;
            list(listKey).unshift(evidence);
            return 1;
        };

    // The same transition for a block that is in a LIST rather than in
    // blocks:pending -- one stranded in blocks:maturing by a credit that was
    // refused. The removal from the source list is the claim, exactly as the
    // HDEL is above, so a second caller gets 0 and writes nothing.
    fake[CLAIM_FROM_LIST_AND_RECORD_NAME] =
        async (sourceKey, listKey, raw, evidence) => {
            const src = list(sourceKey);
            const at = src.indexOf(raw);
            if (at === -1) return 0;
            src.splice(at, 1);
            list(listKey).unshift(evidence);
            return 1;
        };

    // The write-back, with the question and the write in the same breath.
    // A block whose field has gone -- claimed by another sweep -- gets 0 and
    // nothing is written, which is the property the whole script exists for.
    // Modelled here rather than as a plain hset so that a test which lets two
    // sweeps interleave cannot pass on a double that would always write.
    fake[REWRITE_IF_PENDING_NAME] =
        async (pendingKey, field, record) => {
            if (!hash(pendingKey).has(field)) return 0;
            hash(pendingKey).set(field, record);
            return 1;
        };

    // WHAT THIS ONE IS STANDING IN FOR.
    //
    // Nothing in this directory had ever RUN recordBlock's commit. Two files
    // call recordBlock and both are turned back by its idempotency checks
    // before they reach it, and the pipeline double they share implements
    // neither del nor incrby, so the commit would have died on "pipe.del is
    // not a function" if either had got that far. The one test that claimed
    // to be about those lines searched shareProcessor.js for two literal
    // strings and checked they were near each other.
    //
    // So a fault lived in four lines for the whole life of this pool with a
    // green suite over it, and an outsider found it by reading. The double
    // below models the order the script fixes, and
    // record-block-commit.test.js drives the failures through it.
    const drop = (store && store.drop) || ((key) => hash(key).clear());
    const fee = (store && store.fee) || (() => {});
    // members(key) must be THE DOUBLE'S OWN set, not one kept here. A private
    // set lets the credit write a block hash that the double's own sismember
    // cannot see, so a test asking "can this block be paid twice?" reads 0
    // and passes for the wrong reason. maturation-claim.test.js caught that
    // on the first run.
    const sets = (store && store.members) || ownSets;
    // bump(key) must be THE DOUBLE'S OWN counter, for the same reason: a
    // private one lets the credit move blocks:confirmed:count where the
    // double's incr cannot see it, and a test that reads the count then
    // reads zero and believes nothing happened.
    const zadd = (store && store.zadd) || ((k, score, member) => {
        if (!setStore.has('z:' + k)) setStore.set('z:' + k, new Set());
        setStore.get('z:' + k).add(member);
    });
    const bump = (store && store.count)
        || ((key) => counters.set(key, (counters.get(key) || 0) + 1));
    // unset(key) deletes a plain string key -- payment:inflight and
    // payment:postponed, which are not hashes and not lists. It must be THE
    // DOUBLE'S OWN delete for the same reason as the two above: a test asking
    // "did the marker survive the refusal?" reads it through the double's own
    // get, and a private store would answer about nothing.
    const unset = (store && store.unset) || drop;

    fake[RECORD_BLOCK_NAME] =
        async (pendingKey, roundKey, powKey, feeKey, field, record, amount) => {
            if (hash(pendingKey).has(field)) return 0;
            hash(pendingKey).set(field, record);
            drop(roundKey);
            drop(powKey);
            fee(feeKey, Number(amount));
            return 1;
        };

    // THE MARKER IS TESTED HERE, NOT BY THE CALLER.
    //
    // The double must have the property the script has, or a test of "credit
    // once" passes on a double that cannot count. A second call with the same
    // block hash returns 0 and touches nothing, which is what a re-sent
    // command gets on a real server.
    const credited = new Set();
    fake[CREDIT_MATURED_NAME] =
        async (creditedKey, balancesKey, confirmedKey, countKey,
               hashesKey, maturingKey, blockHash, evidence, limit,
               ...payouts) => {
            // A refusal the way the real script refuses: before anything is
            // written, so the caller sees an error and the state is as it
            // was. `_creditFails` replaces the old `_multiFails` for this
            // path, because the credit is no longer a MULTI to fail inside.
            if (fake._creditFails) {
                throw new Error(typeof fake._creditFails === 'string'
                    ? fake._creditFails : 'the credit was refused');
            }
            if (credited.has(blockHash)) return 0;
            credited.add(blockHash);
            for (let i = 0; i < payouts.length; i += 2) {
                const who = payouts[i];
                const amount = Number(payouts[i + 1]);
                const held = Number(hash(balancesKey).get(who) || 0);
                hash(balancesKey).set(who, String(held + amount));
            }
            list(confirmedKey).unshift(evidence);
            list(confirmedKey).splice(Number(limit));
            bump(countKey);
            sets(hashesKey).add(blockHash);
            const m = list(maturingKey);
            for (let i = m.length - 1; i >= 0; i--) {
                if (m[i] === evidence) m.splice(i, 1);
            }
            return 1;
        };

    // The claim is taken INSIDE this one, which is the whole point of it:
    // a proof already counted returns 0 and writes nothing, whether it
    // arrived twice from a miner, from a race, or from the client re-sending
    // a command whose reply was lost.
    //
    // The proofs that outlive their round are kept here, proof -> when it was
    // counted. Nothing in the pool reads that key outside the script; a test
    // that has to look at it calls _proofs.
    const proofs = new Map();
    fake._proofs = (key) => {
        if (!proofs.has(key)) proofs.set(key, new Map());
        return proofs.get(key);
    };
    fake[CREDIT_SHARE_NAME] =
        async (powKey, roundKey, pplnsKey, hashrateKey, winnersKey, creditedKey,
               proof, worker, difficulty, entry, windowSize, now, block, memory) => {
            if (fake._shareFails) {
                throw new Error(typeof fake._shareFails === 'string'
                    ? fake._shareFails : 'the share accounting was refused');
            }
            if (block !== '' && sets(winnersKey).has(block)) return 0;
            const remembered = fake._proofs(creditedKey);
            if (remembered.has(proof)) return 0;
            if (sets(powKey).has(proof)) return 0;
            sets(powKey).add(proof);
            remembered.set(proof, Number(now));
            for (const [old, when] of remembered) {
                if (when <= Number(now) - Number(memory)) remembered.delete(old);
            }
            if (block !== '') sets(winnersKey).add(block);
            // a number, not a string: this mirrors HINCRBYFLOAT, which is
            // what the doubles that read this field implement themselves
            const held = Number(hash(roundKey).get(worker) || 0);
            hash(roundKey).set(worker, held + Number(difficulty));
            list(pplnsKey).unshift(entry);
            list(pplnsKey).splice(Number(windowSize));
            zadd(hashrateKey, Number(now), entry);
            return 1;
        };

    // THE CLAIM, WHICH IS ALSO THE CHECK.
    //
    // Two properties, and a double with only the first would let the fix pass
    // while proving nothing:
    //
    //   EXACTLY ONE CLAIMANT. The same property the plain SET ... NX had.
    //
    //   AND A STALE BATCH CLAIMS NOTHING. The marker being free is not enough:
    //   it is free precisely BECAUSE the run that cleared it has already paid
    //   these balances. A double that only modelled NX would answer "claimed"
    //   to the stale batch, which is the bug.
    //
    // It works through the double's OWN get and set, so a test asking "is the
    // marker there?" reads the same store the claim wrote -- and a double that
    // has neither says so rather than inventing an answer.
    fake[CLAIM_PAYMENT_NAME] =
        async (inflightKey, balancesKey, intent, ...payouts) => {
            if (fake._claimFails) {
                throw new Error(typeof fake._claimFails === 'string'
                    ? fake._claimFails : 'connection lost before the claim');
            }
            if (typeof fake.get !== 'function' || typeof fake.set !== 'function') {
                throw new Error(
                    `${CLAIM_PAYMENT_NAME} needs this double's own get and ` +
                    'set: the marker it claims is a plain string key, and a ' +
                    'private store would answer a test about nothing. Give ' +
                    'the double attachSet() rather than letting the claim ' +
                    'always succeed.');
            }
            if (payouts.length < 2) {
                throw new Error(
                    'wamClaimPayment refused: no payouts to claim for');
            }
            const held = await fake.get(inflightKey);
            if (held !== null && held !== undefined) return [0, ''];

            const whole = /^\d+$/;
            const integer = /^-?\d+$/;
            for (let i = 0; i < payouts.length; i += 2) {
                const who = payouts[i];
                const amount = String(payouts[i + 1]);
                if (!whole.test(amount)) {
                    throw new Error('wamClaimPayment refused: amount for ' +
                                    `${who} is not a whole number of satoshi`);
                }
                const owed = hash(balancesKey).get(who);
                if (owed !== undefined && !integer.test(String(owed))) {
                    throw new Error('wamClaimPayment refused: balance for ' +
                                    `${who} is not an integer`);
                }
                if (owed === undefined || Number(owed) < Number(amount)) {
                    return [-1, who];
                }
            }
            if (await fake.set(inflightKey, intent, 'NX') !== 'OK') {
                return [0, ''];
            }
            return [1, ''];
        };

    // THE PAYMENT COMMIT, WITH THE TXID AS ITS IDENTITY.
    //
    // Two properties, and a double that has only the first one would let the
    // fix pass while proving nothing:
    //
    //   A refusal is refused BEFORE anything is written, so the markers
    //   survive it. The MULTI this replaced deleted payment:inflight in the
    //   middle of itself, which is how a refused deduction and a cleared
    //   marker happened together.
    //
    //   A second call with the same txid returns 0 and touches nothing --
    //   what a re-sent command gets on a real server, where every write in
    //   the script is an increment.
    const committed = new Set();
    fake[COMMIT_PAYMENT_NAME] =
        async (doneKey, balancesKey, paidKey, journalKey, inflightKey,
               postponedKey, txid, entry, limit, ...payouts) => {
            if (fake._commitFails) {
                throw new Error(typeof fake._commitFails === 'string'
                    ? fake._commitFails : 'connection lost before EXEC');
            }
            // Refusing is modelled, not assumed. A double that could not
            // refuse would let "the marker survives a refusal" pass without
            // a refusal ever happening -- and the refusal is the whole case.
            // These are the script's own checks, in the script's own order:
            // all of them before the first write.
            // Asked first, and asked without writing: the below-zero check
            // is falsified by the commit itself, so a re-sent command must
            // reach the txid before it reaches that. See the script.
            if (sets(doneKey).has(txid)) return 0;

            const whole = /^\d+$/;
            const integer = /^-?\d+$/;
            const refuse = (why) => {
                throw new Error(`wamCommitPayment refused: ${why}`);
            };
            for (let i = 0; i < payouts.length; i += 2) {
                const who = payouts[i];
                if (!whole.test(String(payouts[i + 1]))) {
                    refuse(`amount paid to ${who} is not a whole number of satoshi`);
                }
                const owed = hash(balancesKey).get(who);
                if (owed !== undefined && !integer.test(String(owed))) {
                    refuse(`balance for ${who} is not an integer`);
                }
                if (owed === undefined || Number(owed) < Number(payouts[i + 1])) {
                    refuse(`${who} is owed ${owed === undefined ? '0' : owed} ` +
                           `and this payment deducts ${payouts[i + 1]}, which ` +
                           'would drive the balance below zero');
                }
                const sent = hash(paidKey).get(who);
                if (sent !== undefined && !integer.test(String(sent))) {
                    refuse(`paid total for ${who} is not an integer`);
                }
            }
            sets(doneKey).add(txid);
            committed.add(txid);
            for (let i = 0; i < payouts.length; i += 2) {
                const who = payouts[i];
                const amount = Number(payouts[i + 1]);
                const owed = Number(hash(balancesKey).get(who) || 0);
                hash(balancesKey).set(who, String(owed - amount));
                const sent = Number(hash(paidKey).get(who) || 0);
                hash(paidKey).set(who, String(sent + amount));
            }
            list(journalKey).unshift(entry);
            list(journalKey).splice(Number(limit));
            unset(inflightKey);
            unset(postponedKey);
            return 1;
        };

    // EVERY SCRIPT, OR SAY WHICH ONE IS MISSING.
    //
    // A name added to the pool and not to this file left the double without
    // that command, and defineAtomicCommands then refused the double with an
    // error about atomicity -- in six test files at once, none of which had
    // anything to do with the new script. Worse, a test that reached for the
    // missing NAME got undefined, wrapped `fake[undefined]`, and asserted
    // against a command that was never touched: a test that could not look,
    // reporting that it had looked.
    const missing = SCRIPTS.map((s) => s.name)
        .filter((n) => typeof fake[n] !== 'function');
    if (missing.length) {
        throw new Error(
            `attachAtomic models every script but ${missing.join(', ')}. The `
            + 'pool requires it, so a double without it is a double that '
            + 'cannot be used -- add it here rather than letting each suite '
            + 'discover it as an error about something else.');
    }
    return fake;
}

/**
 * Give a double a SET that can refuse, over its own string store.
 *
 * SET ... NX belongs in this file for the same reason the scripts do: it is
 * an atomic claim, and the pool uses it as one. payment:inflight is read at
 * the top of a payment run and written 130 lines later, after a balances
 * read, a batch build and a round trip to the node; between those two points
 * a second process can do all the same work. NX is what makes the write the
 * claim rather than an announcement, so exactly one caller broadcasts.
 *
 * Four doubles implemented `async set(k, v) { strings[k] = v; }` and ignored
 * the third argument, which is the difference between a double that can be
 * refused and a double that silently says yes to everyone. Written once here
 * so no copy of it can quietly grant the claim twice.
 *
 * @param fake     the double
 * @param strings  the double's own plain-string store, as a plain object
 * @param before   optional hook called as before(key, value, mode), for
 *                 doubles that count calls or fail on command
 */
function attachSet(fake, strings, before) {
    fake.set = async (key, value, ...rest) => {
        if (before) before(key, value, rest[0]);
        const mode = rest.map((a) => String(a).toUpperCase());
        const exists = Object.prototype.hasOwnProperty.call(strings, key)
                       && strings[key] !== undefined;
        if (mode.includes('NX') && exists) return null;
        if (mode.includes('XX') && !exists) return null;
        strings[key] = value;
        return 'OK';
    };
    return fake;
}

/**
 * Give a double commands that refuse to pretend.
 *
 * @param why    what this double does not model, in the error a reader sees
 * @param which  which commands to refuse; all of them by default
 */
function attachUnsupported(fake, why, which) {
    // The list is DERIVED from the pool's own, not written out again here.
    // It was written out again here, and the copy went stale the first time a
    // script was added: defineAtomicCommands refused every double that used
    // this function, with an error about atomicity, in six test files at once.
    // A second copy of a list is a list that is already wrong.
    for (const name of which || SCRIPTS.map((s) => s.name)) {
        fake[name] = async () => {
            throw new Error(
                `${name} was called on a double that does not model it: ` +
                `${why}. Nothing was asserted. Use attachAtomic from ` +
                'pool/test/fakeAtomic.js with this double\'s own stores, ' +
                'rather than trusting whatever this call would have returned.');
        };
    }
    return fake;
}

module.exports = {
    attachAtomic, attachSet, attachUnsupported,
    CLAIM_AND_RECORD_NAME, CLAIM_FROM_LIST_AND_RECORD_NAME,
    REWRITE_IF_PENDING_NAME, RECORD_BLOCK_NAME, CREDIT_MATURED_NAME,
    CREDIT_SHARE_NAME, CLAIM_PAYMENT_NAME, COMMIT_PAYMENT_NAME
};
