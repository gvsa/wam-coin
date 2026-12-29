// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  Stratum client.
// ===========================================================================
//
//  Newline-delimited JSON-RPC over TCP, speaking the dialect in
//  pool/lib/stratumServer.js:
//
//      -> mining.subscribe            <- [[subscriptions], extranonce1, en2size]
//      -> mining.authorize            <- true / false
//      -> mining.submit               <- true / [code, message, null]
//      <- mining.set_difficulty
//      <- mining.set_seedhash         (WAM extension)
//      <- mining.notify               (10th parameter is the RandomX seed)
//
//  All socket traffic happens on one thread. Workers hand submissions to a
//  queue rather than writing themselves, so two threads can never interleave
//  halves of a JSON line on the wire.

#pragma once

// Every platform difference the socket layer has is in platform.h, which
// brings the system headers with it. Nothing below this line should have to
// know which operating system it was compiled for: the stratum protocol does
// not change between them.
#include "platform.h"
#include "sha256.h"   // BuildHeader folds the merkle branch

#include <algorithm>   // ReconnectBackoff clamps with std::min
#include <array>
#include <atomic>
#include <deque>
#include <functional>
#include <memory>
#include <mutex>
#include <set>
#include <chrono>
#include <cstdlib>
#include <exception>
#include <string>
#include <vector>

#include "json.h"
#include "tls.h"
#include "util.h"

namespace wam {

struct TemplateTx;      // solo_template.h

struct StratumJob {
    std::string jobId;
    uint8_t     prevHash[32] = {0};              // already in header order
    Bytes       coinb1;
    Bytes       coinb2;
    std::vector<std::array<uint8_t, 32>> merkleBranch;
    uint32_t    version   = 0;
    uint32_t    nbits     = 0;
    uint32_t    ntime     = 0;
    bool        cleanJobs = false;
    Bytes       seed;                            // RandomX key for this height

    Bytes       extranonce1;
    int         extranonce2Size = 4;

    // Filled in by the worker that adopts this job.
    std::string extranonce2Hex;

    int64_t     height = 0;         // read out of the coinbase, see below
    bool        valid  = false;

    // The transactions merkleBranch commits to, when this miner built the job
    // itself. Null for a pool's job, because the pool assembles the block.
    //
    // SHARED, SO THAT THEY LIVE EXACTLY AS LONG AS SOMEBODY CAN SOLVE THE JOB.
    // Every worker holds its own copy of the job, and the last one to move on
    // is the one that frees them. SoloSession::Submit says what was tried
    // before this, and what each of those cost.
    std::shared_ptr<const std::vector<TemplateTx>> txs;
};

/**
 * Recover the block height from coinb1.
 *
 * mining.notify does not carry the height, but BIP34 requires it to be the
 * first push of the coinbase scriptSig, so it is already in the bytes we were
 * sent. Miners expect to see it, and it is worth having: a miner watching the
 * height stall knows its pool is stuck long before the pool operator does.
 *
 * Layout of coinb1:
 *     4  txversion
 *     1  input count (always 0x01)
 *    32  null prevout hash
 *     4  prevout index (0xffffffff)
 *     1  scriptSig length (consensus caps the script at 100 bytes, so the
 *        CompactSize is always a single byte here)
 *     1  height push length
 *     n  height, little-endian
 */
inline int64_t ParseCoinbaseHeight(const Bytes& coinb1)
{
    constexpr size_t kPushLenOffset = 4 + 1 + 32 + 4 + 1;
    if (coinb1.size() <= kPushLenOffset) return 0;

    const size_t n = coinb1[kPushLenOffset];
    if (n < 1 || n > 4 || coinb1.size() < kPushLenOffset + 1 + n) return 0;

    int64_t height = 0;
    for (size_t i = 0; i < n; i++) {
        height |= int64_t(coinb1[kPushLenOffset + 1 + i]) << (8 * i);
    }
    return height;
}

// ---------------------------------------------------------------------------
// MOVED HERE FROM main.cpp, UNCHANGED.
//
// Solo mining builds the same StratumJob from getblocktemplate and has to
// produce the same 80 bytes from it. Copying this function would mean two
// versions of the one piece of code whose output must match what a pool
// rebuilds byte for byte -- and any disagreement shows up as "share above
// target" on every share, which reads as bad luck rather than as a bug.
// ---------------------------------------------------------------------------

/**
 * Build the 80-byte header for a job, with the nonce left at zero.
 *
 * This has to reproduce, byte for byte, what the pool will rebuild when it
 * validates the share -- see BlockTemplate.serializeHeader() in
 * pool/lib/blockTemplate.js. Any disagreement shows up as "share above
 * target" for every share, which looks like bad luck rather than a bug.
 */
inline void BuildHeader(const StratumJob& job, const Bytes& extranonce2, uint8_t header[80])
{
    // ---- coinbase = coinb1 | extranonce1 | extranonce2 | coinb2 -----------
    Bytes coinbase;
    coinbase.reserve(job.coinb1.size() + job.extranonce1.size() +
                     extranonce2.size() + job.coinb2.size());
    coinbase.insert(coinbase.end(), job.coinb1.begin(), job.coinb1.end());
    coinbase.insert(coinbase.end(), job.extranonce1.begin(), job.extranonce1.end());
    coinbase.insert(coinbase.end(), extranonce2.begin(), extranonce2.end());
    coinbase.insert(coinbase.end(), job.coinb2.begin(), job.coinb2.end());

    // ---- merkle root: fold the coinbase hash through the branch ----------
    uint8_t root[32];
    SHA256d(coinbase.data(), coinbase.size(), root);
    for (const std::array<uint8_t, 32>& node : job.merkleBranch) {
        uint8_t next[32];
        SHA256dPair(root, node.data(), next);
        std::memcpy(root, next, 32);
    }

    WriteLE32(header + 0, job.version);
    std::memcpy(header + 4, job.prevHash, 32);
    std::memcpy(header + 36, root, 32);
    WriteLE32(header + 68, job.ntime);
    WriteLE32(header + 72, job.nbits);
    WriteLE32(header + 76, 0);                  // nonce, filled per attempt
}

/**
 * How long to wait before dialling the pool again.
 *
 * A CONNECTION THAT WAS MERELY ACCEPTED WAS TREATED AS A SUCCESS.
 *
 * The I/O loop used to reset the delay to one second on any connect that got
 * past TCP and was not refused at mining.authorize. That is not the same as a
 * working session. A pool that accepts the socket and closes it -- because it
 * is restarting, because it is saturated, or because it has banned the
 * address, which closes the socket after accepting it -- was therefore
 * reconnected to as fast as TCP allowed, for as long as it kept doing that.
 *
 * It is the same failure the auth-refusal branch was written for on
 * 2026-09-14, found then by the operator of a 500-miner pool who rehearsed
 * against us and had to throttle his own clients; it simply came through a
 * different door. The branch that was fixed asks the pool's ANSWER, and a
 * pool that never answers was never asked.
 *
 * So the question is not "did we connect" but "did the connection last long
 * enough to have been worth anything". A session that outlives
 * kGoodSessionMs earns a reset. A shorter one doubles the wait, and -- this
 * is the second half of the fault -- the wait is now served BEFORE dialling
 * again, which a post-success drop never did at all.
 *
 * Reported by mpit, 10 December 2026.
 *
 * Here rather than in main.cpp so the decision can be read back in a test:
 * the failure is a rule, not arithmetic, and four copies of
 * `delay = min(delay * 2, 60000)` is how a rule gets one copy wrong.
 */
class ReconnectBackoff {
public:
    /** A session shorter than this proves nothing. */
    static constexpr int64_t kGoodSessionMs = 30000;
    static constexpr int64_t kFirstDelayMs  = 1000;
    static constexpr int64_t kMaxDelayMs    = 60000;

