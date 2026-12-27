// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  verifyQueue.js -- who is verified next, and who is refused when it is full
// ===========================================================================
//
//  Verifying a share costs this pool milliseconds of a scarce RandomX VM and
//  costs its sender a few hundred bytes, so the work is bounded twice: only
//  `slots` may be inside the native addon, and only `max` may be admitted in
//  all. Both bounds came from dang150296 (Urriki1502), 4 October 2026.
//
//  A BOUND WITH NO OWNER BELONGS TO WHOEVER ARRIVES FASTEST.
//
//  It was one global first-in-first-out line. The bound kept the pool alive
//  and did nothing about whose shares it was spent on: one address holding a
//  few dozen connections and sending random nonces filled every place, honest
//  shares arriving behind it were answered BUSY, and the pool stopped
//  accepting work at the price of one stranger's bandwidth -- with no proof of
//  work spent by him at all.
//
//  Reported by mpit, 10 December 2026, as "a plain global FIFO with no per-IP
//  or per-address fairness".
//
//  SO EACH ADDRESS WAITS IN ITS OWN LINE, AND THE LINES TAKE TURNS.
//
//    A slot that frees goes to the next address in rotation, not to the next
//    share. A flood of thirty from one address delays everybody else by one
//    share, not by thirty.
//
//    A full queue makes room for a newcomer by turning away the newest share
//    of whoever holds the most -- and only when that address would still hold
//    at least as much as the newcomer afterwards. So one farm behind one NAT
//    may use the whole queue while nobody else wants it, and can never use it
//    at somebody else's expense. There is no number to tune for that: the
//    share each address gets is whatever is left after everyone has asked.
//
//  A share turned away here is answered BUSY, which is our refusal and not a
//  bad share: it is not counted toward a ban, and the miner may send it again.
//
//  AND A CROWD IS NOT MADE OF EQUALS.
//
//  Taking turns answers one address. Two hundred of them, one socket each and
//  not one hash of work between them, take two hundred turns: measured in the
//  laboratory on 24 December 2026, eight miners who were working had 34 of 222
//  shares looked at. A ban does not end it either, because it takes fifty
//  verified shares to earn one and each of the two hundred waits as long for
//  his as everybody else does.
//
//  So whoever has shown work goes first, whoever has shown nothing goes next,
//  and whoever has shown rubbish goes last. Inside each of the three the rules
//  above hold. A place in the first is for whoever sends more work than
//  rubbish, so every bad share looked at there has been paid for with a good
//  one, and it costs a crowd what it costs a miner. The caller decides which
//  is which; see StratumServer.standing().
//
//  Except that an eighth of it is kept for strangers. On a pool with more
//  working miners than it can verify, "first" would otherwise mean "only", and
//  nobody new could ever send the one share that makes him one of them.
// ===========================================================================
'use strict';

/** What an address has shown so far. The smaller number is looked at first. */
const WORKED = 0;
const UNKNOWN = 1;
const RUBBISH = 2;

class VerifyQueue {
    /**
     * @param {number} slots  how many may be verifying at once: the VM count,
     *                        so that no native worker ever waits on a VM while
     *                        holding one of the process's four pool threads
     * @param {number} max    how many may be admitted in all, waiting included
     */
    constructor(slots, max) {
        this.slots = slots;
        this.max = max;
        this.running = 0;
        this.admitted = 0;
        this.held = new Map();      // address -> places held, running included
        // One for each standing: address -> [resolve, ...], in turn order.
        this.lines = [new Map(), new Map(), new Map()];
        this.strangers = 0;         // shares waiting in the second of them
        this.turns = 0;
    }

    /**
     * Ask for a place. Resolves true once the caller may verify, or false if
     * there is no place for it -- at once, or later if it is turned away while
     * waiting. A caller that was told true must call leave() exactly once; a
     * caller that was told false must not.
     */
    enter(who, standing = UNKNOWN) {
        if (this.admitted >= this.max && !this._makeRoomFor(who, standing)) {
            return Promise.resolve(false);
        }
        this.admitted++;
        this.held.set(who, (this.held.get(who) || 0) + 1);

        if (this.running < this.slots) {
            this.running++;
            return Promise.resolve(true);
        }
        return new Promise((resolve) => {
            const line = this.lines[standing].get(who);
            if (line) line.push(resolve);
            else this.lines[standing].set(who, [resolve]);
            if (standing === UNKNOWN) this.strangers++;
        });
    }

    /** Give the place back, and hand the slot to whoever's turn it is. */
    leave(who) {
        this._release(who);
        // Handed over, not released and re-taken. A slot that is free for an
        // instant is a slot a share arriving in that instant takes ahead of
        // everyone waiting, and the count of workers inside the addon passes
        // the VM count while the one it overtook is still being woken.
        const next = this._nextInTurn();
        if (next) next(true);
        else this.running--;
    }

    _release(who) {
        this.admitted--;
        const left = (this.held.get(who) || 0) - 1;
        if (left > 0) this.held.set(who, left);
        else this.held.delete(who);
    }

    /** The oldest share of the address whose turn it is; it goes to the back. */
    _nextInTurn() {
        const order = ++this.turns % 8 ? [WORKED, UNKNOWN, RUBBISH]
                                       : [UNKNOWN, WORKED, RUBBISH];
        for (const s of order) {
            for (const [who, line] of this.lines[s]) {
                const resolve = line.shift();
                this.lines[s].delete(who);
                if (line.length) this.lines[s].set(who, line);
                if (s === UNKNOWN) this.strangers--;
                return resolve;
            }
        }
        return null;
    }

    /**
     * Turn somebody away so that this share may wait, if anybody should be.
     * Whoever has less to show gives way first, and an equal only if he holds
     * more. The strangers' eighth is the exception in both directions.
     */
    _makeRoomFor(who, standing) {
        const eighth = this.max / 8;
        return (standing < RUBBISH && this._turnAway(RUBBISH, 0))
            || (standing === WORKED && this.strangers > eighth && this._turnAway(UNKNOWN, 0))
            || (standing === UNKNOWN && this.strangers < eighth && this._turnAway(WORKED, 0))
            || this._turnAway(standing, (this.held.get(who) || 0) + 1);
    }

    /** The newest waiting share of the heaviest address here, if it holds more than `most`. */
    _turnAway(standing, most) {
        const lines = this.lines[standing];
        let heaviest = null;
        for (const other of lines.keys()) {
            const n = this.held.get(other);
            if (n > most) { most = n; heaviest = other; }
        }
        if (heaviest === null) return false;

        const line = lines.get(heaviest);
        const turnedAway = line.pop();
        if (!line.length) lines.delete(heaviest);
        if (standing === UNKNOWN) this.strangers--;
        this._release(heaviest);
        turnedAway(false);
        return true;
    }
}

module.exports = Object.assign(VerifyQueue, { WORKED, UNKNOWN, RUBBISH });
