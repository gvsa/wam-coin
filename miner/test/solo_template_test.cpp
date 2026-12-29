// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  solo_template_test.cpp -- the two things a solo block is silently wrong in
// ===========================================================================
//
//      g++ -std=c++17 -I../src -o solo_template_test solo_template_test.cpp
//
//  Both of the bugs tested here were found by mining a throwaway regtest
//  chain, and neither could have been found by reading the code, because in
//  both cases the miner's arithmetic agreed with itself at every step. The
//  node was the only party that disagreed, and it disagreed in three words.
//
//    1. BIP34's height. Consensus does not compare the height as a NUMBER; it
//       builds `CScript() << nHeight` and compares BYTES. Heights 1 to 16 are
//       single opcodes, not data pushes. Written without that case, the miner
//       passed a proposal against mainnet at height 3351 and was refused on a
//       fresh chain at height 1 -- a bug that can only appear in the first
//       sixteen blocks of a chain, which is when nobody is watching.
//
//    2. The RandomX seed. getblocktemplate renders it the way a uint256
//       prints, big-endian; RandomX is keyed with the internal bytes. Keyed
//       with the wire order, the miner hashes against a key nobody else uses
//       and the node answers "high-hash" -- which reads as bad luck. On a real
//       chain it reads as a machine that never finds anything.
//
//  The template below is not invented. It was taken verbatim from a running
//  wamd with `getblocktemplate '{"rules":["segwit"]}'`.
// ===========================================================================

#include <cstdint>
#include <cstdio>
#include <string>

#include "solo_template.h"
#include "rpc.h"
#include "solo.h"

using namespace wam;

static int failures = 0;
static int checks   = 0;

static std::string Hex(const Bytes& b)
{
    static const char* d = "0123456789abcdef";
    std::string s;
    for (uint8_t c : b) { s += d[c >> 4]; s += d[c & 15]; }
    return s;
}

static void Eq(const std::string& got, const std::string& want, const char* what)
{
    checks++;
    if (got == want) {
        std::printf("  ok    %s\n", what);
        return;
    }
    failures++;
    std::printf("  FAIL  %s\n          wanted %s\n          got    %s\n",
                what, want.c_str(), got.c_str());
}

// ---------------------------------------------------------------------------

static void HeightVector(int64_t height, const char* wantHex)
{
    char what[80];
    std::snprintf(what, sizeof(what), "height %lld encodes as %s",
                  (long long)height, wantHex);
    Eq(Hex(HeightPush(height)), wantHex, what);
}

static void TestHeights()
{
    std::printf("\nBIP34 height, as CScript::push_int64 writes it\n");

    // OP_0. A coinbase at height 0 cannot exist -- genesis is not mined -- but
    // the encoding is defined and getting it wrong here would hide the shape
    // of the rule.
    HeightVector(0, "00");

    // OP_1 .. OP_16: one opcode, no length byte. This is the case that was
    // missing, and the only one a live chain stops exercising after its first
    // sixteen blocks.
    HeightVector(1,  "51");
    HeightVector(2,  "52");
    HeightVector(15, "5f");
    HeightVector(16, "60");

    // 17 is where data pushes begin: a length byte, then the number.
    HeightVector(17, "0111");

    // Real heights, little-endian. 88 was mined by this miner on regtest; 3351
    // is the mainnet height whose proposal the miner first got accepted.
    HeightVector(88,   "0158");
    HeightVector(3351, "02170d");

    // The sign byte. 128 has its top bit set, so a bare 0x80 would read as a
    // negative script number and the height would not match.
    HeightVector(127, "017f");
    HeightVector(128, "028000");
    HeightVector(255, "02ff00");

    // Three bytes, and a three-byte value whose top bit is clear needs no
    // fourth. 8388608 does need one.
    HeightVector(65535,   "03ffff00");
    HeightVector(8388607, "03ffff7f");
    HeightVector(8388608, "0400008000");
}

// ---------------------------------------------------------------------------