    /** How long to wait before the next attempt. */
    int64_t Delay() const { return m_delay; }

    /** The next attempt should not wait at all. */
    bool Immediate() const { return m_immediate; }

    /** A connect that did not even reach the pool. */
    void ConnectFailed() { m_immediate = false; Double(); }

    /** The pool answered mining.authorize with a refusal. */
    void AuthRefused() { m_immediate = false; Double(); }

    /**
     * A session has ended. `lastedMs` is how long it was up.
     *
     * A long session is the only evidence that the pool is worth dialling
     * without a pause, so it is the only thing that resets the delay.
     */
    void SessionEnded(int64_t lastedMs)
    {
        if (lastedMs >= kGoodSessionMs) {
            m_delay = kFirstDelayMs;
            m_immediate = true;
            return;
        }
        m_immediate = false;
        Double();
    }

private:
    void Double()
    {
        m_delay = m_delay < kMaxDelayMs
                    ? std::min<int64_t>(m_delay * 2, kMaxDelayMs)
                    : kMaxDelayMs;
    }

    int64_t m_delay     = kFirstDelayMs;
    bool    m_immediate = true;     // the first attempt of a run waits for nothing
};

class StratumClient {
public:
    StratumClient(std::string host, uint16_t port, std::string user, std::string pass,
                  bool tls = false)
        : m_host(std::move(host)), m_port(port),
          m_user(std::move(user)), m_pass(std::move(pass)), m_tls(tls) {}

    ~StratumClient() { Close(); }

    // -- callbacks, set before Connect() ------------------------------------
    std::function<void(const StratumJob&)>            onJob;
    std::function<void(double)>                       onDifficulty;
    std::function<void(bool, const std::string&)>     onSubmitResult;
    std::function<void(const std::string&)>           onLog;
    std::function<void(const std::string&)>           onError;

    bool IsConnected() const { return m_io.IsOpen(); }

    /** True when this connection is encrypted. For the status line. */
    bool IsEncrypted() const { return m_io.Encrypted(); }

    /** Watch this flag inside the line drain as well as between polls. */
    void StopOn(const std::atomic<bool>& running) { m_running = &running; }

    /** The RandomX key this pool last announced. For tests and for the
     *  status line; the job carries its own copy. */
    const Bytes& LastSeed() const { return m_lastSeed; }

    /** Called when the pool announces a key this client accepted. */
    std::function<void(const Bytes&)> onSeed;
    bool IsAuthorized() const { return m_authorized; }

    /** How many times the pool has refused mining.authorize on this run. */
    int AuthRefusals() const { return m_authRefusals; }

    // -----------------------------------------------------------------------

    // Five block times. A pool sends a job on every block, so this is
    // generous: nothing legitimate is quiet for ten minutes.
    //
    // Overridable so the behaviour can actually be tested. A watchdog that
    // has never been seen to fire is a watchdog nobody knows works, and this
    // one exists precisely because something failed silently for six hours.
    static long SilenceLimitSeconds()
    {
        if (const char* e = std::getenv("WAM_MINER_SILENCE_SECONDS")) {
            const long v = std::atol(e);
            if (v > 0) return v;
        }
        return 600;
    }

    /**
     * How far real time may run ahead of monotonic time before this process
     * concludes it was not running.
     *
     * Sixty seconds is far above any single correction NTP would make, and
     * the cost of being wrong is one reconnection.
     *
     * WAM_MINER_SUSPEND_GRACE_SECONDS overrides it, negative values included.
     * A negative threshold makes the branch fire on an ordinary poll, which
     * is the only way to watch this path run without suspending a machine --
     * and a recovery nobody has seen recover is a recovery nobody can vouch
     * for. The silence watchdog exists because something failed quietly for
     * six hours; this one exists because that watchdog was then blind for
     * three hours and forty-six minutes more.
     */
    static long SuspendGraceSeconds()
    {
        if (const char* e = std::getenv("WAM_MINER_SUSPEND_GRACE_SECONDS")) {
            char* end = nullptr;
            const long v = std::strtol(e, &end, 10);
            if (end && end != e) return v;
        }
        return 60;
    }

    /**
     * Called only from the one place it can be called honestly: straight
     * after a read that returned nothing, so we know the socket was asked
     * and had nothing to give.
     *
     * The first version of this ran at the top of Poll(), before the read,
     * and was wrong in a way a test caught immediately. RandomX builds its
     * dataset on a seed change and that takes 80 seconds on one thread; the
     * whole loop stops for the duration. The pool had sent a job two seconds
     * in and it sat unread in the kernel's buffer the entire time -- so the
     * check woke up, measured "nothing read for 80s", and threw away a live
     * connection carrying a job it had not yet looked at.
     *
     * Silence is a property of the pool, not of how busy we were. Measuring
     * it anywhere but here confuses the two.
     */
    void CheckSilence()
    {
        if (m_lastRx.time_since_epoch().count() == 0) return;

        const auto quiet = std::chrono::duration_cast<std::chrono::seconds>(
            std::chrono::steady_clock::now() - m_lastRx).count();
        if (quiet <= SilenceLimitSeconds()) return;

        // Closing is the whole action: the main loop reconnects as soon as
        // IsConnected() goes false.
        Report("no job or reply from the pool for " + std::to_string(quiet)
               + "s -- the connection is carrying nothing; reconnecting");
        Close();
    }

