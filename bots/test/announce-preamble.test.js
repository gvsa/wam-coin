// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  announce-preamble.test.js -- the channels get the release, not the file's
//                               editing instructions
// ===========================================================================
//
//      node bots/test/announce-preamble.test.js
//
//  WHY THIS EXISTS
//
//  posts/<version>/TAG_MESSAGE.txt opens with four paragraphs addressed to
//  whoever edits it: "THIS IS THE FILE THE ANNOUNCEMENT BOT READS", the git
//  command, and the warning that the first two paragraphs are what the
//  channels see. A rule of dashes separates that from the release.
//
//  release.yml built the release body with `tail -n +2`, which drops the
//  title and keeps the preamble. announce.js then sends the first whole
//  paragraphs that fit in twelve lines, and the preamble costs exactly
//  twelve: 1, then 1+1, then 5+1, then 2+1.
//
//  So the Telegram and Discord announcements for v0.1.14 and v0.1.15 were
//  the editing instructions and "Full notes at the link below". Nothing
//  about either release reached anybody. Reported by Radenlingga on
//  2026-11-26.
//
//  The two things meant to catch it -- docs/RELEASING.md's render command
//  and test_announcement_covers_release.py -- split the tag file on the
//  dashes first, so they rendered a body production never built. That is
//  the fault this file is shaped against: it starts from the tag file and
//  the workflow's own construction, and asserts on what comes out the far
//  end.
//
//  AND THIS FILE WAS THE FOURTH CONSTRUCTION.
//
//  The function below used to say, in its own comment, that release.yml
//  hands the bot "the tag message without its first line. The preamble is
//  still in it; dropping that is the bot's job" -- and that stopped being
//  true in the same commit that wrote it, 822d88a, which taught release.yml
//  to drop the preamble itself. So this guard measured a body the workflow
//  no longer built, and could not see that the two strips now compose:
//  the workflow cuts at the rule under the preamble and the bot cuts at the
//  next rule, which is the one under the two paragraphs that exist to stand
//  alone. Measured on 2026-12-04 over posts/v0.1.16/TAG_MESSAGE.txt: the
//  announcement began "WHAT WAS MISSING, AND WHAT IT MEANT HERE".
//
//  So both paths are asserted here now, from one definition --
//  bots/lib/release_body.js -- which is the only place in the project that
//  says what a release note is:
//
//    CI    the workflow builds the body, the bot is handed it, and the bot
//          must not cut it again
//    HAND  nothing built it: the whole tag message minus its title reaches
//          the bot, which must cut the preamble itself. v0.1.16's published
//          page is exactly this, because Actions has never run on this
//          account.
//
//  They must produce the same announcement. If they ever differ, one of the
//  five callers has grown an opinion of its own again.
// ===========================================================================

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..', '..');
const A = require(path.join(ROOT, 'bots', 'announce.js'));
const { toPlain } = require(path.join(ROOT, 'bots', 'lib', 'markup.js'));
const RB = require(path.join(ROOT, 'bots', 'lib', 'release_body.js'));

let pass = 0;
const fail = [];

function test(name, fn) {
    try { fn(); pass++; console.log(`  \x1b[32mok\x1b[0m    ${name}`); }
    catch (e) { fail.push(name); console.log(`  \x1b[31mFAIL\x1b[0m  ${name}\n        ${e.message}`); }
}

/** What reaches the bot when the workflow built the notes: the release body
 *  as .github/workflows/release.yml constructs it, which is this call. */
function ciBody(file) {
    return RB.releaseBody(fs.readFileSync(file, 'utf8'));
}

/** What reaches the bot when a person uploaded the notes: the tag message
 *  minus its title, preamble and all. v0.1.16's published page is this. */
function handBody(file) {
    return fs.readFileSync(file, 'utf8').split('\n').slice(1).join('\n');
}

function sentFrom(body, tag) {
    return toPlain(A.releaseMessage({
        tag, name: `WAM Coin ${tag}`,
        url: `https://wamcoin.org/releases/${tag}`,
        body, prerelease: true
    }));
}

function sent(file, tag) {
    return sentFrom(handBody(file), tag);
}

const posts = path.join(ROOT, 'posts');
const tags = fs.readdirSync(posts)
    .filter((d) => /^v\d+\.\d+\.\d+$/.test(d))
    .filter((d) => fs.existsSync(path.join(posts, d, 'TAG_MESSAGE.txt')))
    .sort();

console.log('\n\x1b[1m  the channels get the release, not the preamble\x1b[0m\n');

assert.ok(tags.length > 0, 'no tag messages were found to check');