// Taken verbatim from a running wamd on regtest, at height 89, after the
// chain's first key rotation (randomx_seedheight 64) so the seed is a real
// block hash rather than the bootstrap constant.
static const char* kTemplate =
"{\"capabilities\":[\"proposal\"],\"version\":536870912,\"rules\":[\"csv\",\"!segwit\",\"taproot\"],"
"\"vbavailable\":{},\"vbrequired\":0,"
"\"previousblockhash\":\"11dca7308c1f95b844aa630cc6ffc8701015c5edd123a3a5ee5c53c08219c224\","
"\"transactions\":[],\"coinbaseaux\":{},\"coinbasevalue\":5000000000,"
"\"longpollid\":\"11dca7308c1f95b844aa630cc6ffc8701015c5edd123a3a5ee5c53c08219c22489\","
"\"target\":\"7fffff0000000000000000000000000000000000000000000000000000000000\","
"\"mintime\":1789854943,\"mutable\":[\"time\",\"transactions\",\"prevblock\"],"
"\"noncerange\":\"00000000ffffffff\",\"sigoplimit\":80000,\"sizelimit\":4000000,"
"\"weightlimit\":4000000,\"curtime\":1789855038,\"bits\":\"207fffff\",\"height\":89,"
"\"devfee\":{\"amount\":250000000,"
"\"script\":\"76a914a21b54367f4bd15b9b33e6e9e8b87c5b2fab5c1688ac\","
"\"address\":\"TQkMCz4r2oWuFjAu8mAeGYDMuz4BNkmofz\",\"percent\":5,"
"\"last_height\":400000,\"active\":true},"
"\"randomx_seedhash\":\"eca37065ee2bcb3fa020a90ccfb6c71b75d741fb5bac83023a1f14c68f5b1d4f\","
"\"randomx_seedheight\":64,"
"\"default_witness_commitment\":\"6a24aa21a9ede2f61c3f71d1defd3fa999dfa36953755c690689799962b48bebd836974e8cf9\"}";

static void TestTemplate()
{
    std::printf("\nA real getblocktemplate, turned into a job\n");

    json::Value t;
    std::string err;
    checks++;
    if (!json::ParseLine(kTemplate, t, err)) {
        failures++;
        std::printf("  FAIL  the captured template does not parse: %s\n", err.c_str());
        return;
    }
    std::printf("  ok    the captured template parses\n");

    const Bytes en1 = {0xde, 0xad, 0xbe, 0xef};
    SoloTemplate st = BuildSoloTemplate(t, "wamrt1q9uynnmupf5jl920vgztyef0v3esfjvdzfxfhyt",
                                        NetParamsFor("regtest"), "/wam-miner/", en1, 4);

    // THE SEED IS REVERSED. This single line is the whole test: the wire value
    // is big-endian and RandomX takes the internal bytes.
    Eq(Hex(st.job.seed),
       "4f1d5b8fc6141f3a0283ac5bfb41d7751bc7b6cf0ca920a03fcb2bee6570a3ec",
       "the RandomX key is the seed hash reversed");

    // Not the wire order, stated separately so a future change that quietly
    // drops the reversal fails with a message that names the mistake.
    checks++;
    if (Hex(st.job.seed) ==
        "eca37065ee2bcb3fa020a90ccfb6c71b75d741fb5bac83023a1f14c68f5b1d4f") {
        failures++;
        std::printf("  FAIL  the key is the wire order: every hash would be "
                    "computed against a seed nobody else uses\n");
    } else {
        std::printf("  ok    the key is not the wire order\n");
    }

    // The prevhash goes into the header little-endian, the reverse of how the
    // node states it -- the same conversion, on a different field.
    Eq(Hex(Bytes(st.job.prevHash, st.job.prevHash + 32)),
       "24c21982c0535ceea5a323d1edc5151070c8ffc60c63aa44b8951f8c30a7dc11",
       "the previous block hash is reversed into header order");

    Eq(std::to_string(st.job.height), "89", "the height is the template's");
    Eq(std::to_string(st.coinbaseValue), "5000000000", "the coinbase value is the template's");
    Eq(std::to_string(st.devFeeAmount), "250000000", "the treasury is 5% of the subsidy");

    // The height is in the coinbase where consensus looks for it: first byte
    // of the scriptSig, which for 89 is a one-byte data push.
    const Bytes en2 = {0x00, 0x00, 0x00, 0x01};
    const Bytes cb  = SerializeCoinbase(st.job, en2);
    const std::string cbHex = Hex(cb);
    checks++;
    if (cbHex.find("0159") != std::string::npos) {
        std::printf("  ok    the coinbase carries height 89 as a data push\n");
    } else {
        failures++;
        std::printf("  FAIL  the coinbase does not carry height 89\n");
    }
}