    bool Connect(std::string& err)
    {
        Close();

        // On Windows nothing below works until the socket library is running,
        // getaddrinfo included.
        if (!SockStartup()) {
            err = "the system's socket library refused to start";
            return false;
        }

        addrinfo hints{};
        hints.ai_family   = AF_UNSPEC;
        hints.ai_socktype = SOCK_STREAM;

        const std::string portStr = std::to_string(m_port);
        addrinfo* res = nullptr;
        const int rc = getaddrinfo(m_host.c_str(), portStr.c_str(), &hints, &res);
        if (rc != 0 || !res) {
            err = "cannot resolve " + m_host + ": " + gai_strerror(rc);
            return false;
        }

        sock_t fd = kInvalidSock;
        // Captured inside the loop, not after it. freeaddrinfo() is a library
        // call and is entitled to set errno itself, so reading the error after
        // it can report the wrong reason for the failure -- and on Windows the
        // same is true of WSAGetLastError().
        int lastErr = 0;
        for (addrinfo* ai = res; ai; ai = ai->ai_next) {
            fd = ::socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
            if (fd == kInvalidSock) { lastErr = SockErr(); continue; }

            SetSockTimeout(fd, SO_SNDTIMEO, 10);

            if (ConnectTo(fd, ai->ai_addr, ai->ai_addrlen) == 0) break;

            lastErr = SockErr();
            CloseSock(fd);
            fd = kInvalidSock;
        }
        freeaddrinfo(res);

        if (fd == kInvalidSock) {
            err = "cannot connect to " + m_host + ":" + portStr + ": "
                  + SockErrStr(lastErr);
            return false;
        }

        SetSockFlag(fd, IPPROTO_TCP, TCP_NODELAY, 1);
        SetSockFlag(fd, SOL_SOCKET, SO_KEEPALIVE, 1);

        // Bounded read so Poll() returns to the caller even on a silent link.
        SetSockTimeout(fd, SO_RCVTIMEO, 1);
        m_lastRx = std::chrono::steady_clock::now();

        // TLS, when the operator asked for it and this build has it.
        // Start() closes the socket itself on failure, so there is no
        // half-open connection for the caller to tidy.
        std::string tlsErr;
        if (!m_io.Start(fd, m_host, m_tls, tlsErr)) {
            err = tlsErr;
            return false;
        }
        m_buffer.clear();
        m_authorized = false;
        m_subscribed = false;

        SendRaw("{\"id\":1,\"method\":\"mining.subscribe\",\"params\":[\"" +
                json::Escape(kUserAgent) + "\"]}");
        return true;
    }

    void Close()
    {
        m_io.Close();
        m_authorized = false;
        m_subscribed = false;

        // WHAT BELONGS TO THE CONNECTION DIES WITH IT
        //
        // Reported 8 December 2026, both halves of it. Outstanding submit ids
        // are only meaningful to the peer that issued them -- a reply can
        // never arrive on a socket that is gone -- and this set was never
        // cleared, so it grew for the life of the process across every
        // reconnect, one node per share a pool declined to answer.
        //
        // A HELD seed announcement is connection-scoped for the same reason
        // and a sharper one: it is an assertion by a peer about an epoch that
        // has not arrived. Carrying one across a reconnect would let a pool
        // that is no longer talking to us keep shaping which key the next
        // pool's jobs are checked against. The key in USE is not cleared --
        // it is what the miner is hashing with, and a brief reconnect must
        // not stall it.
        m_submitIds.clear();
        m_announcedSeed.clear();
        m_announcedSeedHeight = -1;
    }

    /**
     * Queue a share. Safe to call from any worker thread.
     *
     * THE QUEUE HAS A CEILING, AND THE REASON IS NOT TIDINESS
     *
     * Reported 8 December 2026: this deque had no bound and no drop policy,
     * and the job id it copies by value comes straight off the wire. A pool
     * that sends a 900 KB job id and then stops reading grows this queue at
     * share_rate x len(jobId) while the send path is blocked behind
     * SO_SNDTIMEO. Measured by the reporter at 91-99 H/s: 272 MB to 950 MB
     * in thirty seconds, and SIGABRT out of an uncaught std::bad_alloc
     * eighteen seconds in under a 700 MB cap. A 16-thread miner reaches that
     * in seconds.
     *
     * Two bounds answer it and both are here rather than one: the id is
     * length-checked where it arrives (HandleNotify), and the queue cannot
     * grow without limit whatever arrives. Either alone would have stopped
     * the measured attack; neither alone stops the next shape of it.
     *
     * Dropping the OLDEST is deliberate. A submit that has sat behind a
     * stalled peer for thousands of shares is for a job the chain has long
     * left behind, and the pool would reject it as stale. The newest share
     * is the one with value.
     */
    void QueueSubmit(const std::string& jobId, const std::string& en2Hex,
                     const std::string& nTimeHex, const std::string& nonceHex)
    {
        std::lock_guard<std::mutex> lock(m_queueMutex);
        while (m_pendingSubmits.size() >= kMaxPendingSubmits) {
            m_pendingSubmits.pop_front();
            ++m_droppedSubmits;          // reported from the polling thread
        }
        m_pendingSubmits.push_back({jobId, en2Hex, nTimeHex, nonceHex});
    }

