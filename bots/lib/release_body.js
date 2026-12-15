// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  release_body.js -- one construction of the release note, for every caller
// ===========================================================================
//
//  WHAT A RELEASE NOTE IS
//
//  posts/<version>/TAG_MESSAGE.txt is written for two readers at once. The
//  top is addressed to whoever edits the file: "THIS IS THE FILE THE
//  ANNOUNCEMENT BOT READS", the git command that tags with it, and the
//  warning that the first paragraphs below are what the channels see. A rule
//  of dashes separates that from the release itself.
//
//  The release note is everything below that rule. This file is the only
//  place in the project that says so.
//
//  WHY IT IS A FILE OF ITS OWN
//
//  That one sentence was written four times, in three languages, and no two
//  of them agreed:
//
//    .github/workflows/release.yml         awk: drop the title, then strip
//                                          at the first rule of dashes
//    bots/announce.js                      strip at the first rule of dashes,
//                                          always, no matter what is above it
//    test_announcement_covers_release.py   drop the title, and nothing else
//    bots/test/announce-preamble.test.js   drop the title, and nothing else
//    docs/RELEASING.md                     the slice BETWEEN the first two
//                                          rules
//
//  Radenlingga reported on 2026-11-26 that the channels had received the
//  editing instructions twice, for v0.1.14 and v0.1.15, because the workflow
//  kept the preamble and the preamble costs exactly the twelve lines the bot
//  sends. The fix taught release.yml to strip, and taught announce.js to
//  strip as well so that the bot would not depend on its caller.
//
//  Both strips are unconditional, so together they strip TWICE: the workflow
//  cuts at the rule under the preamble, and the bot then cuts at the next
//  rule it finds -- the one under the two paragraphs written to stand alone.
//  Measured on 2026-12-04 by running the workflow's own bash over
//  posts/v0.1.16/TAG_MESSAGE.txt and handing the result to the bot: what
//  came out began "WHAT WAS MISSING, AND WHAT IT MEANT HERE", with no
//  mention of the remote crash and no sentence telling anybody to update.
//
//  It has never reached a channel, for a reason that is worth writing down:
//  GitHub Actions has never run on this project's current home -- the
//  releases API reports zero runs -- so v0.1.16's assets and notes were
//  uploaded by hand, and its published page opens with "THIS IS THE FILE THE
//  ANNOUNCEMENT BOT READS" to this day. One path publishes the preamble and
//  the other deletes the release. The first release built by that workflow
//  would have taken whichever fault its own path carried.
//
//  THE RULE THIS FILE ENFORCES
//
//  Dropping the preamble is not "cut at a rule of dashes". It is "cut at the
//  rule of dashes IF what is above it is the preamble" -- which is what the
//  old function's own documentation claimed it did, and never checked. With
//  the check, the operation is idempotent: run it twice and the second call
//  finds release prose above the next rule and leaves it alone. Callers can
//  then compose in any order, which is the only property that makes four
//  callers safe.
//
//  It also stops a second fault that nothing had met yet. A release note may
//  legitimately draw a rule under a heading, and the old code cut there --
//  the 60-line bound was all that stood between a long note and losing its
//  own opening.
// ===========================================================================

'use strict';

/**
 * A rule of dashes: the separator the tag files draw, at 78, and anything
 * else a person might type in its place.
 */
const RULE = /^-{20,}\s*$/;

/**
 * Sentences that appear ONLY in the editing preamble of a tag message.
 *
 * Detection, not style: if none of these is above the rule, what is above it
 * is the release's own prose and must not be thrown away. The set is
 * deliberately redundant -- a file that has been reworded still matches on
 * the git command, which names the file being edited.
 *
 * bots/test/announce-preamble.test.js asserts that every tag message in
 * posts/ is still recognised by at least one of these, so the day a new file
 * is written in a shape this cannot see is the day the guard says so, rather
 * than the day the channels read our filing instructions.
 */
const PREAMBLE_MARKERS = [
    /^THIS IS THE FILE THE ANNOUNCEMENT BOT READS/m,
    /FIRST WHOLE PARAGRAPHS THAT FIT IN TWELVE LINES/,
    /^\s*git tag -a v[0-9][0-9.]* -F posts\//m,
    /Everything after them is for the release page/
];

/**
 * Lines that must never reach a channel or a release page.
 *
 * The preamble markers are what this module looks FOR; these are what the
 * guard looks for in the OUTPUT. Two different questions, and keeping them
 * in one file is what stops them drifting apart.
 */
const EDITING_GIVEAWAYS = [
    'THIS IS THE FILE THE ANNOUNCEMENT BOT READS',
    'Read the warning before editing',
    'git tag -a',
    'Nobody reviews',
    'Everything after them is for the release page',
    'THERE IS NO MANDATORY'
];

/**
 * True when `text` is the editing preamble of a tag message.
 */
function isPreamble(text) {
    return PREAMBLE_MARKERS.some((m) => m.test(String(text)));
}

/**
 * Drop the tag file's editorial preamble, and only that.
 *
 * Idempotent: a body that no longer carries a preamble is returned
 * unchanged, however many times it is passed through. That is the whole
 * point -- see the header.
 */
function withoutPreamble(text) {
    const lines = String(text).split('\n');
    for (let i = 0; i < lines.length; i++) {
        if (!RULE.test(lines[i])) continue;

        // The first rule in the file is the only candidate. A second one,
        // further down, has release prose above it by definition.
        if (!isPreamble(lines.slice(0, i).join('\n'))) return text;

        const rest = lines.slice(i + 1).join('\n').replace(/^\s*\n+/, '');
        // A body that is nothing but preamble is a different fault, and is
        // not silently emptied here: announce.js refuses an empty body
        // loudly, and that is where it should be refused.
        return rest.trim() ? rest : text;
    }
    return text;
}

/**
 * The release note, from the annotated tag message.
 *
 *   dropTitle   line 1 is the release title; gh prints it already.
 *   mandatory   a MANDATORY: line that the caller has hoisted above the
 *               notes, so that it is not printed twice. Only the first
 *               occurrence is removed, and only an exact match: v0.1.7's
 *               notes were edited by a regular expression that matched the
 *               word in the middle of a sentence explaining the convention,
 *               and the sentence lost its own middle.
 */
function releaseBody(tagMessage, opts) {
    const { dropTitle = true, mandatory = '' } = opts || {};
    let text = String(tagMessage).replace(/\r\n?/g, '\n');
    if (dropTitle) text = text.split('\n').slice(1).join('\n');
    text = withoutPreamble(text);
    const want = String(mandatory).trim();
    if (want) {
        const lines = text.split('\n');
        const at = lines.findIndex((l) => l.trim() === want);
        if (at >= 0) {
            lines.splice(at, 1);
            if ((lines[at] || '').trim() === '') lines.splice(at, 1);
            text = lines.join('\n');
        }
    }
    return text.replace(/^\s*\n+/, '');
}

module.exports = {
    RULE, PREAMBLE_MARKERS, EDITING_GIVEAWAYS,
    isPreamble, withoutPreamble, releaseBody
};