// ---------------------------------------------------------------------------

/**
 * Three ways a number in a getblocktemplate reply could end the miner.
 *
 * --solo reads that reply over plaintext HTTP, so the party choosing these
 * values is the node --rpc points at, or anyone on the path to it. None of
 * the three is a crash. Two are a hang with memory climbing until the OOM
 * killer arrives, which is worse than a crash, because a miner that has
 * stopped is noticed and a miner that is spinning is not.
 *
 * Reported by bobbyning, 8 November 2026.
 */
static void Throws(void (*f)(), const char* what)
{
    checks++;
    try { f(); }
    catch (const std::exception&) { std::printf("  ok    %s\n", what); return; }
    failures++;
    std::printf("  FAIL  %s -- it returned instead\n", what);
}

static void PushNegativeOne()  { HeightPush(-1); }
static void PushIntMin()       { HeightPush(INT64_MIN); }

static void TestHostileNumbers()
{
    std::printf("\nNumbers a node should never send, and what they used to do\n");

    // 1. HeightPush ran forever on any negative height. `v >>= 8` on a
    //    negative int64 is an arithmetic shift: -1 >> 8 is -1, so the loop
    //    never reaches zero and appends a byte every turn. This cannot be
    //    written as "it returns the wrong bytes" -- before the fix it did
    //    not return.
    Throws(PushNegativeOne, "HeightPush(-1) is refused, not looped on");
    Throws(PushIntMin,      "HeightPush(INT64_MIN) is refused");

    // and every height that is real still encodes exactly as it did
    HeightVector(0,  "00");
    HeightVector(1,  "51");
    HeightVector(89, "0159");

    // 2. int64_t(double) is undefined when the value does not fit, and
    //    x86-64 resolves it as INT64_MIN. So "height": 1e300 reached
    //    HeightPush as a negative number, through a field that is
    //    arithmetically positive.
    json::Value big;
    std::string err;
    checks++;
    if (json::ParseLine("{\"height\":1e300}", big, err)) {
        std::printf("  ok    1e300 parses as JSON, which it must\n");
    } else {
        failures++;
        std::printf("  FAIL  1e300 did not parse: %s\n", err.c_str());
    }
    checks++;
    try {
        const int64_t got = big["height"].AsInt();
        failures++;
        std::printf("  FAIL  AsInt turned 1e300 into %lld\n", (long long)got);
    } catch (const std::exception&) {
        std::printf("  ok    AsInt refuses 1e300 rather than answering INT64_MIN\n");
    }

    // 3. End to end, on the first-poll path of --solo: the captured template
    //    with one field changed and nothing else.
    const std::string good(kTemplate);
    const Bytes en1 = {0xde, 0xad, 0xbe, 0xef};
    const char* const bad[] = { "\"height\":-1", "\"height\":1e300", "\"height\":0" };
    const char* const says[] = {
        "a template with height -1 is refused",
        "a template with height 1e300 is refused",
        "a template with height 0 is refused",
    };
    for (int i = 0; i < 3; i++) {
        std::string s = good;
        const size_t at = s.find("\"height\":89");
        s.replace(at, std::string("\"height\":89").size(), bad[i]);
        json::Value t2;
        std::string e2;
        checks++;
        if (!json::ParseLine(s, t2, e2)) {
            failures++;
            std::printf("  FAIL  the edited template does not parse: %s\n", e2.c_str());
            continue;
        }
        try {
            BuildSoloTemplate(t2, "wamrt1q9uynnmupf5jl920vgztyef0v3esfjvdzfxfhyt",
                              NetParamsFor("regtest"), "/wam-miner/", en1, 4);
            failures++;
            std::printf("  FAIL  %s -- it built a job\n", says[i]);
        } catch (const std::exception&) {
            std::printf("  ok    %s\n", says[i]);
        }
    }

    // ---- MONEY THAT IS NOT MONEY -----------------------------------------
    //
    // AsInt asks whether a JSON number fits in an int64. 2^62 does, and then
    // `totalFees += fee` wraps on the second such transaction while
    // `(coinbasevalue - totalFees) * 5` wraps on the first. The miner
    // computes a nonsense treasury figure, throws, and SoloSession::Refresh
    // re-polls every five seconds for ever -- a template that will never be
    // mined, asked for again and again.
    //
    // Reported by Martam, 13 November 2026, reproduced under UBSan at both
    // sites and by this project's own scripts/fuzz_miner.sh, which found the
    // multiplication on its own at about 200,000 cases.
    //
    // The bound is consensus: no amount on this chain exceeds 22,000,000 WAM,
    // so a fee above it is not a fee. The third case is the one a bound on
    // each value alone would miss -- two amounts that are each legal and
    // together are more money than exists.
    {
        const char* const cases[] = {
            "\"transactions\":[{\"data\":\"00\",\"txid\":\"0000000000000000000000000000000000000000000000000000000000000001\",\"fee\":4611686018427387904},{\"data\":\"00\",\"txid\":\"0000000000000000000000000000000000000000000000000000000000000002\",\"fee\":4611686018427387904}]",
            "\"transactions\":[{\"data\":\"00\",\"txid\":\"0000000000000000000000000000000000000000000000000000000000000001\",\"fee\":4611686018427387904}]",
            "\"transactions\":[{\"data\":\"00\",\"txid\":\"0000000000000000000000000000000000000000000000000000000000000001\",\"fee\":2000000000000000},{\"data\":\"00\",\"txid\":\"0000000000000000000000000000000000000000000000000000000000000002\",\"fee\":2000000000000000}]",
        };
        const char* const what[] = {
            "two fees of 2^62 are refused, not accumulated",
            "one fee of 2^62 is refused, not multiplied",
            "fees that are each legal and together are not",
        };
        for (int i = 0; i < 3; i++) {
            std::string s2 = good;
            const size_t at = s2.find("\"transactions\":[]");
            s2.replace(at, std::string("\"transactions\":[]").size(), cases[i]);
            json::Value t4;
            std::string e4;
            checks++;
            if (!json::ParseLine(s2, t4, e4)) {
                failures++;
                std::printf("  FAIL  a hostile-fee template does not parse: %s\n", e4.c_str());
                continue;
            }
            try {
                BuildSoloTemplate(t4, "wamrt1q9uynnmupf5jl920vgztyef0v3esfjvdzfxfhyt",
                                  NetParamsFor("regtest"), "/wam-miner/", en1, 4);
                failures++;
                std::printf("  FAIL  %s -- it built a job\n", what[i]);
            } catch (const std::exception& e) {
                // THE REASON MATTERS, NOT ONLY THAT IT THREW.
                //
                // With the bound removed the arithmetic wraps and the
                // treasury cross-check further down throws anyway -- so a
                // test that only asked "did it throw" passed on the broken
                // code. UBSan sees the overflow; this sees which guard
                // stopped it.
                const std::string why = e.what();
                if (why.find("not an amount of WAM") == std::string::npos &&
                    why.find("more money than exists") == std::string::npos) {
                    failures++;
                    std::printf("  FAIL  %s -- it was refused for the wrong "
                                "reason, so the arithmetic ran first: %s\n",
                                what[i], why.c_str());
                } else {
                    std::printf("  ok    %s\n", what[i]);
                }
            }
        }
    }

    // and the real one still builds, so the bound did not eat the chain
    json::Value t3;
    std::string e3;
    checks++;
    if (json::ParseLine(kTemplate, t3, e3)) {
        try {
            SoloTemplate st = BuildSoloTemplate(
                t3, "wamrt1q9uynnmupf5jl920vgztyef0v3esfjvdzfxfhyt",
                NetParamsFor("regtest"), "/wam-miner/", en1, 4);
            if (st.job.height == 89) {
                std::printf("  ok    the real template still builds at height 89\n");
            } else {
                failures++;
                std::printf("  FAIL  the real template built at height %lld\n",
                            (long long)st.job.height);
            }
        } catch (const std::exception& ex) {
            failures++;
            std::printf("  FAIL  the real template now throws: %s\n", ex.what());
        }
    } else {
        failures++;
        std::printf("  FAIL  the captured template does not parse: %s\n", e3.c_str());
    }
}