    /**
     * One turn of the I/O loop: flush queued shares, then read whatever has
     * arrived. Blocks for at most the socket's receive timeout (1s).
     */
    void Poll()
    {
        FlushSubmits();

        if (!m_io.IsOpen()) return;

        // Seconds in which this loop was not listening cannot be charged to
        // the pool.
        //
        // RandomX rebuilds its dataset whenever the seed changes, and that
        // stops the whole loop -- 78 seconds on one thread, measured. The
        // pool has nothing to answer for during it, and we could not have
        // read a byte if it had. Without this the watchdog wakes up, counts
        // the stall as silence, and throws away a healthy connection holding
        // a fresh job. That is not hypothetical: it is what the test showed
        // on the first two attempts at this file.
        //
        // A healthy turn of the loop comes back within the socket's 1s
        // receive timeout, so any gap far past that was time spent elsewhere.
        const auto now = std::chrono::steady_clock::now();
        const auto wall = std::chrono::system_clock::now();

        // A machine that was suspended cannot measure how long it was gone,
        // and the silence watchdog above is blind to it.
        //
        // One of the test network's miners ran inside WSL on a laptop. On 25
        // August it slept from 07:19 to 11:05. The VM was paused by Windows
        // without the guest kernel recording a suspend, so steady_clock did
        // not advance -- CLOCK_MONOTONIC and CLOCK_BOOTTIME were still equal
        // afterwards, and the process printed nothing for three hours and
        // forty-six minutes. On waking it solved a job that had gone stale
        // hours earlier and then sat at 0 H/s, because the pool had long
        // since dropped a connection the miner still believed in.
        //
        // The watchdog was right and useless: no monotonic time had passed,
        // so there was no silence to measure, and it would have needed ten
        // further real minutes before saying anything.
        //
        // The wall clock is the one thing that did move -- WSL resynchronises
        // it from Windows on resume. So the two clocks are compared: when
        // real time has run far ahead of monotonic time, this process was
        // not running, and any socket it holds is a socket the far end
        // stopped hearing from long ago. Reconnecting costs a second.
        //
        // The threshold is well above any clock correction NTP would make in
        // one step, and the cost of being wrong is one reconnection.
        if (m_lastPoll.time_since_epoch().count() != 0) {
            const auto monotonic = std::chrono::duration_cast<std::chrono::seconds>(
                now - m_lastPoll).count();
            const auto real = std::chrono::duration_cast<std::chrono::seconds>(
                wall - m_lastWall).count();
            if (real - monotonic > SuspendGraceSeconds()) {
                Report("this machine was suspended for about "
                       + std::to_string(real - monotonic)
                       + "s -- the pool stopped hearing from us long ago; reconnecting");
                Close();
                m_lastPoll = now;
                m_lastWall = wall;
                return;
            }
        }

        // Seconds in which this loop was not listening cannot be charged to
        // the pool.
        //
        // RandomX rebuilds its dataset whenever the seed changes, and that
        // stops the whole loop -- 78 seconds on one thread, measured. The
        // pool has nothing to answer for during it, and we could not have
        // read a byte if it had. Without this the watchdog wakes up, counts
        // the stall as silence, and throws away a healthy connection holding
        // a fresh job. That is not hypothetical: it is what the test showed
        // on the first two attempts at this file.
        //
        // A healthy turn of the loop comes back within the socket's 1s
        // receive timeout, so any gap far past that was time spent elsewhere.
        if (m_lastPoll.time_since_epoch().count() != 0 &&
            m_lastRx.time_since_epoch().count() != 0) {
            const auto gap = now - m_lastPoll;
            if (gap > std::chrono::seconds(5)) m_lastRx += gap;
        }
        m_lastPoll = now;
        m_lastWall = wall;

        char chunk[8192];
        const long n = m_io.Recv(chunk, sizeof(chunk));

        if (n == 0) {
            Report("the pool closed the connection");
            Close();
            return;
        }
        if (n < 0) {
            const int e = SockErr();
            if (SockWouldBlock(e)) {
                // The socket was asked and had nothing to give. That is the
                // only moment at which silence can honestly be measured.
                CheckSilence();
                return;
            }
            Report("read failed: " + SockErrStr(e));
            Close();
            return;
        }

        m_lastRx = std::chrono::steady_clock::now();
        m_buffer.append(chunk, size_t(n));

        // A pool that never sends a newline is either broken or hostile.
        if (m_buffer.size() > 1u << 20) {
            Report("the pool sent an oversized line; disconnecting");
            Close();
            return;
        }

        size_t start = 0;
        for (;;) {
            // A SHUTDOWN HAS TO LAND INSIDE THIS LOOP, NOT AFTER IT.
            //
            // This drained the whole buffered backlog before returning, and
            // the main loop checks `running` only between Poll() calls. A
            // pool that queues work faster than it can be handled -- or an
            // expensive handler, which a RandomX re-key is -- therefore made
            // SIGTERM and SIGINT do nothing at all: the miner worked through
            // the backlog until it was SIGKILLed.
            //
            // Measured by Martam, 13 November 2026: `timeout 150` and
            // `timeout 200` both failed to stop it.
            if (m_running && !m_running->load()) break;

            const size_t nl = m_buffer.find('\n', start);
            if (nl == std::string::npos) break;

            std::string line = m_buffer.substr(start, nl - start);
            start = nl + 1;

            while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
            if (!line.empty()) HandleLine(line);

            if (!m_io.IsOpen()) return;          // a handler disconnected us
        }
        m_buffer.erase(0, start);
    }

private:
    struct PendingSubmit {
        std::string jobId, en2Hex, nTimeHex, nonceHex;
    };

    static constexpr const char* kUserAgent = "wam-miner-android/1.0.0";

    void Report(const std::string& msg) { if (onError) onError(msg); }
    void Log(const std::string& msg)    { if (onLog)   onLog(msg); }

    bool SendRaw(const std::string& payload)
    {
        if (!m_io.IsOpen()) return false;
        const std::string line = payload + "\n";

        size_t sent = 0;
        while (sent < line.size()) {
            const long n = m_io.Send(line.data() + sent, line.size() - sent);
            if (n <= 0) {
                const int e = SockErr();
                if (SockInterrupted(e)) continue;
                Report("write failed: " + SockErrStr(e));
                Close();
                return false;
            }
            sent += size_t(n);
        }
        return true;
    }

    void FlushSubmits()
    {
        std::deque<PendingSubmit> batch;
        size_t dropped = 0;
        {
            std::lock_guard<std::mutex> lock(m_queueMutex);
            batch.swap(m_pendingSubmits);
            dropped = m_droppedSubmits;
            m_droppedSubmits = 0;
        }

        // Said out loud, from the polling thread rather than from a worker.
        // A miner silently discarding its own shares is the failure that
        // looks healthiest from the outside, so it never happens quietly.
        if (dropped) {
            Report("dropped " + std::to_string(dropped) + " queued share(s): "
                   "the submit queue reached its ceiling of " +
                   std::to_string(kMaxPendingSubmits) + " while the pool was "
                   "not reading. The oldest went first; they would have been "
                   "stale. If this repeats, the pool is not accepting work.");
        }

        for (const PendingSubmit& s : batch) {
            if (!m_io.IsOpen() || !m_authorized) continue;

            // Outstanding ids are erased when the pool answers (below). A
            // pool that reads every submit and answers none would otherwise
            // leak one node per share for the life of the process -- the
            // slower half of the same finding. The oldest id is the one
            // least likely to still be answered.
            while (m_submitIds.size() >= kMaxSubmitIds) {
                m_submitIds.erase(m_submitIds.begin());
            }

            const int64_t id = m_nextId++;
            m_submitIds.insert(id);

            SendRaw("{\"id\":" + std::to_string(id) +
                    ",\"method\":\"mining.submit\",\"params\":[\"" +
                    json::Escape(m_user) + "\",\"" + json::Escape(s.jobId) + "\",\"" +
                    s.en2Hex + "\",\"" + s.nTimeHex + "\",\"" + s.nonceHex + "\"]}");
        }
    }

    // ONE BAD LINE IS ONE BAD LINE. IT IS NOT THE END OF THE MINER.
    //
    // Everything below this point reads numbers, strings and arrays that the
    // other end chose. The forms that can refuse a value now say so by
    // throwing -- and until 9 November 2026 nothing on this path caught it,
    // and neither did the pool loop in main.cpp. So a single line from a
    // hostile or compromised pool, or from anyone on the path (this miner
    // speaks no TLS, so every one of its connections is plaintext), reached
    // std::terminate: one line, every reference miner on that pool dead, and
    // dead again on every reconnect.
    //
    // The call sites are fixed one by one above, and that is the real fix.
    // This is the second one, because the first depends on every future
    // reader of this header choosing the right form, and a mistake there
    // should cost a log line rather than the process. A line we cannot
    // understand is dropped and the connection carries on; the next notify
    // puts the miner back to work.
    //
    // Reported by Radenlingga (@stokraden45506), 9 November 2026.
    void HandleLine(const std::string& line)
    {
        try {
            DispatchLine(line);
        } catch (const std::exception& e) {
            Report(std::string("the pool sent a line this miner could not "
                               "use (") + e.what() + "); ignoring it");
        }
    }

