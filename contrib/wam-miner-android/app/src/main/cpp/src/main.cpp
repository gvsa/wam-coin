// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  wam-miner -- the reference CPU miner for WAM Coin
// ===========================================================================
//
//      wam-miner -o stratum+tcp://pool.wamcoin.org:3333 -u <your WAM address>
//
//  WHY THIS EXISTS
//  ---------------
//  WAM's proof of work is RandomX over a Bitcoin-style 80-byte header. That
//  combination is deliberate -- RandomX for CPU fairness, Bitcoin's header so
//  the chain inherits twenty years of reviewed consensus code -- but it means
//  no existing miner speaks it. xmrig hashes Monero's blob layout; cpuminer
//  hashes SHA-256. Without this binary, WAM would be a chain nobody could mine.
//
//  It is intentionally small and dependency-free: a stranger should be able to
//  read all of it in an afternoon and build it with one g++ invocation. A
//  miner asks people to run unknown code on their own hardware, and the only
//  honest answer to "why should I trust it" is "here is all of it".
//
//  WHAT IT DOES NOT DO
//  -------------------
//  No GPU, no CUDA, no OpenCL. RandomX is designed to be poor on GPUs; adding
//  half-speed GPU support would only invite people to waste electricity.
//  No developer fee: this binary mines to the address you pass and to nothing
//  else. WAM's 5% treasury is a consensus rule paid by the coinbase itself,
//  visible in every block, and is not something a miner needs to cooperate in.

#include <atomic>
#include <cinttypes>
#include <csignal>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <ctime>
#include <random>
#include <string>
#include <thread>
#include <vector>

#include "json.h"
#include "plaintext.h"
#include "tls.h"
#include "platform.h"
#include "randomx_engine.h"
#include "sha256.h"
#include "solo.h"
#include "stratum.h"
#include "util.h"
#include "webui.h"

namespace wam {

// ---------------------------------------------------------------------------
// Logging
// ---------------------------------------------------------------------------

namespace {

bool g_colour = true;

// HOW LONG A REBUILD HAS TO BE LEFT ALONE.
//
// The RandomX key rotates once per epoch -- WAM_RANDOMX_EPOCH_BLOCKS is
// 2048, which at the chain's measured spacing is about three days. Five
// minutes is therefore a thousand times shorter than anything legitimate,
// and a thousand times longer than the three seconds an attacker needs to
// keep a 2 GiB rebuild running for ever. See PublishJob.
constexpr int64_t kRekeyCooldownMs = 5 * 60 * 1000;

const char* C(const char* code) { return g_colour ? code : ""; }

#define CLR_RESET  C("\033[0m")
#define CLR_DIM    C("\033[90m")
#define CLR_GREEN  C("\033[32m")
#define CLR_YELLOW C("\033[33m")
#define CLR_RED    C("\033[31m")
#define CLR_CYAN   C("\033[36m")
#define CLR_BOLD   C("\033[1m")

std::mutex g_printMutex;

// The last few lines, kept so that --ui can show them. A person who opened a
// page rather than a terminal still has to be able to see the pool refuse an
// address, and that sentence is only ever printed. Bounded and overwritten:
// this is a tail, not a log file, and the terminal already has the whole of
// it. Guarded by g_printMutex, which every writer already holds.
constexpr size_t kLogTail = 40;
std::deque<std::string> g_logTail;

void LogLine(const char* colour, const char* tag, const std::string& words)
{
    const std::string msg = OneLine(words);

    const std::time_t now = std::time(nullptr);
    std::tm tm{};
    LocalTime(now, tm);

    char stamp[16];
    std::strftime(stamp, sizeof(stamp), "%H:%M:%S", &tm);

    std::lock_guard<std::mutex> lock(g_printMutex);
    std::printf("%s%s%s %s%-8s%s %s\n",
                CLR_DIM, stamp, CLR_RESET, colour, tag, CLR_RESET, msg.c_str());
    std::fflush(stdout);

    g_logTail.push_back(std::string(stamp) + "  " + msg);
    while (g_logTail.size() > kLogTail) g_logTail.pop_front();
}

/** A copy of the tail, for the page. */
std::vector<std::string> LogTail()
{
    std::lock_guard<std::mutex> lock(g_printMutex);
    return std::vector<std::string>(g_logTail.begin(), g_logTail.end());
}

void Info(const std::string& m)  { LogLine(CLR_CYAN,   "miner",  m); }
void Good(const std::string& m)  { LogLine(CLR_GREEN,  "accept", m); }
void Warn(const std::string& m)  { LogLine(CLR_YELLOW, "warn",   m); }
void Fail(const std::string& m)  { LogLine(CLR_RED,    "error",  m); }
void Job(const std::string& m)   { LogLine(CLR_BOLD,   "job",    m); }

} // namespace

// ---------------------------------------------------------------------------
// Shared state between the I/O thread and the workers
// ---------------------------------------------------------------------------

struct SharedState {
    std::mutex  jobMutex;
    StratumJob  job;
    std::atomic<uint64_t> jobEpoch{0};       // bumped on every new job
    // Set once a job yields a block, which idles the workers until the next
    // job arrives. Zero means "nothing solved": job epochs start at 1, so the
    // value is free to carry that meaning, and a rejected block restores it
    // rather than leaving every worker asleep on a chain that never moved.
    std::atomic<uint64_t> solvedEpoch{0};
    std::atomic<uint64_t> difficultyBits{0}; // double, bit-cast, for lock-free reads

    std::atomic<bool>     running{true};
    std::atomic<bool>     connected{false};

    std::atomic<uint64_t> hashes{0};
    std::atomic<uint64_t> submitted{0};
    std::atomic<uint64_t> accepted{0};
    std::atomic<uint64_t> rejected{0};
    std::atomic<uint64_t> blocksFound{0};

    // A BLOCK THAT LOST A RACE IS NOT A BLOCK THAT WENT MISSING.
    //
    // Two miners solving the same height within seconds of each other is not
    // a fault in anything; it is what proof of work is. One chain wins and
    // the other block is a side branch. Every solo miner with real hash rate
    // meets it, and at 7% of a network with two-minute blocks, often.
    //
    // It was counted as `rejected`, which fed the alarm below, which told the
    // operator in as many words not to leave the miner running. On 2026-10-03
    // a solo miner running 6 kH/s did exactly that: lost a race, read the
    // alarm repeating every thirty seconds, and shut down a miner that was
    // working perfectly. He was following our instruction. The instruction
    // was wrong.
    std::atomic<uint64_t> stale{0};

    // A BLOCK THE NODE REFUSED AND A BLOCK WE NEVER MANAGED TO SEND ARE NOT
    // THE SAME EVENT, AND WERE COUNTED AS ONE.
    //
    // `rejected` means the node looked at a block and said no -- a reason
    // exists, in its words, and the bytes are written to a file. Failing to
    // build or deliver the block at all was folded into the same counter,
    // with no file and no bytes, so the one case where the evidence is most
    // needed was the one case that produced none.
    //
    // On 2026-09-26 a solo miner solved a real block and this code could not
    // send it. The line he saw said "could not submit the block"; the tally
    // underneath said `rejected`, which is the node's word for something it
    // never saw. Counted apart now, and loud at the end of the run, because a
    // lost block is the only outcome here that costs somebody money.
    std::atomic<uint64_t> lost{0};

    // WHERE A SOLUTION GOES, decided once at startup.
    //
    // A worker that has found something must not know whether this miner is
    // talking to a pool or to a node: those are two destinations for one
    // result, not two kinds of mining. Setting it here keeps the hot loop
    // identical on both paths -- the loop that has produced every share since
    // August is not the place to put a branch.
    /**
     * Called with a solution. `hashedHeader` is the exact eighty bytes that
     * were hashed -- handed over rather than described, so whatever sends the
     * block can prove the bytes it is about to send are the bytes that won.
     *
     * Returns whether this job is finished with. A pool always is: the share
     * is gone and the pool decides what happens next. Alone it is not, if the
     * node refused the block -- the chain did not move, no new job is coming,
     * and the tip is still there to be won.
     */
    std::function<bool(const StratumJob&, const Bytes& extranonce2,
                       uint32_t nonce, bool isBlock,
                       const uint8_t hashedHeader[80])> onSolution;

    void SetDifficulty(double d)
    {
        uint64_t bits;
        std::memcpy(&bits, &d, sizeof(bits));
        difficultyBits.store(bits);
    }