// ---------------------------------------------------------------------------

static void Is(bool got, bool want, const char* what)
{
    checks++;
    if (got == want) { std::printf("  ok    %s\n", what); return; }
    failures++;
    std::printf("  FAIL  %s (wanted %s)\n", what, want ? "same work" : "new work");
}

/**
 * The same work, or only the same moment?
 *
 * A solo miner polls the node every five seconds and the node answers every
 * time. Before this was distinguished, each answer minted a new job id and
 * the job a worker was still hashing scrolled out of a list bounded by count
 * -- taking its transactions with it, so the block could not be built.
 *
 * On 2026-09-26 a miner solved height 7838 ninety-nine seconds after it
 * started and the block was refused: "job 7838.9 is no longer held". These
 * checks are that failure written down so it cannot come back quietly.
 */
static void TestSameWork()
{
    std::printf("\nthe same work, or only the same moment?\n");

    json::Value t;
    std::string err;
    if (!json::ParseLine(kTemplate, t, err)) {
        checks++; failures++;
        std::printf("  FAIL  the captured template does not parse\n");
        return;
    }
    const Bytes en1 = {0xde, 0xad, 0xbe, 0xef};
    const char* addr = "wamrt1q9uynnmupf5jl920vgztyef0v3esfjvdzfxfhyt";
    SoloTemplate a = BuildSoloTemplate(t, addr, NetParamsFor("regtest"),
                                       "/wam-miner/", en1, 4);

    // The node asked twice with nothing having happened in between. This is
    // the case that was costing blocks: it must be the same work.
    SoloTemplate b = BuildSoloTemplate(t, addr, NetParamsFor("regtest"),
                                       "/wam-miner/", en1, 4);
    Is(SameWork(a, b), true, "two identical templates are one job");

    // curtime advances on every call. It is the one header field a miner may
    // hold or roll on its own, and treating it as new work is exactly the bug.
    SoloTemplate c = b;
    c.job.ntime = b.job.ntime + 7;
    Is(SameWork(a, c), true, "a later ntime alone is still the same job");

    // And the id of the reply is not the work either.
    SoloTemplate d = b;
    d.longPollId = "something-else";
    Is(SameWork(a, d), true, "a different longpollid is still the same job");

    // Everything that reaches the header or the body is new work.
    SoloTemplate e = b; e.prevHashHex = std::string(64, 'a');
    Is(SameWork(a, e), false, "a new chain tip is new work");

    SoloTemplate f = b; f.job.height += 1;
    Is(SameWork(a, f), false, "a new height is new work");

    SoloTemplate g = b; g.job.nbits ^= 1u;
    Is(SameWork(a, g), false, "new nbits is new work");

    SoloTemplate h = b; h.job.version ^= 1u;
    Is(SameWork(a, h), false, "a new version is new work");

    SoloTemplate i = b; i.job.seed.push_back(0x01);
    Is(SameWork(a, i), false, "a new RandomX key is new work");

    SoloTemplate j = b; j.job.coinb2.push_back(0x01);
    Is(SameWork(a, j), false, "a changed coinbase is new work");

    SoloTemplate k = b; k.job.merkleBranch.push_back({});
    Is(SameWork(a, k), false, "a changed merkle branch is new work");

    SoloTemplate l = b;
    l.job.txs = std::make_shared<const std::vector<TemplateTx>>(1);
    Is(SameWork(a, l), false, "a changed transaction set is new work");
}