    void DispatchLine(const std::string& line)
    {
        json::Value msg;
        std::string parseError;
        if (!json::ParseLine(line, msg, parseError)) {
            Report("the pool sent malformed JSON (" + parseError + ")");
            return;
        }

        const json::Value& method = msg["method"];
        if (method.IsString()) { HandleNotification(method.string, msg["params"]); return; }

        HandleResponse(msg);
    }

    void HandleNotification(const std::string& method, const json::Value& params)
    {
        if (method == "mining.notify") {
            HandleNotify(params);
        } else if (method == "mining.set_difficulty") {
            // A FLOOR, BECAUSE `d > 0` IS NOT ONE.
            //
            // DifficultyToTarget computes round(d * 2^32). For any d below
            // 2^-32 that is zero, and zero was clamped UP to one -- the
            // largest target the function can return. Every hash then meets
            // the share target, so the miner submits on every nonce it tries
            // until the pool's flood limiter disconnects it, reconnects, and
            // is told the same thing again.
            //
            // 1e-9 is not a number invented here: it is the pool's own
            // floor. pool/lib/varDiff.js never sends below it, on either
            // branch -- `Math.max(this.minDiff, 1e-9)` and
            // `Math.max(this.networkDiff / SHARES_PER_BLOCK, 1e-9)`. So
            // nothing an honest WAM pool sends is refused here, and a value
            // no honest pool sends is.
            //
            // Reported by mpit, 26 November 2026. The arithmetic itself is
            // fixed too, in util.h: a value that rounds to zero now yields
            // the hardest target rather than the easiest, so a caller that
            // reaches it some other way submits nothing instead of
            // everything.
            static constexpr double kMinShareDifficulty = 1e-9;
            const double d = params.At(0).AsNumber(0);
            if (d > 0 && d < kMinShareDifficulty) {
                Report("the pool asked for a share difficulty of " +
                       std::to_string(d) + ", below the floor any WAM pool "
                       "uses. At that value every hash is a share and this "
                       "miner would flood the pool until it was banned. "
                       "Ignored; the previous difficulty stands.");
                return;
            }
            if (d > 0 && onDifficulty) onDifficulty(d);
        } else if (method == "mining.set_seedhash") {
            Bytes seed;
            if (ParseHex(params.At(0).AsString(), seed) && seed.size() == 32) {
                // A SEED HEIGHT ONLY EVER MOVES FORWARD.
                //
                // The key rotates once per RandomX epoch -- 2048 blocks,
                // about three days. A pool announcing a key for a height at
                // or below the one it already announced is either broken or
                // replaying, and replaying two keys in turn is the whole of
                // the attack: each change rebuilds a 2 GiB dataset, so
                // alternating A and B every few seconds costs the miner
                // every hash it would otherwise have made.
                //
                // Measured by Martam, 13 November 2026: 339.6 H/s on a
                // stable seed, 0 H/s for seven minutes on a flap.
                //
                // Backwards is refused here. Forwards is rate-limited where
                // the rebuild happens, because a claimed height costs an
                // attacker nothing to increment.
                // THE HEIGHT IS THE WHOLE AUTHORITY OF THIS MESSAGE, AND IT
                // WAS BEING TREATED AS DECORATION.
                //
                // AsInt(-1) returns -1 for a height that is missing, a
                // height that is a string, a height out of int64_t range,
                // and a height that is genuinely negative. Every one of
                // those skipped the backwards guard below -- it tested
                // `at >= 0` -- and then wrote -1 into m_announcedSeedHeight.
                //
                // That is the capture. m_announcedSeedHeight < 0 makes
                // contradictsAnnouncement in HandleNotify permanently false,
                // while m_previousSeed now holds the pool's real key, so the
                // pool's next honest job carrying that key reads as a replay
                // and is refused. The miner hashes the injected key until
                // the epoch ends -- about three days -- while staying alive,
                // connected, and rejected on every share it submits. One
                // frame on plaintext stratum does it.
                //
                // Reported by mpit on 26 November 2026 for the missing
                // height. miner/test/stratum_state_test.cpp swept the field
                // instead of the instance and found the same capture through
                // a height that is a string and a height that is negative.
                //
                // So the rule is the class: an announcement without a usable
                // height announces nothing and is ignored. It costs an
                // honest pool nothing -- pool/lib/blockTemplate.js puts the
                // key in mining.notify[9] of every job, and
                // pool/lib/stratumServer.js sends the height here as a
                // number -- and it leaves no shape of this message able to
                // move the miner off the key its jobs are carrying.
                const int64_t at = params.At(1).AsInt(-1);
                if (at < 0) {
                    Log("ignoring a RandomX key announced with no usable "
                        "height: the key a job carries is the one this miner "
                        "follows, and an announcement that cannot say which "
                        "epoch it is for cannot be checked against anything");
                    return;
                }
                if (at <= m_lastSeedHeight && seed != m_lastSeed) {
                    Log("ignoring a RandomX key announced for height " +
                        std::to_string(at) + ": the last was for " +
                        std::to_string(m_lastSeedHeight) +
                        ", and a key never moves backwards");
                    return;
                }
                // AN EPOCH THAT HAS NOT ARRIVED IS RECORDED, NOT ADOPTED
                //
                // Reported 8 December 2026, with a proof that runs against
                // this header. The two guards above refuse a height that is
                // missing and a height that goes backwards. Neither refuses a
                // height that is simply AHEAD -- so one frame naming the NEXT
                // epoch's seedHeight with an attacker's key was adopted on the
                // spot as the running key, and the pool's real key was demoted
                // to m_previousSeed in the same breath.
                //
                // What followed is worse than losing the key. Honest jobs then
                // lost both ways: a current-epoch job carrying the real key
                // read as a replay of the demoted one, and a next-epoch job
                // contradicted the announcement -- so both were rewritten to
                // the attacker's key by the guard below. The pool's own
                // rotation announcement was then refused as going backwards.
                // Measured: 16 of 16 assertions, capture surviving a reconnect
                // to an honest pool, recovery only an epoch later. Up to 5.7
                // days hashing against a key that earns nothing, while the
                // miner stays connected and every log line looks healthy.
                //
                // THE FIRST VERSION OF THIS FIX ASKED A PEER WHERE WE WERE.
                //
                // It held an announcement whose height was above every job
                // height seen so far, and the comment on the line that kept
                // that anchor said a pool "cannot assert it the way it asserts
                // the height inside an announcement". That was false, and
                // Doms99 reported it on 10 December 2026 against this tag with
                // a proof that compiles against this header: the job height is
                // the BIP34 push inside coinb1, coinb1 arrives on the same
                // wire from the same peer, and the miner has no chain to check
                // it against. One notify carrying the honest key and a
                // coinbase height of 999999 moved the anchor, and the next
                // frame -- the exact capture this guard was written to stop --
                // was no longer "ahead" of anything and was adopted on the
                // spot. A cap on how far one job may move the anchor only
                // raises the number of frames the attacker sends.
                //
                // SO THE ANCHOR IS GONE, AND NOTHING REPLACES IT.
                //
                // There is nothing on this channel that says where the miner
                // is which the peer does not also write. The guard does not
                // need one. An announcement never has to move the key in use,
                // because a key does not travel by announcement: every job
                // carries its seed in params[9], and the block below adopts it
                // when it arrives. The announcement's whole job is to say
                // which key the NEXT epoch will use, and holding it does that.
                //
                // So: if a key is in use, hold. Always. The honest rotation
                // then happens where it always happened -- on the first job
                // that carries the new key -- and nothing a peer writes can
                // shorten that path.
                //
                // A held announcement moves neither m_lastSeed nor
                // m_lastSeedHeight, so it stays REPLACEABLE: a pool that
                // re-announces overwrites a held attacker announcement, which
                // is what lets the miner recover by itself. The worst an
                // attacker can now do is delay one rotation until the pool
                // announces again, with the real key still in use throughout.
                //
                // No epoch arithmetic, still: mainnet is 2048/64 and testnet
                // 256/16 (chainparams.cpp), and this needs neither.
                const bool haveKey   = !m_lastSeed.empty();
                const bool notYetHere = haveKey;

                m_announcedSeedHeight = at;
                m_announcedSeed       = seed;

                if (notYetHere) {
                    Log("holding a RandomX key announced for height " +
                        std::to_string(at) + ": no job has reached that "
                        "height yet, so it is recorded and the key in use "
                        "does not move. The first job at that height adopts "
                        "it.");
                    return;
                }

                if (at > m_lastSeedHeight) m_lastSeedHeight = at;
                if (haveKey && seed != m_lastSeed) m_previousSeed = m_lastSeed;
                m_lastSeed = seed;
                if (onSeed) onSeed(seed);
                // AsInt(-1), not AsInt(). The seed is what this message is
                // for and it has already parsed; the height is decoration on
                // a log line. The strict form here meant a pool could kill
                // the miner with a number it never had to make sense of.
                Log("RandomX key change announced for height " +
                    std::to_string(params.At(2).AsInt(-1)));
            }
        } else if (method == "client.reconnect") {
            Log("the pool asked us to reconnect");
            Close();
        } else if (method == "mining.set_extranonce") {
            Bytes en1;
            if (ParseHex(params.At(0).AsString(), en1) && !en1.empty()) {
                m_extranonce1 = en1;
                const int64_t size = params.At(1).AsInt(m_extranonce2Size);
                if (size >= 1 && size <= 8) m_extranonce2Size = int(size);
                Log("extranonce1 changed to " + ToHex(m_extranonce1));
            }
        }
        // Anything else is a pool extension we do not need.
    }