    double GetDifficulty() const
    {
        const uint64_t bits = difficultyBits.load();
        double d;
        std::memcpy(&d, &bits, sizeof(d));
        return d > 0 ? d : 1.0;
    }
};

// ---------------------------------------------------------------------------
// Header assembly
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Worker
// ---------------------------------------------------------------------------

void WorkerLoop(int workerId, RandomXEngine& engine, SharedState& state)
{
    // Each worker owns a distinct extranonce2, which gives it a completely
    // separate coinbase and therefore a separate search space. Without this,
    // every thread would hash the same header and find the same shares.
    // A VM cannot exist before the key does, and the key arrives with the
    // first job -- which is not the first message the pool sends. The I/O
    // thread builds every VM in one pass once the key is known; workers just
    // wait for theirs. See RandomXEngine::CreateVms for why they must not
    // build their own.
    while (state.running.load() && !engine.VmsReady()) {
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    if (!state.running.load()) return;

    randomx_vm* vm = engine.Vm(size_t(workerId));
    if (!vm) {
        Fail("worker " + std::to_string(workerId) + " was not given a VM");
        state.running.store(false);
        return;
    }

    std::mt19937 rng(uint32_t(NowMs()) ^ uint32_t(workerId * 2654435761u));

    uint64_t seenEpoch = 0;
    StratumJob job;
    uint8_t   header[80];
    // Hoisted to live as long as `job` and `header` do: a solution is
    // submitted from the hashing loop below, and the block a solo miner
    // builds needs the exact extranonce these eighty bytes were built from.
    Bytes     en2;
    Target    shareTarget{};
    Target    blockTarget{};
    uint32_t  nonce = 0;
    bool      haveWork = false;

    const int kBatch = 64;                      // hashes per shared-lock hold

    while (state.running.load()) {
        const uint64_t epoch = state.jobEpoch.load();

        if (epoch != seenEpoch) {
            {
                std::lock_guard<std::mutex> lock(state.jobMutex);
                job = state.job;
            }
            seenEpoch = epoch;

            if (!job.valid) { haveWork = false; continue; }

            // extranonce2: the worker id, so no two threads collide.
            //
            // THE SHIFT COUNT CAME OFF THE WIRE AND COULD EXCEED 31.
            //
            // This read `uint32_t(workerId) >> (8 * (size - 1 - i))`, and
            // the pool chooses `size` in its mining.subscribe reply --
            // stratum.h accepts 1 to 8. At size 8 the counts are 56, 48, 40
            // and 32 on a 32-bit value, which is undefined behaviour, from
            // a number the pool picked.
            //
            // x86-64 and AArch64 mask the count by 31 and the ids stay
            // distinct, so it worked by accident everywhere we had looked.
            // A 32-bit ARM build -- which is the Android target -- yields 0
            // for every one of those shifts, so EVERY worker thread gets the
            // same all-zero extranonce2, hashes the identical header, and
            // the pool rejects the lot as duplicates.
            //
            // Writing from the low end makes the count 0, 8, 16, 24 whatever
            // the pool asks for. For size 4 and below this produces byte for
            // byte what the old line produced; above it the id sits in the
            // last four bytes rather than the first, which no pool can tell
            // apart because the field is opaque to it.
            //
            // Found in the pre-release review of v0.1.15.
            en2.assign(size_t(job.extranonce2Size), 0);
            for (int i = 0; i < job.extranonce2Size && i < 4; i++) {
                en2[size_t(job.extranonce2Size - 1 - i)] =
                    uint8_t(uint32_t(workerId) >> (8 * i));
            }
            job.extranonce2Hex = ToHex(en2);

            BuildHeader(job, en2, header);

            shareTarget = DifficultyToTarget(state.GetDifficulty());
            blockTarget = BitsToTarget(job.nbits);
            nonce       = rng();                // avoid repeating work on restart
            haveWork    = true;
        }

        if (!haveWork || state.solvedEpoch.load() == seenEpoch) {
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
            continue;
        }

        // ---- one batch, under a shared lock so a re-key can interrupt us --
        {
            RandomXEngine::HashLock lock(engine);

            WriteLE32(header + 76, nonce);
            randomx_calculate_hash_first(vm, header, 80);

            for (int i = 0; i < kBatch; i++) {
                const uint32_t hashedNonce = nonce;
                nonce++;
                WriteLE32(header + 76, nonce);

                uint8_t out[32];
                randomx_calculate_hash_next(vm, header, 80, out);
                state.hashes.fetch_add(1, std::memory_order_relaxed);

                uint8_t be[32];
                PowHashToBigEndian(out, be);

                // The block target and the share target are independent tests.
                // On a chain whose difficulty is below the pool's share
                // difficulty -- regtest, or a network just after launch -- a
                // hash can solve the block without reaching share difficulty,
                // and dropping it would throw away a real block.
                const bool isBlock = MeetsTarget(be, blockTarget);
                const bool isShare = MeetsTarget(be, shareTarget);

                if (isBlock || isShare) {
                    if (isBlock) {
                        state.blocksFound.fetch_add(1);
                        LogLine(CLR_GREEN, "BLOCK",
                                "worker " + std::to_string(workerId) +
                                " solved height " + std::to_string(job.height) +
                                "! hash " + ToHex(be, 32).substr(0, 24) + "...");
                    }

                    // The header currently holds the NEXT nonce, because the
                    // batch writes it before asking RandomX for the previous
                    // one. These are the bytes that actually produced `out`.
                    uint8_t solved[80];
                    std::memcpy(solved, header, 80);
                    WriteLE32(solved + 76, hashedNonce);

                    // Hash the block's own bytes once more, on their own,
                    // before anyone is told about them.
                    //
                    // The batch above uses RandomX's pipelined interface,
                    // where each call returns the hash of the PREVIOUS input
                    // while starting the next -- so the hash in hand and the
                    // nonce in hand are one step apart by design, and getting
                    // that pairing wrong produces a proof of work for a header
                    // that is never sent. The node then answers "high-hash",
                    // which reads as bad luck rather than as a bug.
                    //
                    // One extra hash per block found costs nothing measurable:
                    // it happens once per block, next to a network round trip.
                    if (isBlock) {
                        uint8_t again[32];
                        randomx_calculate_hash(vm, solved, 80, again);
                        if (std::memcmp(again, out, 32) != 0) {
                            uint8_t againBE[32];
                            PowHashToBigEndian(again, againBE);
                            Fail("the work does not belong to this header. The "
                                 "batch reported " + ToHex(be, 32) +
                                 " but hashing the header on its own gives " +
                                 ToHex(againBE, 32) + ". The block is dropped.");
                            state.solvedEpoch.store(0);
                            break;
                        }
                    }

                    state.submitted.fetch_add(1);
                    const bool done = state.onSolution
                                          ? state.onSolution(job, en2, hashedNonce,
                                                             isBlock, solved)
                                          : true;

                    // Once this job is solved there is nothing left in it worth
                    // finding: any further solution is for a block already
                    // submitted, and any further share is against a template
                    // the pool is about to replace. Idle until the next job --
                    // unless the block was refused, in which case the tip has
                    // not moved and giving up would idle against a block that
                    // is still there to be won.
                    // A found block always ends the batch, whatever the node
                    // said: the verification above uses RandomX's one-shot
                    // interface on this VM, which leaves the pipelined state
                    // started by hash_first behind. The next batch begins with
                    // its own hash_first, so ending here is what keeps the two
                    // interfaces from being mixed on the same VM.
                    if (isBlock) {
                        if (done) state.solvedEpoch.store(seenEpoch);
                        break;
                    }
                }

                // A new job, a sibling thread having already solved this one,
                // or a re-key waiting to get in: all of them make everything
                // after this point wasted work.
                if (state.jobEpoch.load() != seenEpoch ||
                    state.solvedEpoch.load() == seenEpoch ||
                    engine.WriterWaiting() ||
                    !state.running.load()) break;
            }
        }
    }

    // The engine owns every VM and frees them in its destructor, so that a
    // worker exiting mid-rotation cannot free a VM another thread is re-keying.
}

/**
 * Make a job current: re-key RandomX if the seed moved, build the VMs on the
 * first job, publish it, and bump the epoch the workers watch.
 *
 * EXTRACTED FROM client.onJob UNCHANGED, so both sources of work go through
 * one path. Solo mining publishes jobs too, and a second copy of this would
 * be a second place for the re-key to be forgotten -- which would make every
 * hash after a seed rotation invalid, silently, on whichever path was missed.
 *
 * Returns false when the failure is fatal and the miner should stop.
 */
/**
 * Hand a template to the workers without touching the key.
 *
 * Used when a seed change is deferred by the rekey cooldown: the template is
 * current and the key is the one already built, so the workers keep hashing
 * the chain's newest block instead of one two or three blocks behind. Shares
 * under the old key are refused by the pool, which is what the cooldown costs
 * either way; what this saves is the block that would never have been tried.
 */
void PublishUnderCurrentKey(SharedState& state, const StratumJob& job)
{
    {
        std::lock_guard<std::mutex> lock(state.jobMutex);
        state.job = job;
    }
    state.jobEpoch.fetch_add(1);
}

bool PublishJob(RandomXEngine& engine, SharedState& state, int threads,
                StratumJob incoming)
{
        // Re-key before publishing: a worker must never hash a job against the
        // previous epoch's key, which would make every share invalid.
        std::string seedErr;
        const Bytes previous = engine.CurrentSeed();
        if (previous != incoming.seed) {
            // ONE REBUILD PER COOLDOWN, AND THE LAST SEED WINS.
            //
            // Rebuilding the 2 GiB dataset takes about forty seconds, and
            // this ran it on ANY seed change with nothing in the way. A pool
            // -- or anyone on a plaintext stratum link -- could notify a new
            // seed every three seconds and the miner never hashed again:
            // measured at 339.6 H/s on a stable seed and 0 H/s for seven
            // minutes on a flap, by Martam, 13 November 2026.
            //
            // The key rotates once per RandomX epoch, 2048 blocks, about
            // three days. So a cooldown of a few minutes delays nothing that
            // is real and makes the attack cost the attacker a wait for
            // every forty seconds he takes from us -- it is the difference
            // between losing everything and losing a few per cent.
            //
            // Deferred rather than dropped: the seed is remembered and
            // applied when the cooldown expires, so a rotation that happens
            // to arrive during one is not lost, and an attacker alternating
            // keys gets ONE rebuild per cooldown rather than one per notify.
            // stratum.h refuses a seed whose announced height moves
            // backwards, which is the other half of the same attack.
            static int64_t lastRekeyMs = 0;
            static Bytes   deferred;
            const int64_t now = NowMs();
            // THE JOB IS NOT THE SEED, AND DROPPING ONE DROPPED THE OTHER.
            //
            // This returned true BEFORE publishing, so the whole incoming job
            // -- including a NEW BLOCK job -- was discarded for the rest of
            // the cooldown: state.job unchanged, jobEpoch not bumped, every
            // worker still hashing the previous template. At ~125 s a block
            // that is two or three blocks of work thrown at a template the
            // network has already left behind, and a block solved on the old
            // template was never even attempted.
            //
            // And `deferred` was only ever assigned, compared and cleared.
            // Nothing read it, no timer applied it: the comment promising it
            // "is remembered and applied when the cooldown expires" described
            // behaviour that did not exist. Recovery depended on the pool
            // happening to re-announce the same seed after the cooldown.
            //
            // Measured by Radenlingga on 2026-11-26 against this function
            // with the cooldown shortened: after expiry, with no new job, the
            // engine was still keyed to the old seed and exactly one cache
            // build had ever run.
            //
            // So: the job is published under the key we hold -- stale key,
            // current template, which is strictly better than a stale
            // template -- and the seed is remembered with its deadline. The
            // next call after the deadline applies it without waiting for the
            // pool to say it again.
            if (!previous.empty() && lastRekeyMs != 0 &&
                now - lastRekeyMs < kRekeyCooldownMs) {
                if (deferred != incoming.seed) {
                    deferred = incoming.seed;
                    Warn("a RandomX key change arrived " +
                         std::to_string((now - lastRekeyMs) / 1000) +
                         "s after the last one; the key rotates about every "
                         "three days, so this one waits " +
                         std::to_string((kRekeyCooldownMs - (now - lastRekeyMs)) / 1000) +
                         "s rather than stopping the miner");
                }
                // Publish the template anyway, under the key we are holding.
                StratumJob held = incoming;
                held.seed = previous;
                PublishUnderCurrentKey(state, held);
                return true;
            }

            // The cooldown has passed. If a seed was deferred and the job in
            // hand does not already carry it, apply the deferred one: that is
            // what "remembered and applied when the cooldown expires" has to
            // mean for it to be true.
            if (!deferred.empty() && deferred != incoming.seed) {
                Info("applying the RandomX key that arrived during the last "
                     "cooldown (" + ToHex(deferred).substr(0, 16) + "...)");
                incoming.seed = deferred;
            }
            deferred.clear();
            lastRekeyMs = now;

            if (!previous.empty()) {
                Warn("RandomX key rotated; rebuilding. Hashing pauses for a moment.");
            } else {
                Info("preparing RandomX (this takes a few seconds)...");
            }
            const int64_t t0 = NowMs();
            if (!engine.SetSeed(incoming.seed, seedErr)) {
                Fail(seedErr);
                state.running.store(false);
                return false;
            }
            Info("RandomX ready in " + std::to_string((NowMs() - t0) / 1000.0) + "s" +
                 " (key " + ToHex(incoming.seed).substr(0, 16) + "...)");
        }

        // One VM per worker, built here rather than by the workers themselves.
        if (!engine.VmsReady()) {
            std::string vmErr;
            if (!engine.CreateVms(threads, vmErr)) {
                Fail(vmErr);
                state.running.store(false);
                return false;
            }
        }

        {
            std::lock_guard<std::mutex> lock(state.jobMutex);
            state.job = incoming;
        }
        state.jobEpoch.fetch_add(1);

        char line[160];
        std::snprintf(line, sizeof(line), "job %s  height %" PRId64 "  diff %.4g%s",
                      incoming.jobId.c_str(), incoming.height, state.GetDifficulty(),
                      incoming.cleanJobs ? "  (new block)" : "");
        Job(line);
    return true;
}


// ---------------------------------------------------------------------------
// Self-test
// ---------------------------------------------------------------------------

// WHAT THE NODE'S ANSWER MEANS, AS A FUNCTION, SO IT CAN BE TESTED.
//
// This lived inside the solution lambda, where nothing could reach it. It is
// three string comparisons and it decides whether a solo miner is told his
// block was lost or told to shut down, so it is worth more than three string
// comparisons' worth of care.
//
// Every test this project runs for --solo mines on regtest, alone. A miner
// with no competitor cannot lose a race, so the entire class of "what happens
// when somebody beats you" is unreachable by every gate we have -- which is
// why v0.1.10's bug was found by a miner, v0.1.11's by another miner, and the
// fix for the second was written on 2026-10-04 and shipped to nobody with no
// test of the behaviour it changes.
//
// A regtest race is still the real proof and still needs building. This is the
// half that needs no node at all, and it would have failed on v0.1.11.
enum class SubmitOutcome { Accepted, LostRace, Refused };

SubmitOutcome ClassifySubmit(const std::string& reason)
{
    if (reason.empty()) return SubmitOutcome::Accepted;

    // The node's vocabulary for "somebody reached this height first". The
    // block is valid and stored; it is simply not on the active chain.
    //
    // `duplicate-invalid` is deliberately absent: known AND bad is a real
    // fault and must keep its alarm. It begins with "duplicate", so a prefix
    // match here would have swallowed it -- these are whole-string compares
    // for that reason and not for tidiness.
    if (reason == "duplicate" ||
        reason == "inconclusive" ||
        reason == "duplicate-inconclusive") {
        return SubmitOutcome::LostRace;
    }
    return SubmitOutcome::Refused;
}

bool SelfTest()
{
    bool ok = true;

    auto check = [&ok](const char* what, const std::string& got, const std::string& want) {
        if (got == want) {
            std::printf("  %sok%s    %s\n", CLR_GREEN, CLR_RESET, what);
        } else {
            std::printf("  %sFAIL%s  %s\n        got  %s\n        want %s\n",
                        CLR_RED, CLR_RESET, what, got.c_str(), want.c_str());
            ok = false;
        }
    };

    std::printf("\n%sSHA-256%s\n", CLR_BOLD, CLR_RESET);
    {
        uint8_t out[32];
        SHA256Once(reinterpret_cast<const uint8_t*>(""), 0, out);
        check("empty string",
              ToHex(out, 32),
              "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");

        SHA256Once(reinterpret_cast<const uint8_t*>("abc"), 3, out);
        check("\"abc\"",
              ToHex(out, 32),
              "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");

        const char* long_msg =
            "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
        SHA256Once(reinterpret_cast<const uint8_t*>(long_msg), std::strlen(long_msg), out);
        check("two-block message",
              ToHex(out, 32),
              "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");

        // The genesis block of Bitcoin, hashed the way a header is hashed.
        // If SHA256d and our byte order are right, this comes out exactly.
        Bytes hdr = ParseHexOrEmpty(
            "0100000000000000000000000000000000000000000000000000000000000000"
            "000000003ba3edfd7a7b12b27ac72c3e67768f617fc81bc3888a51323a9fb8aa"
            "4b1e5e4a29ab5f49ffff001d1dac2b7c");
        SHA256d(hdr.data(), hdr.size(), out);
        uint8_t be[32];
        PowHashToBigEndian(out, be);
        check("SHA256d of a real 80-byte header",
              ToHex(be, 32),
              "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f");
    }

    std::printf("\n%sByte order%s\n", CLR_BOLD, CLR_RESET);
    {
        // Stratum sends prevhash word-swapped. Feeding it a known display
        // hash and checking we recover the header bytes catches the single
        // most common miner bug there is.
        const std::string display =
            "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f";
        Bytes d = ParseHexOrEmpty(display);

        // What the pool computes: reverseByteOrder(display bytes).
        Bytes wire(32);
        for (int w = 0; w < 8; w++) {
            for (int b = 0; b < 4; b++) wire[size_t(w * 4 + b)] = d[size_t(w * 4 + 3 - b)];
        }

        uint8_t recovered[32];
        StratumPrevHashToHeader(wire, recovered);

        // The header wants the plain reverse of the display bytes.
        Bytes want(d.rbegin(), d.rend());
        check("stratum prevhash -> header bytes", ToHex(recovered, 32), ToHex(want));
    }

    std::printf("\n%sTargets%s\n", CLR_BOLD, CLR_RESET);
    {
        Target t1 = DifficultyToTarget(1.0);
        check("difficulty 1",
              ToHex(t1.bytes, 32),
              "00000000ffffffffffffffffffffffffffffffffffffffffffffffffffffffff");

        Target t2 = DifficultyToTarget(2.0);
        check("difficulty 2",
              ToHex(t2.bytes, 32),
              "000000007fffffffffffffffffffffffffffffffffffffffffffffffffffffff");

        Target tb = BitsToTarget(0x1d00ffff);
        check("nBits 0x1d00ffff",
              ToHex(tb.bytes, 32),
              "00000000ffff0000000000000000000000000000000000000000000000000000");

        Target tr = BitsToTarget(0x207fffff);      // regtest
        check("nBits 0x207fffff",
              ToHex(tr.bytes, 32),
              "7fffff0000000000000000000000000000000000000000000000000000000000");
    }

    std::printf("\n%sRandomX%s\n", CLR_BOLD, CLR_RESET);
    {
        randomx_flags flags = randomx_get_flags();
        randomx_cache* cache = randomx_alloc_cache(flags);
        if (!cache) {
            std::printf("  %sFAIL%s  could not allocate the cache\n", CLR_RED, CLR_RESET);
            return false;
        }

        const char* key = "test key 000";
        randomx_init_cache(cache, key, std::strlen(key));

        randomx_vm* vm = randomx_create_vm(flags, cache, nullptr);
        if (!vm) {
            randomx_release_cache(cache);
            std::printf("  %sFAIL%s  could not create a VM\n", CLR_RED, CLR_RESET);
            return false;
        }

        uint8_t out[32];
        const char* input = "This is a test";
        randomx_calculate_hash(vm, input, std::strlen(input), out);
        check("official test vector 1a",
              ToHex(out, 32),
              "639183aae1bf4c9a35884cb46b09cad9175f04efd7684e7262a0ac1c2f0b4e3f");

        const char* input2 = "Lorem ipsum dolor sit amet";
        randomx_calculate_hash(vm, input2, std::strlen(input2), out);
        check("official test vector 1b",
              ToHex(out, 32),
              "300a0adb47603dedb42228ccb2b211104f4da45af709cd7547cd049e9489c969");

        randomx_destroy_vm(vm);
        randomx_release_cache(cache);
    }

    std::printf("\n%sWhat the node's answer means%s\n", CLR_BOLD, CLR_RESET);
    {
        auto name = [](SubmitOutcome o) {
            return o == SubmitOutcome::Accepted ? "accepted"
                 : o == SubmitOutcome::LostRace ? "lost a race" : "refused";
        };
        auto says = [&](const char* what, const char* reason, SubmitOutcome want) {
            check(what, name(ClassifySubmit(reason)), name(want));
        };

        says("an empty reason is acceptance",      "",  SubmitOutcome::Accepted);

        // The three that cost a working miner its operator. Before 2026-10-04
        // each of these counted as a refusal, and one of them left the alarm
        // "that is real money; do not leave it running" repeating every thirty
        // seconds for the life of the process. Two miners were shut down on
        // that advice in one day.
        says("inconclusive is a lost race",        "inconclusive",
             SubmitOutcome::LostRace);
        says("duplicate is a lost race",           "duplicate",
             SubmitOutcome::LostRace);
        says("duplicate-inconclusive is a lost race", "duplicate-inconclusive",
             SubmitOutcome::LostRace);

        // And the ones that must still alarm. duplicate-invalid shares a
        // prefix with duplicate and means the opposite: known and bad.
        says("duplicate-invalid is a refusal",     "duplicate-invalid",
             SubmitOutcome::Refused);
        says("high-hash is a refusal",             "high-hash",
             SubmitOutcome::Refused);
        says("bad-txnmrklroot is a refusal",       "bad-txnmrklroot",
             SubmitOutcome::Refused);
        says("an unknown reason is a refusal",     "something new",
             SubmitOutcome::Refused);
    }

    // CAN THIS MACHINE VERIFY ANYBODY?
    //
    // The half of TLS that depends on the machine rather than on this code.
    // Measured on 2026-12-04: of the three published v0.1.16 miners, none
    // carried TLS at all, each for a different reason, and nothing in the
    // build or the tests said so -- the answer had to be inferred from the
    // SIZE of an archive. So the binary now answers it about itself.
    //
    // On Windows it is the only exercise the certificate-store path gets:
    // there is no /etc/ssl for OpenSSL to find, the anchors come out of the
    // system store through crypt32, and a miner that loaded none of them
    // would verify nothing while reporting a connection as encrypted.
    //
    // Nothing is connected to and nothing is sent. It costs a millisecond,
    // and it answers before somebody's first pool connection does.
    std::printf("\n%sTLS%s\n", CLR_BOLD, CLR_RESET);
    {
        if (!wam::Transport::Available()) {
            std::printf("  %s..%s    built without TLS -- stratum+ssl:// is "
                        "refused, not downgraded\n", CLR_YELLOW, CLR_RESET);
        } else {
            std::string why;
            if (wam::Transport::TrustStoreUsable(why)) {
                std::printf("  %sok%s    %s\n", CLR_GREEN, CLR_RESET,
                            wam::Transport::Describe().c_str());
                std::printf("  %sok%s    this machine has a certificate store "
                            "to verify a pool against\n", CLR_GREEN, CLR_RESET);
            } else {
                std::printf("  %sFAIL%s  %s\n", CLR_RED, CLR_RESET, why.c_str());
                ok = false;
            }
        }
    }

    std::printf("\n%s\n", ok ? "All self-tests passed." : "SELF-TEST FAILED.");
    return ok;
}

// ---------------------------------------------------------------------------
// Benchmark
// ---------------------------------------------------------------------------

int Benchmark(int threads, bool fullMem, bool largePages, int seconds)
{
    Info("benchmarking with " + std::to_string(threads) + " threads");

    RandomXEngine engine;
    std::string err;
    if (!engine.Init(threads, fullMem, largePages, err)) { Fail(err); return 1; }

    Info("mode: " + engine.Describe());

    // A fixed key, so two machines running --benchmark compare like for like.
    const std::string keyText = "WAM/benchmark";
    Bytes key(keyText.begin(), keyText.end());
    key.resize(32, 0);

    Info("preparing the dataset...");
    const int64_t t0 = NowMs();
    if (!engine.SetSeed(key, err)) { Fail(err); return 1; }
    Info("ready in " + std::to_string((NowMs() - t0) / 1000.0) + "s");

    if (!engine.CreateVms(threads, err)) { Fail(err); return 1; }

    std::atomic<uint64_t> hashes{0};
    std::atomic<bool>     run{true};
    std::vector<std::thread> pool;

    for (int i = 0; i < threads; i++) {
        pool.emplace_back([&, i]() {
            randomx_vm* vm = engine.Vm(size_t(i));
            if (!vm) { Fail("benchmark thread got no VM"); return; }

            uint8_t blob[80];
            std::memset(blob, 0, sizeof(blob));
            WriteLE32(blob, uint32_t(i));

            uint32_t nonce = 0;
            uint8_t out[32];

            WriteLE32(blob + 76, nonce);
            randomx_calculate_hash_first(vm, blob, 80);

            while (run.load(std::memory_order_relaxed)) {
                nonce++;
                WriteLE32(blob + 76, nonce);
                randomx_calculate_hash_next(vm, blob, 80, out);
                hashes.fetch_add(1, std::memory_order_relaxed);
            }
        });
    }

    const int64_t start = NowMs();
    for (int s = 1; s <= seconds; s++) {
        std::this_thread::sleep_for(std::chrono::seconds(1));
        const double elapsed = (NowMs() - start) / 1000.0;
        const double rate = elapsed > 0 ? hashes.load() / elapsed : 0;
        std::printf("\r  %s%2ds%s  %s        ", CLR_DIM, s, CLR_RESET,
                    HumanHashrate(rate).c_str());
        std::fflush(stdout);
    }
    std::printf("\n");

    run.store(false);
    for (std::thread& t : pool) t.join();

    const double elapsed = (NowMs() - start) / 1000.0;
    const double rate = hashes.load() / elapsed;
    Info("result: " + HumanHashrate(rate) + " over " +
         std::to_string(int(elapsed)) + "s (" +
         HumanHashrate(rate / threads) + " per thread)");
    return 0;
}

// ---------------------------------------------------------------------------
// Command line
// ---------------------------------------------------------------------------

struct Options {
    std::string host = "127.0.0.1";
    uint16_t    port = 3333;
    std::string user;
    std::string pass = "x";
    int         threads = 0;                 // 0 -> auto
    bool        fullMem = true;
    bool        largePages = false;
    bool        benchmark = false;
    int         benchmarkSeconds = 30;
    bool        selfTest = false;
    bool        help = false;

    // ---- the window, which is a page on this machine ---------------------
    //
    // --ui serves miner/src/webui.h on 127.0.0.1 and nowhere else. With no
    // address on the command line it waits there with nothing running until
    // somebody fills the form in and presses the button, which is what a
    // person who double-clicked an icon expects; with an address it starts
    // mining at once and the page is a window onto a run already going.
    bool        ui = false;
    uint16_t    uiPort = 8088;
    // Shown on the page and appended to the stratum user as address.worker,
    // which is the convention every pool this miner has met uses. Kept apart
    // from `user` so the page can show the two fields it asked for rather
    // than one field with a dot in it.
    std::string workerName;

    // ---- mining alone, against your own node ----------------------------
    bool        solo = false;
    bool        check = false;   // build one block, ask the node, exit
    std::string rpcHost = "127.0.0.1";
    uint16_t    rpcPort = 9554;
    std::string rpcUser;
    std::string rpcPass;
    std::string rpcCookie;
    bool        rpcPortGiven = false;   // did --rpc name a port explicitly?
    // Sending an RPC password in the clear to an address off this network is
    // refused rather than warned about: the warning scrolls away and the
    // password does not. This says the operator knows.
    bool        insecureRpc = false;
    // Set by a stratum+ssl:// or stratum+tls:// url, and only reachable on a
    // build that has TLS -- the parser refuses the scheme otherwise.
    bool        tls = false;
    std::string network = "mainnet";
    int         pollSeconds = 5;

    // Stop after this many accepted blocks. 0 means never stop, which is what
    // a person mining wants. A test wants a number: without one, proving that
    // --solo works on a platform means running it for a fixed wall-clock time
    // and guessing, which fails on a slow machine and passes on a fast one
    // whatever the code does.
    uint64_t    stopAfterBlocks = 0;
};

void PrintHelp()
{
    std::printf(
"wam-miner " "1.0.0" " -- the reference CPU miner for WAM Coin\n"
"\n"
"USAGE\n"
"    wam-miner -o <pool> -u <your WAM address>[.<worker>]\n"
"\n"
"OPTIONS\n"
"    -o, --url <host:port>   pool address; a stratum+tcp:// prefix is accepted.\n"
"                            stratum+ssl:// too, if this binary was built with\n"
"                            TLS -- the line printed below says which. A build\n"
"                            without it REFUSES stratum+ssl:// rather than\n"
"                            quietly downgrading, and prints a stunnel recipe.\n"
"    -u, --user <address>    the WAM address to be paid at, optionally\n"
"                            followed by .<worker> to label this machine\n"
"    -p, --pass <password>   pool password (most pools ignore it; default 'x')\n"
"    -t, --threads <n>       mining threads (default: every core but one)\n"
"    --ui[=port]             open the miner's page on 127.0.0.1:8088 and set\n"
"                            everything there instead of on this line. With no\n"
"                            -o and no -u it waits until you press the button.\n"
"                            Loopback only; for a rig elsewhere, forward it:\n"
"                            ssh -N -L 8088:127.0.0.1:8088 you@rig\n"
"        --light             use the 256 MiB cache instead of the 2 GiB\n"
"                            dataset. Roughly four times slower; for machines\n"
"                            with under 4 GiB of RAM.\n"
"        --large-pages       ask for huge pages (needs system configuration;\n"
"                            worth about 5%% when it works)\n"
"        --benchmark [secs]  measure hashrate without connecting to a pool\n"
"        --check             with --solo: build one block from the node's\n"
"                            current template, ask the node whether it is\n"
"                            valid, and exit. Hashes nothing. Answers\n"
"                            \"will my block be accepted\" in a second\n"
"                            instead of after hours of mining.\n"
"        --solo              mine for yourself against your own node, with\n"
"                            no pool at all. Needs -u and a running wamd.\n"
"        --rpc <host:port>   the node RPC address. Left out, the port follows\n"
"                            --network: 9554 mainnet, 19554 testnet,\n"
"                            29554 regtest.\n"
"        --rpcuser <name>    RPC credentials, as in wam.conf. Omit both and\n"
"        --rpcpassword <s>   the miner reads the node .cookie instead.\n"
"        --rpccookie <path>  where that cookie is, if not the default\n"
"        --insecure-rpc      allow --rpcuser/--rpcpassword to be sent to a\n"
"                            public address in the clear. Refused without it,\n"
"                            because the header is base64 of user:password\n"
"                            and it opens every wallet RPC on that node. A\n"
"                            node on this machine needs none of this: the\n"
"                            cookie is read from disk.\n"
"        --network <net>     mainnet (default), testnet or regtest\n"
"        --blocks <n>        exit once n blocks have been accepted. Meant for\n"
"                            testing on regtest; without it the miner runs\n"
"                            until stopped, which is what mining is.\n"
"        --self-test         verify SHA-256, byte order, targets and RandomX\n"
"                            against known vectors, then exit\n"
"        --no-colour         plain output, for logs and pipes\n"
"    -h, --help              this text\n"
"\n"
"EXAMPLES\n"
"    Mine to a pool:\n"
"        wam-miner -o stratum+tcp://pool.wamcoin.org:3333 -u wam1qexample...\n"
"\n"
"    Check the binary before trusting it with your electricity:\n"
"        wam-miner --self-test\n"
"        wam-miner --benchmark 60\n"
"\n"
"NOTES\n"
"    This miner takes no developer fee. It mines to the address you give it\n"
"    and to no other. WAM's 5%% treasury is a consensus rule paid by the\n"
"    coinbase, visible in every block, and ends at height 400,000.\n"
"\n"
"    Your address must belong to the network the pool is on: 'W...' or\n"
"    'wam1...' on mainnet. A wrong-network address means the pool refuses to\n"
"    authorize you, which is far better than being paid into a void.\n");

    // A BUILD FACT, FROM THE BUILD.
    //
    // The options text used to assert "this miner has no TLS" in every
    // copy, and the TLS build says the opposite on its second line of
    // output. A reader comparing the two has no way to know which is true
    // of the binary in their hand -- and it is the one question that
    // decides whether their shares cross the wire readable.
    //
    // Found while verifying v0.1.15: the test that was supposed to watch
    // this could not tell either, because there was nothing to read.
    std::printf("\nTHIS BUILD\n    %s\n",
                wam::Transport::Available()
                    ? ("stratum+ssl:// is available ("
                       + wam::Transport::Describe() + ")").c_str()
                    : "no TLS: stratum+ssl:// will be refused, not downgraded");
}

bool ParseOptions(int argc, char** argv, Options& opt, std::string& err)
{
    auto needsValue = [&](int& i, const char* flag) -> const char* {
        if (i + 1 >= argc) { err = std::string(flag) + " needs a value"; return nullptr; }
        return argv[++i];
    };

    for (int i = 1; i < argc; i++) {
        const std::string a = argv[i];

        if (a == "-h" || a == "--help") { opt.help = true; return true; }
        else if (a == "--self-test")    { opt.selfTest = true; }
        else if (a == "--solo")         { opt.solo = true; }
        else if (a == "--blocks") {
            const char* v = needsValue(i, "--blocks");
            if (!v) return false;
            const long long n = std::atoll(v);
            if (n <= 0) { err = "--blocks needs a positive number"; return false; }
            opt.stopAfterBlocks = (uint64_t)n;
        }
        else if (a == "--check")        { opt.solo = true; opt.check = true; }
        else if (a == "--rpc") {
            const char* v = needsValue(i, "--rpc");
            if (!v) return false;
            const std::string url = v;
            const size_t colon = url.rfind(':');
            if (colon == std::string::npos) { err = "--rpc must be host:port"; return false; }
            opt.rpcHost = url.substr(0, colon);
            const int port = std::atoi(url.c_str() + colon + 1);
            if (port <= 0 || port > 65535) { err = "--rpc has a bad port"; return false; }
            opt.rpcPort = uint16_t(port);
            opt.rpcPortGiven = true;
        }
        else if (a == "--rpcuser")     { const char* v = needsValue(i, "--rpcuser");     if (!v) return false; opt.rpcUser = v; }
        else if (a == "--rpcpassword") { const char* v = needsValue(i, "--rpcpassword"); if (!v) return false; opt.rpcPass = v; }
        else if (a == "--rpccookie")   { const char* v = needsValue(i, "--rpccookie");   if (!v) return false; opt.rpcCookie = v; }
        else if (a == "--insecure-rpc") { opt.insecureRpc = true; }
        else if (a == "--network") {
            const char* v = needsValue(i, "--network");
            if (!v) return false;
            opt.network = v;
            if (opt.network != "mainnet" && opt.network != "testnet" &&
                opt.network != "regtest") {
                err = "--network must be mainnet, testnet or regtest";
                return false;
            }
        }
        else if (a == "--light")        { opt.fullMem = false; }
        else if (a == "--large-pages")  { opt.largePages = true; }
        else if (a == "--no-colour" || a == "--no-color") { g_colour = false; }
        else if (a == "--benchmark") {
            opt.benchmark = true;
            if (i + 1 < argc && argv[i + 1][0] != '-') {
                opt.benchmarkSeconds = std::atoi(argv[++i]);
                if (opt.benchmarkSeconds < 1) opt.benchmarkSeconds = 30;
            }
        }
        else if (a == "-o" || a == "--url") {
            const char* v = needsValue(i, "--url");
            if (!v) return false;

            std::string url = v;
            const size_t scheme = url.find("://");
            if (scheme != std::string::npos) {
                // A SCHEME THAT PROMISES TLS IS NOT A SCHEME TO DISCARD.
                //
                // This stripped whatever was in front of :// and connected in
                // cleartext, so `-o stratum+ssl://pool.wamcoin.org:3336` --
                // the pool's real TLS port, the thing a careful operator
                // types -- opened a plaintext socket to it. The connection
                // then fails somewhere unhelpful, and if it had not failed it
                // would have been a silent downgrade.
                std::string proto;
                for (size_t k = 0; k < scheme; ++k) {
                    proto += (char)std::tolower((unsigned char)url[k]);
                }
                if (proto.find("ssl") != std::string::npos ||
                    proto.find("tls") != std::string::npos ||
                    proto == "https") {
                    // WHEN THIS BUILD HAS TLS, HONOUR IT. WHEN IT DOES NOT,
                    // REFUSE RATHER THAN DOWNGRADE.
                    //
                    // The second half is the older fix and is still the
                    // important one: a scheme asking for encryption used to
                    // be stripped and the socket opened in cleartext, so the
                    // operator who typed the pool's TLS port got the worst
                    // outcome of the two. See plaintext.h.
                    if (!wam::Transport::Available()) {
                        err = "this build has no TLS, so " + proto + ":// "
                              "cannot be honoured and will not be silently "
                              "downgraded.\n"
                              "        Build it where libssl is installed -- "
                              "miner/build.sh links it when the headers\n"
                              "        are there, and says which it did -- or "
                              "terminate TLS beside the miner:\n"
                              "          stunnel3 -c -d 127.0.0.1:3333 -r "
                              "pool.wamcoin.org:3336\n"
                              "          wam-miner -o "
                              "stratum+tcp://127.0.0.1:3333 -u <your address>";
                        return false;
                    }
                    opt.tls = true;
                }
                url = url.substr(scheme + 3);
            }

            const size_t colon = url.rfind(':');
            if (colon == std::string::npos) {
                err = "--url must be host:port";
                return false;
            }
            opt.host = url.substr(0, colon);
            const int port = std::atoi(url.c_str() + colon + 1);
            if (port <= 0 || port > 65535) { err = "--url has a bad port"; return false; }
            opt.port = uint16_t(port);
        }
        else if (a == "-u" || a == "--user") {
            const char* v = needsValue(i, "--user"); if (!v) return false;
            opt.user = v;
        }
        else if (a == "-p" || a == "--pass") {
            const char* v = needsValue(i, "--pass"); if (!v) return false;
            opt.pass = v;
        }
        else if (a == "-t" || a == "--threads") {
            const char* v = needsValue(i, "--threads"); if (!v) return false;
            opt.threads = std::atoi(v);
            if (opt.threads < 1) { err = "--threads must be at least 1"; return false; }
        }
        // --ui, or --ui=PORT. The port is optional because almost nobody
        // wants to choose one, and attached with '=' rather than taken as the
        // next argument so that `--ui -o pool:3333` does not silently eat the
        // flag after it and then fail on a port that is not a number.
        else if (a == "--ui" || a.rfind("--ui=", 0) == 0) {
            opt.ui = true;
            if (a.size() > 5) {
                const long p = std::strtol(a.c_str() + 5, nullptr, 10);
                if (p < 1 || p > 65535) {
                    err = "--ui wants a port between 1 and 65535, or nothing at "
                          "all for " + std::to_string(opt.uiPort);
                    return false;
                }
                opt.uiPort = uint16_t(p);
            }
        }
        else {
            err = "unknown option '" + a + "' (try --help)";
            return false;
        }
    }

    // The RPC port follows the network unless it was named.
    //
    // It defaulted to 9554 whatever --network said, so `--solo --network
    // testnet` reached for the mainnet port and failed with "could not
    // connect" -- which reads as "your node is not running" to somebody whose
    // node is running perfectly, on the other port. Every other tool in this
    // project derives the port from the chain; the miner did not, and it is
    // the tool most likely to be used by somebody who has never seen an RPC
    // port before.
    if (!opt.rpcPortGiven) {
        if (opt.network == "testnet")      opt.rpcPort = 19554;
        else if (opt.network == "regtest") opt.rpcPort = 29554;
        else                               opt.rpcPort = 9554;
    }
    return true;
}

// ---------------------------------------------------------------------------

std::atomic<bool>* g_running = nullptr;

// Ctrl-C has to mean two different things once --ui exists. It still stops
// the session, as it always did -- but under --ui so does the page's Stop
// button, and after that the process stays up serving the page. The two are
// indistinguishable from inside the session: both end with running false. So
// the signal sets this as well, and only this means leave the program.
std::atomic<bool> g_quit{false};

void OnSignal(int)
{
    g_quit.store(true);
    if (g_running) g_running->store(false);
}

// ---------------------------------------------------------------------------
// Mining alone
// ---------------------------------------------------------------------------

/**
 * The pool's place, taken by a node.
 *
 * Everything below the job is unchanged: the same workers, the same VMs, the
 * same eighty bytes. What differs is only that work comes from
 * getblocktemplate instead of mining.notify, and that a solution becomes a
 * block instead of a share.
 *
 * There is no share difficulty here. A share is a pool's accounting device --
 * proof you were working, so it can pay you a fraction. Alone there is
 * nobody to prove anything to, so the only hash worth anything is one that
 * meets the block target, and the difficulty shown is the chain's own.
 */
int RunSolo(const Options& opt, RandomXEngine& engine, SharedState& state, int cores)
{
    Info("solo     no pool; building blocks against " + opt.rpcHost + ":" +
         std::to_string(opt.rpcPort));
    Info("address  " + opt.user);
    Info("network  " + opt.network);
    Info("threads  " + std::to_string(opt.threads) + " of " + std::to_string(cores) + " cores");
    Info("randomx  " + engine.Describe());

    // No credentials given means "you are on the same machine as the node",
    // which is the ordinary case and should not need to be spelled out.
    std::string cookie = opt.rpcCookie;
    if (opt.rpcUser.empty() && cookie.empty()) {
        cookie = DefaultCookiePath(opt.network);
        if (!cookie.empty()) Info("auth     cookie   " + cookie);
    }

    RpcClient   rpc(opt.rpcHost, opt.rpcPort, opt.rpcUser, opt.rpcPass, cookie,
                    opt.network);
    SoloSession solo(rpc, opt.user, NetParamsFor(opt.network), "/wam-miner/");

    // Fail before hashing, not after. A wrong address, an unreachable node or
    // a daemon with no devfee field are all things a miner should be told
    // immediately rather than after an hour of work that cannot be paid.
    {
        std::string error;
        if (!solo.Refresh(error)) {
            Fail(error);
            return 1;
        }
        Info("node     height " + std::to_string(solo.Current().job.height - 1) +
             ", building " + std::to_string(solo.Current().job.height));
    }

    if (opt.check) {
        const SoloTemplate& t = solo.Current();
        Info("check    building block " + std::to_string(t.job.height) + " with " +
             std::to_string(t.job.txs->size()) + " transaction(s) from the mempool");
        try {
            const std::string reason = solo.Propose();
            if (!reason.empty()) {
                Fail("the node refused the block: " + reason);
                return 1;
            }
        } catch (const std::exception& e) {
            Fail(std::string("the check could not be made: ") + e.what());
            return 1;
        }
        Good("the node accepts this block. Everything except the proof of work "
             "is correct: the coinbase, the treasury output, the witness "
             "commitment, the merkle root and the transactions.");
        Info("nothing was mined and nothing was submitted.");
        return 0;
    }

    // No share difficulty, because there are no shares.
    //
    // A share is a pool's accounting device: proof you were working, so it
    // can pay you a fraction of what it earns. Alone there is nobody to prove
    // anything to. The workers still compute a share target from this number
    // and still report "shares" they beat, and those are ignored below --
    // setting it absurdly high would only make the miner look idle. It is set
    // to the chain's own difficulty so the line the miner prints means
    // something to the person reading it.
    state.SetDifficulty(ChainDifficulty(solo.Current().job.nbits));

    state.onSolution = [&solo, &state](const StratumJob& job, const Bytes& en2,
                                       uint32_t nonce, bool isBlock,
                                       const uint8_t hashedHeader[80]) -> bool {
        if (!isBlock) return false;    // nothing else is worth sending anywhere
        try {
            std::string hex;
            const std::string reason =
                solo.Submit(job, en2, nonce, hashedHeader, &hex);
            if (reason.empty()) {
                state.accepted.fetch_add(1);
                Good("block " + std::to_string(job.height) + " ACCEPTED by the node");
                return true;
            }

            // ClassifySubmit is above SelfTest, where --self-test reaches it.
            if (ClassifySubmit(reason) == SubmitOutcome::LostRace) {
                state.stale.fetch_add(1);
                Info("block " + std::to_string(job.height) +
                     " lost the race (" + reason + ") -- another miner reached "
                     "this height first. Nothing is wrong; keep mining.");
                // true, not false. False means "the tip has not moved, the
                // block is still there to be won" -- which is right for a
                // node that refused us for its own reasons, and wrong here:
                // somebody else's block holds this height now, so every
                // further solution for this job is a side branch nobody will
                // ever build on. Idle until the next template instead, which
                // arrives within one poll.
                return true;
            }

            state.rejected.fetch_add(1);
            Fail("the node rejected block " + std::to_string(job.height) +
                 ": " + reason);

            // Keep what was sent. A rejected block is work already paid for in
            // electricity and thrown away, and the reason the node gives is
            // three words long; the bytes are the only other evidence there
            // is, and they cannot be reconstructed afterwards.
            //
            // The reason is the node's own words and goes into a filename, so
            // anything that is not plainly a name is replaced rather than
            // trusted.
            std::string tag;
            for (char c : reason) {
                tag += (std::isalnum((unsigned char)c) || c == '-') ? c : '-';
            }
            const std::string path = "wam-miner-rejected-" +
                                     std::to_string(job.height) + "-" + tag + ".hex";
            std::ofstream f(path, std::ios::binary);
            if (f) {
                f << hex << "\n";
                LogLine(CLR_DIM, "miner", "the block as sent is in " + path);
            }
        } catch (const std::exception& e) {
            // NOT `rejected`: the node never saw this one. And the evidence is
            // written here too -- this is the branch where there is no block
            // hex to keep, so what is kept is everything needed to rebuild it
            // by hand: the job, the height, the extranonce2, the nonce and the
            // exact eighty bytes that were hashed.
            state.lost.fetch_add(1);
            Fail(std::string("block ") + std::to_string(job.height) +
                 " was NOT sent: " + e.what());

            const std::string path = "wam-miner-lost-" +
                                     std::to_string(job.height) + "-" +
                                     job.jobId + ".txt";
            std::ofstream f(path, std::ios::binary);
            if (f) {
                f << "height "      << job.height   << "\n"
                  << "job "         << job.jobId    << "\n"
                  << "extranonce2 " << ToHex(en2)   << "\n"
                  << "nonce "       << nonce        << "\n"
                  << "header "
                  << (hashedHeader ? ToHex(hashedHeader, 80) : std::string())
                  << "\n"
                  << "reason "      << e.what()     << "\n";
                LogLine(CLR_DIM, "miner",
                        "what was solved is in " + path +
                        " -- keep it, it is a block nobody can rebuild later");
            }
        }
        return false;              // the tip did not move; keep working on it
    };

    if (!PublishJob(engine, state, opt.threads, solo.Current().job)) return 1;

    std::vector<std::thread> workers;
    workers.reserve(size_t(opt.threads));
    for (int i = 0; i < opt.threads; i++) {
        workers.emplace_back(WorkerLoop, i, std::ref(engine), std::ref(state));
    }

    int64_t nextPoll  = NowMs() + opt.pollSeconds * 1000;
    int64_t nextStats = NowMs() + 30000;
    uint64_t lastHashes = 0;
    int64_t  lastStatsAt = NowMs();
    int      alarms = 0;        // how many times the missing-block alarm has fired

    while (state.running.load()) {
        const int64_t now = NowMs();

        if (now >= nextPoll) {
            nextPoll = now + opt.pollSeconds * 1000;
            std::string error;
            if (!solo.Refresh(error)) {
                // A node that stops answering is not a reason to stop hashing
                // on the job in hand: it may be restarting, and the work
                // already done is still good for this height.
                Warn("the node did not answer: " + error);
            } else if (solo.WasNew()) {
                if (!PublishJob(engine, state, opt.threads, solo.Current().job)) break;
                state.SetDifficulty(ChainDifficulty(solo.Current().job.nbits));
            }
        }

        if (now >= nextStats) {
            const uint64_t hashes = state.hashes.load();
            const double seconds  = double(now - lastStatsAt) / 1000.0;
            const double rate     = seconds > 0 ? double(hashes - lastHashes) / seconds : 0;
            lastHashes  = hashes;
            lastStatsAt = now;
            nextStats   = now + 30000;

            // FOUND AND ACCEPTED MUST BE READ TOGETHER, AND A GAP MUST SHOUT.
            //
            // This line printed "blocks found 1 accepted 0" once every thirty
            // seconds while a man's block sat unsent, and nothing about it
            // looked like an emergency. A block found and not accepted is the
            // most expensive thing this program can produce, so when the two
            // disagree the line says so in as many words.
            const uint64_t found = state.blocksFound.load();
            const uint64_t acc   = state.accepted.load();
            const uint64_t lst   = state.lost.load();
            const uint64_t rej   = state.rejected.load();
            const uint64_t stl   = state.stale.load();

            char line[400];
            if (stl > 0) {
                // Shown only once there is one, so an ordinary run keeps the
                // line it has always had.
                std::snprintf(line, sizeof(line),
                              "%.0f H/s  height %" PRId64 "  blocks found %llu  "
                              "accepted %llu  (%llu lost a race)",
                              rate, solo.Current().job.height,
                              (unsigned long long)found, (unsigned long long)acc,
                              (unsigned long long)stl);
            } else {
                std::snprintf(line, sizeof(line),
                              "%.0f H/s  height %" PRId64 "  blocks found %llu  accepted %llu",
                              rate, solo.Current().job.height,
                              (unsigned long long)found, (unsigned long long)acc);
            }
            Info(line);

            // THE ALARM SHOUTS UNTIL IT IS HEARD, THEN STOPS SHOUTING.
            //
            // It used to fire every thirty seconds for the life of the
            // process, at full volume, ending with "do not leave it running".
            // Two things were wrong with that and both cost blocks.
            //
            // The advice was wrong. Stopping the miner does not recover a
            // block that was already missed, and it guarantees missing every
            // block that would have come after. What the operator must do is
            // keep the evidence file, which is written at the moment of the
            // failure and is the only thing that cannot be reconstructed.
            //
            // And repetition at full volume is not emphasis. After the first
            // few it carries no new information, and a line that screams
            // forever gets obeyed or ignored -- both wrong. On 2026-10-03 a
            // solo miner read it and shut down a miner that was working.
            //
            // `stale` is excluded entirely: a lost race is not a missing
            // block and never belonged in this sum.
            const uint64_t missing = (found > acc + stl) ? found - acc - stl : 0;
            if (missing > 0) {
                char warn[400];
                std::snprintf(warn, sizeof(warn),
                              "%llu block(s) found have NOT been accepted: "
                              "%llu not sent, %llu refused by the node. "
                              "That is real money. Keep the wam-miner-lost-* "
                              "and wam-miner-rejected-* files beside this "
                              "program -- they cannot be rebuilt later.",
                              (unsigned long long)missing,
                              (unsigned long long)lst,
                              (unsigned long long)rej);
                // Loud while it is news, then carried quietly on the status
                // line above, which already shows found and accepted.
                if (alarms < 5) { Warn(warn); alarms++; }
                else if (alarms == 5) {
                    Warn(warn);
                    Warn("this will not be repeated; the counts above carry it "
                         "from here. Do not stop the miner over it.");
                    alarms++;
                }
            }
        }

        // --blocks: stop once the node has accepted that many. `accepted` and
        // not `blocksFound`, because a block the node rejected proves the
        // opposite of what this is asked to prove.
        if (opt.stopAfterBlocks && state.accepted.load() >= opt.stopAfterBlocks) {
            Info("reached --blocks " + std::to_string(opt.stopAfterBlocks) +
                 "; stopping");
            break;
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(200));
    }

    state.running.store(false);
    for (std::thread& t : workers) if (t.joinable()) t.join();

    // A run asked for n blocks and given fewer has failed, and must say so
    // with an exit code -- a test that reads the log for a phrase is a test
    // that passes when the phrase changes.
    if (opt.stopAfterBlocks && state.accepted.load() < opt.stopAfterBlocks) {
        Fail("stopped with " + std::to_string(state.accepted.load()) +
             " accepted block(s), asked for " +
             std::to_string(opt.stopAfterBlocks));
        return 1;
    }

    // A RUN THAT LOST A BLOCK HAS FAILED, EVEN IF IT ALSO SUCCEEDED.
    //
    // Without this, a gate that asks for two blocks and gets two accepted and
    // one lost exits 0, and the lost one is a line in a log nobody reads. The
    // defect that took a real block on 2026-09-26 would have passed such a
    // gate on any run lucky enough to also land two.
    if (state.lost.load() > 0) {
        Fail(std::to_string(state.lost.load()) +
             " solved block(s) were never sent to the node. Each one is a "
             "block this machine earned and did not get.");
        return 1;
    }
    return 0;
}

// Defined below Run, because a reader meets the command line before the
// mining; declared here, because C++ reads in the other order.
int RunSession(Options opt, int cores, std::string err, WebUi* ui);
int RunWithUi(Options opt, int cores, std::string err);

int Run(int argc, char** argv)
{
    // Before the first line is printed, and before --no-colour is read, so
    // that the flag can still turn colour off but a console that cannot show
    // it never gets the chance to print escape bytes as text.
    if (!EnableAnsiColour()) g_colour = false;

    Options opt;
    std::string err;

    if (!ParseOptions(argc, argv, opt, err)) {
        std::fprintf(stderr, "error: %s\n", err.c_str());
        return 2;
    }
    if (opt.help) { PrintHelp(); return 0; }

    std::printf("%s wam-miner 1.0.0 -- RandomX CPU miner for WAM Coin%s\n\n",
                CLR_BOLD, CLR_RESET);

    if (opt.selfTest) return SelfTest() ? 0 : 1;

    const unsigned cores = std::max(1u, std::thread::hardware_concurrency());
    if (opt.threads == 0) {
        // Leave one core free so the machine stays usable; a miner that makes
        // a desktop unresponsive gets uninstalled.
        opt.threads = int(cores > 2 ? cores - 1 : 1);
    }

    if (opt.benchmark) {
        return Benchmark(opt.threads, opt.fullMem, opt.largePages, opt.benchmarkSeconds);
    }

    // --ui is the one case where having no address is not an error: it is
    // the reason the page exists. The check still happens -- in
    // ApplyUiConfig, when the button is pressed -- and the answer goes to
    // the page rather than to a terminal the person may not be looking at.
    if (opt.user.empty() && !opt.ui) {
        std::fprintf(stderr,
            "error: no payout address.\n"
            "       Pass -u <your WAM address>, or --ui to type it into the\n"
            "       miner's own page. Without it the pool has no way to pay\n"
            "       you, and will refuse the connection.\n");
        return 2;
    }

    // ---- what is about to cross the wire in the clear ---------------------
    //
    // See ClassifyHost. A password is refused and a template is warned about,
    // and the difference is what each costs when it goes wrong: a warning
    // scrolls past, and a password does not come back.
    if (opt.solo) {
        const wam::HostKind where = wam::ClassifyHost(opt.rpcHost);
        // THE COOKIE IS A CREDENTIAL TOO, AND IT WAS THE ONE NOT GUARDED.
        //
        // This read `!rpcPass.empty() || !rpcUser.empty()`, and a cookie is
        // neither. But RunSolo loads the node's cookie file PRECISELY when
        // rpcUser is empty, and RpcClient::Credentials then puts
        // `__cookie__:<secret>` into the same Authorization: Basic header,
        // for whatever host --rpc names. So the guard refused the explicit
        // password to a public address and waved the cookie through -- and
        // the cookie opens the same RPC surface, wallet calls included, on
        // the node running on THIS machine.
        //
        // `wam-miner --solo --rpc 203.0.113.9:9554 -u <addr>` was enough. No
        // attacker setup, no warning, base64 over plain HTTP.
        //
        // A remote node's cookie cannot be on this disk in any case, so a
        // cookie read here and sent there is always wrong.
        //
        // Found in the pre-release review of v0.1.15.
        const bool sendsCookie =
            opt.rpcUser.empty() &&
            (!opt.rpcCookie.empty() || !wam::DefaultCookiePath(opt.network).empty());
        const bool sendsPassword =
            !opt.rpcPass.empty() || !opt.rpcUser.empty() || sendsCookie;
        if (sendsPassword && where == wam::HostKind::Public && !opt.insecureRpc) {
            std::fprintf(stderr,
                "error: --rpcuser/--rpcpassword would be sent to %s in the "
                "clear.\n"
                "       The node's RPC offers no TLS at all -- Bitcoin Core "
                "removed it and\n"
                "       WAM did not add it -- so the Authorization header is "
                "base64\n"
                "       of user:password -- readable by anyone on the path, and "
                "it opens\n"
                "       the node's whole RPC surface, wallet RPCs included.\n"
                "\n"
                "       Mine against a node on this machine (the default, and "
                "it uses the\n"
                "       cookie file, so no password crosses anything):\n"
                "         wam-miner --solo -u <your address>\n"
                "\n"
                "       Or forward the port over ssh and keep talking to "
                "localhost:\n"
                "         ssh -N -L 9554:127.0.0.1:9554 you@%s\n"
                "         wam-miner --solo --rpc 127.0.0.1:9554 -u <your "
                "address>\n"
                "\n"
                "       --insecure-rpc overrides this if you have decided the "
                "path is\n"
                "       yours. Nothing else about the request changes.\n",
                opt.rpcHost.c_str(), opt.rpcHost.c_str());
            return 2;
        }
        if (sendsPassword && where == wam::HostKind::Private) {
            Warn("the RPC password goes to " + opt.rpcHost + " unencrypted; "
                 "anyone on that network can read it and use it");
        }
        if (sendsPassword && where == wam::HostKind::Public && opt.insecureRpc) {
            Warn("--insecure-rpc: the RPC password goes to " + opt.rpcHost +
                 " in base64 over plain HTTP, across a public network");
        }
    } else {
        const wam::HostKind where = wam::ClassifyHost(opt.host);
        if (opt.tls) {
            Info("stratum over TLS (" + wam::Transport::Describe() + "); the "
                 "pool's certificate is verified against this machine's trust "
                 "store and its name");
        } else if (where != wam::HostKind::Loopback) {
            Warn("this connection is plaintext stratum. Anyone on the path can "
                 "replace the");
            Warn("  block template, and then your hashrate pays their address "
                 "while every");
            Warn("  share still reports as accepted.");
            // THE ADVICE HAS TO MATCH THE BINARY GIVING IT.
            //
            // This line told every miner to go and install stunnel, and
            // ended "native TLS in the miner is open work" -- which was true
            // of the published binaries right up to the release that carries
            // this. A build that speaks TLS and still prints the stunnel
            // recipe is telling somebody to work around a feature they
            // already have.
            //
            // And it has to match the pool it is given for: see TlsAddress.
            const std::string known = wam::TlsAddress(opt.host);
            const std::string use = known.empty()
                ? "stratum+ssl://" + opt.host + ":<port>" : known;
            if (wam::Transport::Available()) {
                Warn("  This build speaks TLS, so use");
                Warn("    -o " + use);
            } else {
                Warn("  This build has no TLS. Terminate it beside the miner "
                     "(stunnel or socat)");
                Warn("  and point -o at 127.0.0.1. miner/README.md has the two "
                     "commands, for");
                Warn("    " + use);
            }
            if (known.empty()) {
                Warn("  with the port the pool's own page names for TLS, if it "
                     "has one.");
            }
        }
    }

    // -----------------------------------------------------------------------

    if (opt.ui) return RunWithUi(opt, cores, err);
    return RunSession(opt, cores, err, nullptr);
}

// ===========================================================================
//  One mining session: the engine, the workers, and the I/O loop.
// ===========================================================================
//
//  Split out of Run on 9 December 2026 so that there can be more than one of
//  them in a process. Everything above this line happens once -- the command
//  line is read once -- and everything below it happens per run, which is
//  what the page's Stop and Start needed: Stop is this function returning,
//  Start is it being called again with different settings, and the page goes
//  on being served across both because the server outlives the session.
//
//  opt is taken BY VALUE. The page writes into it between sessions, and
//  --check mutates fullMem a few lines down; neither may reach back into the
//  caller's copy, or a run started from the page would quietly inherit the
//  last one's settings.
int RunSession(Options opt, int cores, std::string err, WebUi* ui)
{
    SharedState state;
    state.SetDifficulty(1.0);
    g_running = &state.running;
    std::signal(SIGINT,  OnSignal);
    std::signal(SIGTERM, OnSignal);
    SockStartup();      // and SIGPIPE is ignored from here on; see platform.h

    // --check never hashes, so it must not spend a minute and two gigabytes
    // preparing to. It is meant to answer in about a second.
    if (opt.check) opt.fullMem = false;

    RandomXEngine engine;
    if (!engine.Init(opt.threads, opt.fullMem, opt.largePages, err)) {
        Fail(err);
        return 1;
    }

    if (opt.solo) {
        return RunSolo(opt, engine, state, cores);
    }

    Info("pool     " + opt.host + ":" + std::to_string(opt.port));
    Info("address  " + opt.user);
    Info("threads  " + std::to_string(opt.threads) + " of " + std::to_string(cores) + " cores");
    Info("randomx  " + engine.Describe());

    StratumClient client(opt.host, opt.port, opt.user, opt.pass, opt.tls);

    // ---- the page, if there is one ---------------------------------------
    //
    // Attached here rather than where it was opened, because only now do the
    // numbers it reports exist. The rate is the one the stats line uses --
    // hashes over the interval since it was last asked -- so the figure on
    // the page and the figure in the terminal are the same measurement and
    // cannot disagree. Asked every two seconds by the page, which is a short
    // enough window to move when the miner does.
    uint64_t uiLastHashes = 0;
    int64_t  uiLastAt     = NowMs();
    double   uiRate       = 0.0;
    if (ui) {
        ui->onStatus = [&] {
            UiStatus s;
            const int64_t  at  = NowMs();
            const uint64_t now = state.hashes.load();
            const double   win = (at - uiLastAt) / 1000.0;
            if (win >= 0.5) {
                uiRate = double(now - uiLastHashes) / win;
                uiLastHashes = now;
                uiLastAt = at;
            }
            s.running    = state.running.load();
            s.hashrate   = s.running ? uiRate : 0.0;
            s.accepted   = state.accepted.load();
            s.rejected   = state.rejected.load();
            s.connected  = state.connected.load();
            s.tls        = opt.tls;
            s.threads    = opt.threads;
            s.maxThreads = cores;
            // The stratum user is address.worker; the page asked for two
            // fields and must get two back, or every refresh would paste the
            // worker name onto the end of the address box.
            s.address    = opt.workerName.empty()
                           ? opt.user
                           : opt.user.substr(0, opt.user.size() - opt.workerName.size() - 1);
            s.poolUrl    = std::string(opt.tls ? "stratum+ssl://" : "stratum+tcp://")
                           + opt.host + ":" + std::to_string(opt.port);
            s.worker     = opt.workerName;
            s.log        = LogTail();
            return s;
        };
        // Stop is this function returning. The workers see running go false
        // on their next check, the I/O loop leaves, and RunWithUi is waiting
        // to serve the page again -- so the window does not close when the
        // mining does, which is the whole difference between a page and a
        // process that exits.
        ui->onStop = [&] { state.running.store(false); };
        // And no onStart while a session is running: the page's button says
        // Stop, and a start that arrived anyway would be answered by the
        // sentence below rather than silently starting a second miner.
        ui->onStart = [](const UiConfig&, std::string& why) {
            why = "this miner is already running; stop it first";
            return false;
        };
    }

    // The pool path: a solution is a share, named by the job it belongs to.
    state.onSolution = [&client](const StratumJob& job, const Bytes&,
                                 uint32_t nonce, bool,
                                 const uint8_t[80]) -> bool {
        client.QueueSubmit(job.jobId, job.extranonce2Hex,
                           ToHexBE32(job.ntime), ToHexBE32(nonce));
        return true;               // the pool decides what happens next
    };

    client.onLog   = [](const std::string& m) { Info(m); };
    client.onError = [](const std::string& m) { Fail(m); };

    client.onDifficulty = [&state](double d) {
        state.SetDifficulty(d);
        Info("difficulty set to " + std::to_string(d));
        // Re-snapshot so workers pick up the new share target immediately.
        state.jobEpoch.fetch_add(1);
    };

    client.onSubmitResult = [&state](bool accepted, const std::string& reason) {
        if (accepted) {
            state.accepted.fetch_add(1);
            Good("share accepted (" + std::to_string(state.accepted.load()) + " total)");
        } else {
            state.rejected.fetch_add(1);
            Warn("share rejected: " + reason);
        }
    };

    // A shutdown must land inside the line drain too, not only between
    // polls -- see the note in stratum.h's Poll().
    client.StopOn(state.running);

    client.onJob = [&](const StratumJob& incoming) {
        if (!PublishJob(engine, state, opt.threads, incoming)) state.running.store(false);
    };

    // ---- workers ----------------------------------------------------------
    std::vector<std::thread> workers;
    workers.reserve(size_t(opt.threads));
    for (int i = 0; i < opt.threads; i++) {
        workers.emplace_back(WorkerLoop, i, std::ref(engine), std::ref(state));
    }

    // ---- I/O loop ---------------------------------------------------------
    int64_t nextStats  = NowMs() + 30000;
    uint64_t lastHashes = 0;
    int64_t  lastStatsAt = NowMs();

    int lastRefusals = 0;

    // See ReconnectBackoff in stratum.h for what this used to get wrong and
    // why the rule lives there rather than here.
    ReconnectBackoff backoff;
    int64_t sessionStart = 0;       // 0 = no session has been up

    // The page is served through every wait. A miner retrying a pool is
    // exactly when somebody reaches for Stop, and a button that does nothing
    // for the next minute is a button that is pressed again.
    const auto serveThrough = [&](int64_t ms) {
        for (int64_t slept = 0; slept < ms && state.running.load(); slept += 200) {
            std::this_thread::sleep_for(std::chrono::milliseconds(200));
            if (ui) ui->Poll();
        }
    };

    while (state.running.load()) {
        if (!client.IsConnected()) {
            // A SESSION THAT ENDED IS THE EVIDENCE, NOT A SOCKET THAT OPENED.
            //
            // Nothing used to happen here at all: a pool that accepted the
            // connection and closed it was dialled again immediately, for
            // ever, because the successful connect had already reset the
            // delay to one second. A pool does that when it is restarting,
            // when it is saturated, and when it has BANNED the address --
            // which the pool in this repository does by closing the socket
            // after accepting it.
            if (sessionStart != 0) {
                const int64_t lasted = NowMs() - sessionStart;
                sessionStart = 0;
                backoff.SessionEnded(lasted);
                if (!backoff.Immediate()) {
                    Info("the pool closed the connection after "
                         + std::to_string(lasted / 1000) + "s; retrying in "
                         + std::to_string(backoff.Delay() / 1000) + "s");
                    serveThrough(backoff.Delay());
                    continue;
                }
            }

            std::string connectError;
            if (client.Connect(connectError)) {
                // A connect that succeeds and is then refused at
                // mining.authorize is not a success. Until 2026-09-14 this
                // branch reset the backoff, so a miner with a mistyped
                // address reconnected as fast as TCP allowed, for ever --
                // found by the operator of a 500-miner pool who rehearsed
                // against us and had to throttle his own clients.
                if (client.AuthRefusals() > lastRefusals) {
                    lastRefusals = client.AuthRefusals();
                    backoff.AuthRefused();
                    Info("the pool refused the address; retrying in "
                         + std::to_string(backoff.Delay() / 1000) + "s");
                    serveThrough(backoff.Delay());
                    continue;
                }
                Info("connected");
                // The delay is NOT reset here. Being accepted proves nothing;
                // see the note above and ReconnectBackoff.
                sessionStart = NowMs();
            } else {
                backoff.ConnectFailed();
                Fail(connectError);
                Info("retrying in " + std::to_string(backoff.Delay() / 1000) + "s");
                serveThrough(backoff.Delay());
                continue;
            }
        }

        client.Poll();
        if (ui) ui->Poll();

        if (NowMs() >= nextStats) {
            const uint64_t now = state.hashes.load();
            const double window = (NowMs() - lastStatsAt) / 1000.0;
            const double rate = window > 0 ? double(now - lastHashes) / window : 0;

            char line[256];
            std::snprintf(line, sizeof(line),
                          "%s   accepted %" PRIu64 "  rejected %" PRIu64
                          "  blocks %" PRIu64 "  total %" PRIu64 " hashes",
                          HumanHashrate(rate).c_str(),
                          state.accepted.load(), state.rejected.load(),
                          state.blocksFound.load(), now);
            LogLine(CLR_DIM, "stats", line);

            lastHashes  = now;
            lastStatsAt = NowMs();
            nextStats   = NowMs() + 30000;
        }
    }

    Info("shutting down");
    state.running.store(false);
    for (std::thread& t : workers) if (t.joinable()) t.join();
    client.Close();

    // EVERY callback above captured this function's locals by reference, and
    // the WebUi outlives this function by design -- it goes on serving the
    // page between sessions. Leaving them attached would mean the next
    // request read `state` and `opt` through a dangling reference: a page
    // refresh one second after Stop, which is the single most likely thing a
    // person does. Detached here, before any of it goes out of scope, and
    // RunWithUi re-attaches its own before it serves again.
    if (ui) { ui->onStatus = nullptr; ui->onStart = nullptr; ui->onStop = nullptr; }

    Info("accepted " + std::to_string(state.accepted.load()) +
         ", rejected " + std::to_string(state.rejected.load()) +
         ", blocks " + std::to_string(state.blocksFound.load()));
    return 0;
}

// ===========================================================================
//  What the page sent, checked before it becomes a mining run
// ===========================================================================
//
//  Everything here arrives from a browser, so everything here is checked --
//  and the refusal is a sentence, because the only person who will ever read
//  it is the one who typed the thing. "invalid input" tells them nothing
//  about which of the four fields to look at.
//
//  THE CONTROL-CHARACTER CHECK IS NOT COSMETIC. The address and the worker
//  name are sent to the pool inside a JSON-RPC line, and stratum frames are
//  newline-delimited: a value carrying \n would end the frame early and the
//  rest would be read as a second request. stratum.h escapes what it sends,
//  so this is the second lock on that door rather than the first, and it is
//  here because this is where untrusted text enters the program.
bool ApplyUiConfig(const UiConfig& c, int cores, Options& out, std::string& why)
{
    auto clean = [](const std::string& s) {
        for (unsigned char ch : s) if (ch < 0x20 || ch == 0x7f) return false;
        return true;
    };

    // ---- the address ----------------------------------------------------
    if (c.address.empty()) {
        why = "fill in the wallet address first: it is where this machine's "
              "share of what the pool finds is paid";
        return false;
    }
    if (!clean(c.address) || c.address.find(' ') != std::string::npos) {
        why = "that address has a space or a stray character in it; a pasted "
              "address sometimes brings one along";
        return false;
    }
    if (c.address.size() < 26 || c.address.size() > 90) {
        why = "that is " + std::to_string(c.address.size()) + " characters; a "
              "WAM address is between 26 and 90. The miner does not check any "
              "further than that -- the pool decides whether it can pay it";
        return false;
    }

    // ---- the pool -------------------------------------------------------
    std::string url = c.poolUrl;
    if (url.empty()) { why = "fill in the pool address"; return false; }
    if (!clean(url)) { why = "that pool address has a stray character in it"; return false; }

    bool tls = false;
    const size_t scheme = url.find("://");
    if (scheme != std::string::npos) {
        const std::string s = url.substr(0, scheme);
        if (s == "stratum+ssl" || s == "stratum+tls" || s == "ssl") tls = true;
        else if (s == "stratum+tcp" || s == "stratum" || s == "tcp") tls = false;
        else {
            why = "'" + s + "' is not a kind of pool address this miner knows. "
                  "Use stratum+ssl:// for an encrypted connection, or "
                  "stratum+tcp:// for one in the clear";
            return false;
        }
        url = url.substr(scheme + 3);
    }
    while (!url.empty() && url.back() == '/') url.pop_back();

    const size_t colon = url.rfind(':');
    if (colon == std::string::npos || colon == 0 || colon + 1 >= url.size()) {
        why = "the pool address needs a port on the end, like "
              "pool.wamcoin.org:3334";
        return false;
    }
    const std::string host = url.substr(0, colon);
    const long port = std::strtol(url.c_str() + colon + 1, nullptr, 10);
    if (port < 1 || port > 65535) {
        why = "'" + url.substr(colon + 1) + "' is not a port number";
        return false;
    }
    for (char ch : host) {
        if (!std::isalnum((unsigned char)ch) && ch != '.' && ch != '-' && ch != '_') {
            why = "'" + host + "' is not a host name or an address";
            return false;
        }
    }

#ifndef WAM_MINER_TLS
    if (tls) {
        why = "this build has no TLS, so it cannot speak stratum+ssl. Use "
              "stratum+tcp:// and the pool's plaintext port, or run the build "
              "that has TLS in it";
        return false;
    }
#endif

    // ---- the worker name, which the pool will echo back in its reports ---
    if (!clean(c.worker)) { why = "that worker name has a stray character in it"; return false; }
    for (char ch : c.worker) {
        if (!std::isalnum((unsigned char)ch) && ch != '-' && ch != '_' && ch != '.') {
            why = "a worker name can have letters, numbers, '-', '_' and '.' "
                  "in it, and nothing else";
            return false;
        }
    }

    // ---- threads ---------------------------------------------------------
    //
    // The page offers 1..cores and will not go past either end, so a value
    // outside that did not come from the page. Clamped rather than refused:
    // a number is not an attack, and refusing one is a dead end for somebody
    // driving this with curl.
    int threads = c.threads;
    if (threads < 1) threads = 1;
    if (threads > cores) threads = cores;

    out.user       = c.address;
    out.workerName = c.worker;
    if (!c.worker.empty()) out.user += "." + c.worker;
    out.host    = host;
    out.port    = uint16_t(port);
    out.tls     = tls;
    out.threads = threads;
    out.solo    = false;
    out.check   = false;
    return true;
}

// ===========================================================================
//  --ui: the page, and as many sessions as the person starts from it
// ===========================================================================
//
//  The server is opened ONCE and outlives every session, which is what makes
//  Stop mean stop rather than quit. Between sessions this function owns the
//  callbacks; during one, RunSession owns them and detaches them on its way
//  out. Nothing is shared between the two sets, so there is never a moment
//  when a request could read a session that has ended.
int RunWithUi(Options opt, int cores, std::string err)
{
    WebUi ui;
    if (!ui.Start(opt.uiPort, err)) {
        Fail(err);
        // The commonest cause by far, and the one worth naming: a second
        // miner is already there. Saying the port is busy is not the same
        // as saying what is on it.
        Info("if another wam-miner is already open, its page is the one at "
             "http://127.0.0.1:" + std::to_string(opt.uiPort));
        return 1;
    }

    std::signal(SIGINT,  OnSignal);
    std::signal(SIGTERM, OnSignal);

    Info("page     http://127.0.0.1:" + std::to_string(ui.Port()));
    Info("         loopback only. For a rig elsewhere: "
         "ssh -N -L " + std::to_string(ui.Port()) + ":127.0.0.1:" +
         std::to_string(ui.Port()) + " you@rig");

    // What the page offers before anything is mining. Filled from the
    // command line when it was given, so --ui beside -o -u opens on a form
    // already completed rather than an empty one.
    const Options blank = opt;

    while (!g_quit.load()) {
        // ---- waiting, with nothing running ------------------------------
        std::atomic<bool> waiting{true};
        Options pending = opt;

        ui.onStatus = [&] {
            UiStatus s;
            s.running    = false;
            s.threads    = pending.threads > 0 ? pending.threads : cores;
            s.maxThreads = cores;
            s.address    = pending.user;
            s.poolUrl    = pending.host.empty() ? std::string()
                           : std::string(pending.tls ? "stratum+ssl://" : "stratum+tcp://")
                             + pending.host + ":" + std::to_string(pending.port);
            s.worker     = pending.workerName;
            s.log        = LogTail();
            return s;
        };
        ui.onStop = [] {};          // already stopped; the page may ask anyway
        ui.onStart = [&](const UiConfig& c, std::string& why) {
            Options want = blank;
            if (!ApplyUiConfig(c, cores, want, why)) return false;
            pending = want;
            waiting.store(false);
            return true;
        };

        while (waiting.load() && !g_quit.load()) {
            ui.Poll();
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
        }
        // Detached before `pending` and `waiting` go out of scope, for the
        // same reason RunSession detaches its own.
        ui.onStatus = nullptr; ui.onStart = nullptr; ui.onStop = nullptr;
        if (g_quit.load()) break;

        // ---- and then it mines ------------------------------------------
        opt = pending;
        const int rc = RunSession(opt, cores, err, &ui);
        if (rc != 0) {
            // A session that could not even start -- no engine, no memory --
            // is not something pressing the button again will fix.
            return rc;
        }
        if (g_quit.load()) break;
        Info("stopped. The page is still at http://127.0.0.1:" +
             std::to_string(ui.Port()));
    }

    ui.Close();
    return 0;
}

} // namespace wam

int main(int argc, char** argv)
{
    return wam::Run(argc, argv);
}