// ---------------------------------------------------------------------------


/* ---------------------------------------------------------------------------
 * THE TREASURY RULE ENDS AT 400,000, AND THE MINER DID NOT KNOW
 *
 * WAM-1 pays the treasury from height 1 to 400,000. CheckDevFeeOutput returns
 * true for anything above WAM_DEVFEE_LAST_HEIGHT, so from 400,001 a coinbase
 * that omits the output is valid, and getblocktemplate reports amount 0,
 * active false, last_height 400000.
 *
 * BuildSoloTemplate read `amount` and `script` and nothing else, and the
 * exact check computed 5% of the subsidy with no height condition at all. At
 * 400,001 it expected 62,500,000 satoshi against a node correctly reporting 0
 * and threw -- on every template. The only amount consensus accepts from that
 * height is the one this miner refused, so no honest node could feed it: the
 * solo miner stops, for a reason its error message does not name.
 *
 * Reported by ulwan66, 19 December 2026.
 * ------------------------------------------------------------------------ */
static std::string TemplateAt(int64_t height, const char* amount,
                              const char* active)
{
    std::string s = kTemplate;
    const std::string oldH = "\"height\":89,";
    s.replace(s.find(oldH), oldH.size(), "\"height\":" + std::to_string(height) + ",");
    const std::string oldA = "\"amount\":250000000,";
    s.replace(s.find(oldA), oldA.size(),
              "\"amount\":" + std::string(amount) + ",");
    const std::string oldAct = "\"active\":true";
    s.replace(s.find(oldAct), oldAct.size(),
              "\"active\":" + std::string(active));
    return s;
}