    void HandleResponse(const json::Value& msg)
    {
        const int64_t id = msg["id"].AsInt(-1);
        const json::Value& result = msg["result"];
        const json::Value& error  = msg["error"];

        if (id == 1) { HandleSubscribeResult(result, error); return; }

        if (id == 2) {
            if (result.AsBool(false)) {
                m_authorized = true;
                Log("authorized as " + m_user);
            } else {
                // Counted, because the reconnect loop must slow down for this.
                //
                // A refusal usually means the address is wrong, and a wrong
                // address does not become right by asking again. Until
                // 2026-09-14 the loop treated the next TCP connect as a
                // success and reset its backoff, so the client reconnected as
                // fast as the network allowed, for ever. Reported by the
                // operator of a 500-miner pool who rehearsed against us and
                // had to throttle his own clients: one typo in one address,
                // multiplied by a community, is a denial of service on the
                // pool's accept path -- delivered by the miner we publish.
                ++m_authRefusals;
                Report("the pool refused to authorize '" + m_user + "'. "
                       "Check that it is a valid address for this network.");
                Close();
            }
            return;
        }

        // int64_t, not int(id). The cast that used to be here truncated the
        // reply id to 32 bits, so widening m_nextId alone would have moved
        // the overflow from the counter into this match and changed nothing:
        // past 2^31 submissions every reply would have looked like a reply to
        // a share this miner never sent. Found while widening the counter --
        // the type was changed in one place and assumed in another.
        if (m_submitIds.erase(static_cast<int64_t>(id)) > 0) {
            if (result.AsBool(false)) {
                if (onSubmitResult) onSubmitResult(true, "");
            } else {
                std::string reason = "rejected";
                if (error.IsArray() && error.Size() >= 2) {
                    reason = error.At(1).AsString("rejected");
                } else if (error.IsString()) {
                    reason = error.string;
                }
                if (onSubmitResult) onSubmitResult(false, reason);
            }
        }
    }

    void HandleSubscribeResult(const json::Value& result, const json::Value& error)
    {
        if (!result.IsArray() || result.Size() < 3) {
            std::string why = "mining.subscribe returned something unexpected";
            if (error.IsArray() && error.Size() >= 2) why += ": " + error.At(1).AsString();
            Report(why);
            Close();
            return;
        }

        Bytes en1;
        if (!ParseHex(result.At(1).AsString(), en1) || en1.empty()) {
            Report("the pool sent an unusable extranonce1");
            Close();
            return;
        }

        const int64_t en2size = result.At(2).AsInt(4);
        if (en2size < 1 || en2size > 8) {
            Report("the pool asked for a " + std::to_string(en2size) +
                   "-byte extranonce2, which this miner does not support");
            Close();
            return;
        }

        m_extranonce1     = en1;
        m_extranonce2Size = int(en2size);
        m_subscribed      = true;

        Log("subscribed: extranonce1=" + ToHex(m_extranonce1) +
            " extranonce2 size=" + std::to_string(m_extranonce2Size));

        SendRaw("{\"id\":2,\"method\":\"mining.authorize\",\"params\":[\"" +
                json::Escape(m_user) + "\",\"" + json::Escape(m_pass) + "\"]}");
    }