for (const tag of tags) {
    const file = path.join(posts, tag, 'TAG_MESSAGE.txt');
    const out = sent(file, tag);

    // THE PREAMBLE HAS TO BE RECOGNISABLE, OR NOTHING BELOW MATTERS.
    //
    // withoutPreamble cuts at the rule of dashes only when what is above it
    // is the preamble -- that check is what makes it idempotent and the five
    // callers safe. The cost of the check is that a tag file written in a
    // shape it cannot see would be published whole, preamble and all, with
    // nothing failing. So the recognition itself is asserted, per file,
    // before any question about the output.
    //
    // From v0.1.18 there is none. The message of a tag is the page a reader
    // opens at GitLab, so what is said to whoever edits the file is said in
    // docs/RELEASING.md. A file with one sentence of it still has to pass.
    const raw0 = fs.readFileSync(file, 'utf8');
    const edited = RB.EDITING_GIVEAWAYS.some((g) => raw0.includes(g));
    test(`${tag}: its preamble is recognised as one, or it has none`, () => {
        const raw = fs.readFileSync(file, 'utf8');
        const lines = raw.split('\n');
        if (!edited) {
            assert.strictEqual(RB.withoutPreamble(raw), raw, 'something was cut from a note with no preamble');
            return;
        }
        const i = lines.findIndex((l) => RB.RULE.test(l));
        assert.ok(i >= 0, 'the tag file has no rule of dashes under its preamble');
        assert.ok(RB.isPreamble(lines.slice(0, i).join('\n')),
            'nothing above this file\'s first rule of dashes matches any '
            + 'marker in bots/lib/release_body.js, so the preamble would be '
            + 'published as part of the release. Either the file was written '
            + 'in a new shape, or a marker needs to be added there.');
    });

    // THE TWO WAYS A RELEASE CAN BE PUBLISHED MUST ANNOUNCE THE SAME THING.
    //
    // The workflow builds the body and the bot is handed it; or a person
    // uploads the tag message and the bot gets the preamble too. Both happen
    // in this project -- v0.1.16 was the second, because GitHub Actions has
    // never run on this account. If the two disagree, whichever path the
    // release happens to take decides what the channels hear.
    // CUTTING TWICE IS CUTTING ONCE, OR THE CALLERS CANNOT COMPOSE.
    //
    // This is the property the old code lacked, stated as a property rather
    // than as an example: five callers, two of which cut, in an order nobody
    // controls. The day an unconditional cut comes back this line fails,
    // whatever the tag files happen to look like that day.
    test(`${tag}: dropping the preamble twice drops no more than once`, () => {
        const raw = fs.readFileSync(file, 'utf8');
        const once = RB.withoutPreamble(raw);
        assert.strictEqual(RB.withoutPreamble(once), once,
            'the second call cut again. A body that no longer has a preamble '
            + 'lost something anyway -- which is how the release prose under '
            + 'the second rule of dashes became the announcement.');
    });

    test(`${tag}: the workflow's body and a hand-made one announce alike`, () => {
        assert.strictEqual(sentFrom(ciBody(file), tag), out,
            'the announcement differs depending on who built the release '
            + 'notes. The body construction has grown a second opinion '
            + 'again -- bots/lib/release_body.js is meant to be the only one.');
    });

    test(`${tag}: no editing instruction reaches the channel`, () => {
        for (const giveaway of RB.EDITING_GIVEAWAYS) {
            assert.ok(!out.includes(giveaway),
                `the announcement contains "${giveaway}" -- that paragraph is `
                + 'addressed to whoever edits the tag file, not to the channel');
        }
    });

    test(`${tag}: the release's own first paragraph is in it`, () => {
        const raw = fs.readFileSync(file, 'utf8');
        const i = edited ? raw.split('\n').findIndex((l) => /^-{20,}\s*$/.test(l)) : 0;
        assert.ok(i >= 0, 'the tag file has no rule of dashes under its preamble');
        // A MANDATORY: line is lifted out of the body and printed above the
        // title, so it is not the opening the channel reads. Skip past it
        // and any paragraph of the tag file's own warning about it.
        const paras = raw.split('\n').slice(i + 1).join('\n')
            .replace(/^\s*\n+/, '').split('\n\n')
            .map((p) => p.trim()).filter(Boolean)
            .filter((p) => !/^MANDATORY:/.test(p)
                        && !/^THERE IS NO MANDATORY/.test(p));
        const first = (paras[0] || '').split('\n')[0].trim();
        assert.ok(first.length > 0, 'nothing follows the rule of dashes');
        assert.ok(out.includes(first.slice(0, 40)),
            `the announcement does not contain the release's opening line:\n`
            + `        ${first.slice(0, 70)}`);
    });

    test(`${tag}: it says more than "full notes at the link"`, () => {
        // The whole failure, reduced to one number: a preamble-only
        // announcement had nothing between the title and that sentence.
        const marker = 'Full notes at the link below.';
        const head = out.split(marker)[0];
        const words = head.split(/\s+/).filter(Boolean).length;
        assert.ok(words > 40,
            `only ${words} words reached the channel before "${marker}" -- `
            + 'that is a release announced by its own filing instructions');
    });
}

console.log();
if (fail.length) {
    console.log(`\x1b[31m\x1b[1m  ${fail.length} failed\x1b[0m`);
    for (const f of fail) console.log(`        ${f}`);
    process.exit(1);
}
console.log(`\x1b[32m\x1b[1m  ${pass} passed across ${tags.length} release(s)\x1b[0m\n`);