static SoloTemplate BuildAt(const std::string& raw)
{
    json::Value t;
    std::string err;
    if (!json::ParseLine(raw, t, err)) throw std::runtime_error("fixture: " + err);
    const Bytes en1 = {0xde, 0xad, 0xbe, 0xef};
    return BuildSoloTemplate(t, "wamrt1q9uynnmupf5jl920vgztyef0v3esfjvdzfxfhyt",
                             NetParamsFor("regtest"), "/wam-miner/", en1, 4);
}

static void TestDevFeeSunset()
{
    std::printf("\nThe treasury rule ends, and the miner has to end with it\n");

    // Inside the rule: unchanged, and the fixture's own 5% still holds.
    checks++;
    try {
        BuildAt(TemplateAt(400000, "250000000", "true"));
        std::printf("  ok    400,000 -- the last paying height still builds\n");
    } catch (const std::exception& e) {
        failures++;
        std::printf("  FAIL  400,000 should still pay the treasury: %s\n", e.what());
    }

    // One past it: the node says 0 and means it.
    checks++;
    try {
        SoloTemplate paying = BuildAt(TemplateAt(400000, "250000000", "true"));
        SoloTemplate st     = BuildAt(TemplateAt(400001, "0", "false"));
        std::printf("  ok    400,001 -- a template with no treasury claim builds\n");

        checks++;
        if (st.devFeeAmount != 0) {
            failures++;
            std::printf("  FAIL  devFeeAmount is %lld past the sunset\n",
                        (long long)st.devFeeAmount);
        } else {
            std::printf("  ok    and it carries no treasury amount\n");
        }

        // AND NO ZERO-VALUE OUTPUT EITHER.
        //
        // CheckDevFeeOutput's own comment says requiring a 0-value output
        // would only bloat the UTXO set, and this miner would otherwise write
        // one into every block it finds for the rest of the chain's life.
        //
        // Measured as a length, because that is what an omitted output is: 8
        // bytes of value, the script's length byte, and a 25-byte P2PKH
        // script -- 34 in all, against the same template one height earlier.
        const size_t payingLen = paying.job.coinb1.size() + paying.job.coinb2.size();
        const size_t sunsetLen = st.job.coinb1.size() + st.job.coinb2.size();
        checks++;
        if (payingLen < 34 || payingLen - sunsetLen != 34) {
            failures++;
            std::printf("  FAIL  the coinbase is %zu bytes against %zu at the "
                        "last paying height; dropping the 34-byte treasury "
                        "output should be the only difference\n",
                        sunsetLen, payingLen);
        } else {
            std::printf("  ok    and the 0-value output is not in the coinbase\n");
        }
    } catch (const std::exception& e) {
        failures++;
        std::printf("  FAIL  400,001 must build -- consensus asks for nothing "
                    "there: %s\n", e.what());
    }

    // Far past it, where the subsidy has halved several times.
    checks++;
    try {
        BuildAt(TemplateAt(600000, "0", "false"));
        std::printf("  ok    600,000 -- still builds\n");
    } catch (const std::exception& e) {
        failures++;
        std::printf("  FAIL  600,000: %s\n", e.what());
    }

    // ---- and a node whose two answers disagree is refused ----------------
    //
    // Both fields come over plaintext HTTP from a node this file treats as
    // untrusted. Refusing a self-contradicting template costs nothing: it
    // would produce a block consensus rejects anyway.
    checks++;
    try {
        BuildAt(TemplateAt(400001, "0", "true"));
        failures++;
        std::printf("  FAIL  active:true at 400,001 was accepted\n");
    } catch (const std::exception&) {
        std::printf("  ok    active:true past last_height is refused\n");
    }

    checks++;
    try {
        BuildAt(TemplateAt(399999, "0", "false"));
        failures++;
        std::printf("  FAIL  active:false below last_height was accepted\n");
    } catch (const std::exception&) {
        std::printf("  ok    active:false below last_height is refused\n");
    }

    // A node still paying the treasury after the rule ended is paying away
    // the miner's subsidy, and consensus would accept the block.
    checks++;
    try {
        BuildAt(TemplateAt(400001, "250000000", "false"));
        failures++;
        std::printf("  FAIL  a treasury payment past the sunset was accepted\n");
    } catch (const std::exception&) {
        std::printf("  ok    a treasury payment past the sunset is refused\n");
    }
}