    void HandleNotify(const json::Value& p)
    {
        if (!p.IsArray() || p.Size() < 9) {
            Report("mining.notify had too few parameters");
            return;
        }

        StratumJob job;
        job.jobId = p.At(0).AsString();

        // A JOB ID IS A HANDLE, NOT A PLACE TO PUT DATA
        //
        // Reported 8 December 2026. This string is echoed back in every
        // mining.submit and copied by value into the submit queue, and it was
        // never length-checked: the only cap was 1 MiB on the whole line
        // (below), so a ~900 KB id passed and every share the miner found
        // queued another copy of it. That is the allocation the reporter
        // drove to std::bad_alloc and SIGABRT.
        //
        // Refusing the JOB rather than truncating the id is the point. A
        // truncated id would be echoed back as a share the pool cannot match,
        // so the miner would hash for nothing and look healthy doing it --
        // the same failure as the seed capture above, by a different road.
        if (job.jobId.size() > kMaxJobIdLength) {
            Report("the pool sent a job id of " +
                   std::to_string(job.jobId.size()) + " bytes; this miner "
                   "accepts " + std::to_string(kMaxJobIdLength) + ". A job id "
                   "is a handle to echo back, not a payload. Job ignored.");
            return;
        }

        Bytes prev;
        if (!ParseHex(p.At(1).AsString(), prev) ||
            !StratumPrevHashToHeader(prev, job.prevHash)) {
            Report("mining.notify carried a malformed prevhash");
            return;
        }

        if (!ParseHex(p.At(2).AsString(), job.coinb1) ||
            !ParseHex(p.At(3).AsString(), job.coinb2)) {
            Report("mining.notify carried a malformed coinbase");
            return;
        }

        const json::Value& branch = p.At(4);
        for (size_t i = 0; i < branch.Size(); i++) {
            Bytes node;
            if (!ParseHex(branch.At(i).AsString(), node) || node.size() != 32) {
                Report("mining.notify carried a malformed merkle branch");
                return;
            }
            std::array<uint8_t, 32> a{};
            std::memcpy(a.data(), node.data(), 32);
            job.merkleBranch.push_back(a);
        }

        // version, nbits and ntime all arrive as big-endian hex.
        Bytes v, b, t;
        if (!ParseHex(p.At(5).AsString(), v) || v.size() != 4 ||
            !ParseHex(p.At(6).AsString(), b) || b.size() != 4 ||
            !ParseHex(p.At(7).AsString(), t) || t.size() != 4) {
            Report("mining.notify carried a malformed version, bits or ntime");
            return;
        }
        job.version = ReadBE32(v.data());
        job.nbits   = ReadBE32(b.data());
        job.ntime   = ReadBE32(t.data());

        job.cleanJobs = p.At(8).AsBool(false);

        // The WAM extension. Fall back to the last set_seedhash, because a
        // pool is allowed to announce the key out of band and omit it here.
        // THE SECOND SEED CHANNEL, WHICH THE FIRST ONE'S GUARD DID NOT COVER.
        //
        // mining.set_seedhash refuses a key announced for a height already
        // passed, and refuses a key that moves backwards. This path -- the
        // seed carried in notify[9] -- took whatever arrived, assigned
        // m_lastSeed, and never touched m_lastSeedHeight. So the guarantee
        // held on one channel and not the other, and because this wrote
        // m_lastSeed without its height it also desynchronised the state the
        // other channel's check reads.
        //
        // Measured by Radenlingga on 2026-11-26 against this class, driven
        // from a loopback pool, twice each:
        //
        //   notify A, notify B, notify A      -> last seed A. A replayed
        //                                        old-epoch key accepted.
        //   set_seedhash B@43008, notify A,
        //   set_seedhash B@43008              -> last seed A. The pool's
        //                                        CURRENT key now refused,
        //                                        the client wedged on a
        //                                        stale one.
        //
        // The two channels could be played against each other. The same
        // refusal applies here now, against the height this job carries, and
        // a job's own height is read before the seed is accepted so the two
        // channels share one piece of state rather than two.
        // THE PARAGRAPH ABOVE IS KEPT BECAUSE IT RECORDS WHAT WAS MEASURED.
        // THE RULES IT DESCRIBES ARE GONE, AND WHY IS BELOW.
        //
        // It used to end here with "set_seedhash announces the key for the
        // epoch that STARTS at a stated height. That is authoritative." That
        // sentence was the mistake, and it is the same mistake as the anchor
        // removed on 10 December: it calls a number authoritative because of
        // which MESSAGE carried it, when both messages come from one peer
        // down one socket.
        //
        // Said plainly, because a comment that flatters the code is how this
        // file got three reports in three days: Radenlingga's two sequences
        // are no longer REFUSED. They are followed, logged, and undone by the
        // next honest job, one job interval later. That is worse than a
        // refusal that works and better than a refusal that an attacker can
        // turn around, which is what both of these were.
        //
        // What replaced them is in HandleNotify's seed block below: the job
        // in front of the miner is the key, a disagreement is logged and
        // decides nothing, and TLS is what keeps a stranger out of the path.
        Bytes seed;
        const int64_t jobHeight = ParseCoinbaseHeight(job.coinb1);

        // NOTHING IS REMEMBERED FROM THIS HEIGHT BEYOND THIS JOB.
        //
        // An anchor used to be kept here -- the highest job height seen -- and
        // the seed guard asked it whether an announced epoch had arrived. It
        // was the peer's own number, which is what Doms99 reported on
        // 10 December 2026, and that guard no longer asks anything. jobHeight
        // is still read, because the job is reported with it and the
        // announcement comparison below is a comparison between two numbers
        // the SAME frame carries, which is a different question: it asks
        // whether this job agrees with what was announced, not where we are.
        if (p.Size() >= 10 && ParseHex(p.At(9).AsString(), seed) && seed.size() == 32) {
            // NEITHER OF THESE TWO REFUSALS SURVIVED, AND THE REASON IS ONE
            // SENTENCE: THE MINER CANNOT ADJUDICATE BETWEEN TWO THINGS THE
            // SAME PEER WROTE.
            //
            // Until 11 December 2026 a job's key was refused in two cases.
            //
            //   contradictsAnnouncement -- a job at or above an announced
            //   epoch height carrying a key other than the announced one.
            //   Written on the premise, in the comment above, that
            //   set_seedhash "is authoritative". It is not. It arrives on the
            //   same socket, from the same peer, in the same plaintext, as
            //   the job it was being used to overrule.
            //
            //   isReplay -- a job carrying the key this miner moved away
            //   from. Written against Radenlingga's notify A / notify B /
            //   notify A of 26 November. m_previousSeed reads like the
            //   miner's own history, but it is a history of what the peer
            //   said: one injected job rewrites it, and from then on the
            //   HONEST key is the one that looks like the replay.
            //
            // Both therefore handed an attacker the same thing -- a way to
            // make the miner refuse the truth, persistently, after sending
            // one frame and leaving. Doms99 demonstrated it through the
            // first on 11 December, against the fix of the day before: one
            // mining.set_seedhash injected after the pool's rotation
            // announcement is HELD, which still records it, and from then on
            // every honest new-epoch job "contradicts" it and is rewritten to
            // the old key -- not for one job, as that fix claimed, but for
            // the epoch, because pool/lib/stratumServer.js announces once per
            // rotation (sendJob, seedHex !== lastSeedHash) and never again.
            // The second door is the same shape and needs no announcement at
            // all: inject one job, and the pool's real key is a "replay"
            // for the rest of the connection.
            //
            // Three rules were considered and all three only move it. Clear
            // the announcement on the first contradicting job: the refusal
            // still lands on that job, and the same frame still works against
            // a pool that announces early. Veto only for an adopted
            // announcement: after the first key none is ever adopted, so it
            // is this, with extra words. First announcement for an epoch
            // wins: epoch heights are public and fixed (2048 on mainnet), so
            // the attacker simply announces first, which is easier.
            //
            // SO THE JOB IN FRONT OF THE MINER IS THE KEY. ALWAYS.
            //
            // That is what the fix of 10 December already said -- "a key does
            // not travel by announcement: every job carries its seed in
            // params[9]" -- and these two refusals were the part that still
            // did not believe it. An announcement now says which key the next
            // epoch will use, and nothing more; it cannot overrule a job, so
            // injecting one buys nothing at all.
            //
            // The cost is named rather than hidden: an attacker who can
            // inject a JOB can make this miner hash that job's key, as he
            // always could, for as long as he keeps injecting. The next
            // honest job takes it straight back -- one job interval, and it
            // heals itself -- where both refusals above turned the same
            // single frame into an epoch. There is no rule available here
            // that does better, because there is no anchor on this channel:
            // what actually stops an injector is TLS, which this release is
            // the one that ships, and which check_miner_tls.sh enforces.
            //
            // Nothing is silent. A disagreement is still the clearest
            // evidence of tampering a miner can see, so it is still logged
            // with both keys -- it just no longer decides anything.
            if (m_announcedSeedHeight >= 0 && !m_announcedSeed.empty()
                && jobHeight >= m_announcedSeedHeight
                && seed != m_announcedSeed) {
                Log("this job's RandomX key is not the one announced for the "
                    "epoch starting at height " +
                    std::to_string(m_announcedSeedHeight) + ". The job is "
                    "what gets hashed, because an announcement arrives from "
                    "the same peer and cannot overrule it. If you are not on "
                    "a TLS connection, somebody in the path can write both.");
            } else if (!m_previousSeed.empty() && seed == m_previousSeed
                       && seed != m_lastSeed) {
                Log("this job carries the RandomX key this miner moved away "
                    "from. The job is what gets hashed; a pool that went "
                    "backwards, or somebody in the path, is the only way to "
                    "see this.");
            }

            if (!m_lastSeed.empty() && seed != m_lastSeed) {
                m_previousSeed = m_lastSeed;
            }
            job.seed   = seed;
            m_lastSeed = seed;
        } else if (!m_lastSeed.empty()) {
            job.seed = m_lastSeed;
        } else {
            Report("the pool sent a job with no RandomX seed. This miner cannot "
                   "guess the key; the pool must send it in mining.notify[9] or "
                   "mining.set_seedhash.");
            return;
        }

        job.extranonce1     = m_extranonce1;
        job.extranonce2Size = m_extranonce2Size;
        job.height          = jobHeight;
        job.valid           = true;

        if (onJob) onJob(job);
    }

    std::string m_host;
    uint16_t    m_port;
    std::string m_user;
    std::string m_pass;
    bool        m_tls = false;
    // The highest seed height this pool has announced, so a replay of an
    // older key is refused. -1 is "none yet", which the first key must pass.
    int64_t     m_lastSeedHeight = -1;
    // What set_seedhash ANNOUNCED, kept apart from what a job happened to
    // carry: an announcement is authoritative for every job at or above its
    // height, and a job height is not an announcement.
    int64_t     m_announcedSeedHeight = -1;
    // Watched inside the line drain, so a shutdown is not queued behind
    // whatever the pool has already sent.
    const std::atomic<bool>* m_running = nullptr;

    Transport   m_io;
    std::string m_buffer;

    bool  m_subscribed = false;
    bool  m_authorized = false;
    int   m_authRefusals = 0;

    // When anything last arrived from the pool.
    //
    // On 2026-08-24 this miner sat for six hours on a job from height 1370
    // while the chain reached 1430. It was not disconnected: recv() never
    // returned 0 and never returned an error, so nothing here noticed. The
    // socket was half-open -- alive as far as this end could tell, and
    // carrying nothing. SO_KEEPALIVE is set, but Linux waits two hours
    // before its first probe and the machine had been quiet for six.
    //
    // The log said "0.0 H/s" every thirty seconds and systemd reported the
    // service active. Nothing was wrong anywhere except that no work was
    // being done.
    //
    // Rather than diagnose which kind of silence it was -- a dropped NAT
    // entry, a pool that stopped writing, a route that changed -- silence
    // itself past a threshold is treated as failure. The pool sends a job on
    // every block, roughly every two minutes, so several minutes of nothing
    // at all can only mean the connection is no longer carrying anything.
    std::chrono::steady_clock::time_point m_lastRx{};
    std::chrono::steady_clock::time_point m_lastPoll{};
    std::chrono::system_clock::time_point m_lastWall{};
    Bytes m_extranonce1;
    int   m_extranonce2Size = 4;
    Bytes m_lastSeed;
    Bytes m_announcedSeed;      // the key set_seedhash named, if any
    Bytes m_previousSeed;       // the key we moved away from; a replay of it is refused

    // ---- bounds on everything a pool can make this miner allocate --------
    //
    // Reported 8 December 2026. Three structures here grew on input from the
    // wire with nothing stopping them: the submit queue, the set of
    // outstanding submit ids, and the job id copied into both. A pool, or
    // anyone on the path while stratum is plaintext, drove the process to
    // std::bad_alloc with one mining.notify.
    //
    // 64 bytes for a job id: every id this project's own pool issues is four
    // to sixteen characters. It is a handle the miner echoes back, never
    // data, so a cap four times the longest real one is not a limit anybody
    // meets by accident.
    //
    // 4096 queued submits is minutes of work for the fastest miner this
    // project builds, which is longer than the 10 s send timeout can leave
    // the path blocked. 8192 outstanding ids is the same bound with room for
    // a pool that answers slowly.
    static constexpr size_t kMaxJobIdLength    = 64;
    static constexpr size_t kMaxPendingSubmits = 4096;
    static constexpr size_t kMaxSubmitIds      = 8192;

    // 64-bit. At 32 bits this overflowed after 2^31 submissions, and signed
    // overflow is undefined behaviour, not a wrap -- the reply matching below
    // would have broken in a way no log would explain.
    int64_t           m_nextId = 100;
    std::set<int64_t> m_submitIds;
    size_t            m_droppedSubmits = 0;

    // THERE IS NO ANCHOR HERE ANY MORE, AND THAT IS THE FIX.
    //
    // m_lastJobHeight lived here with a comment calling a job height "an
    // anchor the pool cannot assert". It is read out of coinb1, which the
    // pool writes, and Doms99 showed on 10 December 2026 that one job
    // claiming height 999999 reopened the capture this guard existed to
    // close. It was never cleared in Close() either, so the poisoning
    // outlived the connection that delivered it.
    //
    // Removing it is the whole repair: the guard that needed it now holds
    // every announcement while a key is in use, and a key travels by job.

    std::mutex               m_queueMutex;
    std::deque<PendingSubmit> m_pendingSubmits;
};

} // namespace wam