/* ---------------------------------------------------------------------------
 * A BETTER TEMPLATE WAS KEPT AND NEVER GIVEN TO THE WORKERS
 *
 * SoloSession::Refresh published a job only when the TIP had moved. A template
 * arriving on the same tip with a different transaction set got a new id and
 * replaced m_current -- and the workers were never told it existed. They went
 * on hashing the header of a template the node had already improved on, until
 * the tip moved, which on this chain is two minutes. The fees in every
 * transaction that arrived mid-block were lost, every block, because the
 * miner was never asked to work on them.
 *
 * Reported by mpit, 10 December 2026. The other half of his report -- that
 * every one of those templates was also KEPT, with nothing able to drop one
 * while the tip stood still -- is solo_memory_test.cpp.
 * ------------------------------------------------------------------------ */
static void TestPublishesBetterWork()
{
    std::printf("\nA template on the same tip is still work the miner has not seen\n");

    const SoloTemplate held = BuildAt(TemplateAt(400000, "250000000", "true"));

    // The same answer again: the node replies to every poll whether or not
    // anything moved, and minting an id per reply is what cost a block in
    // September 2026.
    checks++;
    {
        const SoloTemplate again = BuildAt(TemplateAt(400000, "250000000", "true"));
        if (SoloSession::ShouldPublish(again, held, true)) {
            failures++;
            std::printf("  FAIL  an unchanged template would be republished\n");
        } else {
            std::printf("  ok    an unchanged template is not republished\n");
        }
    }

    // The same tip, a different coinbase. SameWork lists the coinbase as
    // part of the work, so this is a job the workers have not been given.
    checks++;
    {
        SoloTemplate better = BuildAt(TemplateAt(400000, "250000000", "true"));
        better.job.coinb2.push_back(0x00);        // a transaction arrived
        if (SoloSession::ShouldPublish(better, held, true)) {
            std::printf("  ok    a changed template on the SAME tip is published\n");
        } else {
            failures++;
            std::printf("  FAIL  a changed template on the same tip is kept and "
                        "never published; the workers hash the old header for a "
                        "whole block\n");
        }
    }

    // And that is not a new block, so in-flight work must not be thrown away.
    checks++;
    {
        SoloTemplate better = BuildAt(TemplateAt(400000, "250000000", "true"));
        better.job.coinb2.push_back(0x00);
        if (SoloSession::TipMoved(better, held)) {
            failures++;
            std::printf("  FAIL  a same-tip template reads as a new block, so "
                        "workers discard work the block is still worth\n");
        } else {
            std::printf("  ok    and it is not reported as a new block\n");
        }
    }

    // A moved tip is both.
    checks++;
    {
        SoloTemplate next = BuildAt(TemplateAt(400000, "250000000", "true"));
        next.prevHashHex = std::string(64, 'a');
        const bool ok = SoloSession::TipMoved(next, held) &&
                        SoloSession::ShouldPublish(next, held, true);
        if (ok) {
            std::printf("  ok    a moved tip is a new block AND is published\n");
        } else {
            failures++;
            std::printf("  FAIL  a moved tip was not treated as new work\n");
        }
    }

    // The first template of a run, with nothing held.
    checks++;
    {
        const SoloTemplate nothing{};
        if (SoloSession::ShouldPublish(held, nothing, false)) {
            std::printf("  ok    the first template of a run is published\n");
        } else {
            failures++;
            std::printf("  FAIL  the miner would start with no job at all\n");
        }
    }
}

int main()
{
    std::printf("\nsolo_template_test\n");
    TestHeights();
    TestTemplate();
    TestDevFeeSunset();
    TestPublishesBetterWork();
    TestHostileNumbers();
    TestSameWork();
    std::printf("\n  %d checks, %d failure(s)\n\n", checks, failures);
    return failures ? 1 : 0;
}
