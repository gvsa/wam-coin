// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  seed_future_epoch_test.cpp -- an epoch that has not arrived cannot move
//                                the key this miner is hashing with
// ===========================================================================
//
//  WHAT THIS GUARDS
//
//  Reported 8 December 2026 against aecb333, with a proof that compiled
//  against miner/src/stratum.h and ran over loopback: 16 assertions, all
//  passing, against the shipped code.
//
//  The set_seedhash guard refused two things and only two: a height that is
//  missing, and a height that goes backwards. Both of those were themselves
//  fixes for earlier reported captures. Neither refused a height that is
//  simply AHEAD -- so ONE well-formed frame naming the NEXT epoch's
//  seedHeight, with the attacker's key, was adopted on the spot as the
//  running key and demoted the pool's real key to m_previousSeed.
//
//  What followed was worse than losing the key, because the guards then
//  worked against the miner. An honest job for the current epoch carried the
//  real key, which now read as a replay of the demoted one. An honest job for
//  the next epoch contradicted the announcement. Both were rewritten to the
//  attacker's key. The pool's own rotation announcement was refused as going
//  backwards, because its height matched the captured one. And none of it was
//  connection state, so reconnecting to an honest pool changed nothing.
//
//  Up to 5.7 days hashing against a key that earns nothing, with the miner
//  connected, the log clean, and systemd reporting the service active.
//
//  WHAT THE FIX IS, AND WHAT THIS ASKS
//
//  An announcement whose height is above every job height seen so far is for
//  an epoch this miner has not reached. It is RECORDED and nothing else: the
//  key in use does not move, m_lastSeedHeight does not move, and because it
//  does not move, the honest rotation that follows REPLACES it instead of
//  being refused as a rollback. That last part is what lets the miner recover
//  by itself rather than needing a restart.
//
//  No epoch arithmetic is involved and that is deliberate -- mainnet is
//  2048/64 and testnet is 256/16 (src/wam/chainparams.cpp), so a miner that
//  computed epochs would carry the wrong constants on one of the two chains.
//
//  Five cases, each of which fails against the code of 8 December:
//
//    1. the attack frame changes nothing, and honest jobs keep the real key
//    2. the honest rotation that follows is adopted, not refused
//    3. the capture does not survive -- there is nothing to survive
//    4. an honest rotation with no attack still works (the control: a guard
//       that only proves a refusal has not proved the feature still runs)
//    5. a held announcement does not cross a reconnect
//
//  Build:
//      g++ -std=c++17 -I miner/src -pthread -o seed_future_epoch \
//          miner/test/seed_future_epoch_test.cpp
// ===========================================================================

#include "stratum.h"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#ifndef _WIN32
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#endif

namespace {

int g_pass = 0, g_fail = 0;

void Check(const char* name, bool ok, const std::string& detail = "")
{
    if (ok) { ++g_pass; std::printf("  ok    %s\n", name); }
    else {
        ++g_fail;
        std::printf("  FAIL  %s\n", name);
        if (!detail.empty()) std::printf("        %s\n", detail.c_str());
    }
}

std::string Seed(const char* two)
{
    std::string s;
    for (int i = 0; i < 32; i++) s += two;
    return s;
}

const std::string kAttacker = Seed("aa");
const std::string kCurrent  = Seed("bb");
const std::string kNext     = Seed("cc");
const std::string kAfter    = Seed("dd");

std::string Tag(const std::string& hex)
{
    if (hex == kAttacker) return "attacker";
    if (hex == kCurrent)  return "honest-current";
    if (hex == kNext)     return "honest-next";
    if (hex == kAfter)    return "honest-after-next";
    if (hex.empty())      return "(none)";
    return hex.substr(0, 8);
}

/** set_seedhash exactly as pool/lib/stratumServer.js sends it. */
std::string SetSeed(const std::string& hex, long long seedHeight, long long height)
{
    return "{\"id\":null,\"method\":\"mining.set_seedhash\",\"params\":[\""
           + hex + "\"," + std::to_string(seedHeight) + ","
           + std::to_string(height) + "]}";
}

/** mining.notify with the BIP34 height in coinb1 and the seed in params[9]. */
std::string Notify(const std::string& seedHex, const char* jobId, long long height)
{
    unsigned long long v = (unsigned long long)height;
    std::string le;
    while (v) {
        char b[3];
        std::snprintf(b, sizeof(b), "%02x", (unsigned)(v & 0xff));
        le += b;
        v >>= 8;
    }
    if (le.empty()) le = "00";
    char lenb[3];
    std::snprintf(lenb, sizeof(lenb), "%02x", (unsigned)(le.size() / 2));
    const std::string h = std::string(lenb) + le;
    const std::string coinb1 =
        "01000000" "01"
        "0000000000000000000000000000000000000000000000000000000000000000"
        "ffffffff"
        + std::string(1, "0123456789abcdef"[(h.size() / 2) >> 4])
        + std::string(1, "0123456789abcdef"[(h.size() / 2) & 15]) + h;
    std::string zeros;
    for (int i = 0; i < 32; i++) zeros += "00";
    return std::string("{\"id\":null,\"method\":\"mining.notify\",\"params\":[\"")
         + jobId + "\",\"" + zeros + "\",\"" + coinb1 + "\",\"00\",[],"
           "\"20000000\",\"1d00ffff\",\"65000000\",true,\"" + seedHex + "\"]}";
}

/** A loopback pool that plays one scripted line list per connection. */
struct FakePool {
    wam::sock_t listener = wam::kInvalidSock;
    uint16_t port = 0;
    std::vector<std::vector<std::string>> scripts;
    std::atomic<bool> stop{false};
    std::thread worker;

    bool Start()
    {
        listener = ::socket(AF_INET, SOCK_STREAM, 0);
        if (listener == wam::kInvalidSock) return false;
        sockaddr_in a{};
        a.sin_family = AF_INET;
        a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        if (::bind(listener, reinterpret_cast<sockaddr*>(&a), sizeof(a)) != 0) return false;
        if (::listen(listener, 4) != 0) return false;
        socklen_t len = sizeof(a);
        if (::getsockname(listener, reinterpret_cast<sockaddr*>(&a), &len) != 0) return false;
        port = ntohs(a.sin_port);
        worker = std::thread([this] { Serve(); });
        return true;
    }

    void Serve()
    {
        size_t conn = 0;
        while (!stop && conn < scripts.size()) {
            wam::sock_t peer = ::accept(listener, nullptr, nullptr);
            if (peer == wam::kInvalidSock) return;
            wam::SetSockTimeout(peer, SO_RCVTIMEO, 1);
            const auto& script = scripts[conn++];
            std::string buf;
            char chunk[1024];
            bool sent = false;
            auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(15);
            while (!stop && std::chrono::steady_clock::now() < deadline) {
                const long n = wam::RecvSome(peer, chunk, sizeof(chunk));
                if (n == 0) break;
                if (n < 0) {
                    if (wam::SockWouldBlock(wam::SockErr())) continue;
                    break;
                }
                buf.append(chunk, size_t(n));
                size_t nl;
                while ((nl = buf.find('\n')) != std::string::npos) {
                    const std::string msg = buf.substr(0, nl);
                    buf.erase(0, nl + 1);
                    auto Send = [&](const std::string& s) {
                        const std::string out = s + "\n";
                        wam::SendSome(peer, out.data(), out.size());
                    };
                    if (msg.find("mining.subscribe") != std::string::npos) {
                        Send("{\"id\":1,\"error\":null,\"result\":[[[\"mining.set_difficulty\""
                             ",\"sd1\"],[\"mining.notify\",\"nt1\"]],\"a1b2c3d4\",4]}");
                    } else if (msg.find("mining.authorize") != std::string::npos) {
                        Send("{\"id\":2,\"result\":true,\"error\":null}");
                        if (!sent) {
                            sent = true;
                            for (const auto& line : script) {
                                Send(line);
                                std::this_thread::sleep_for(std::chrono::milliseconds(60));
                            }
                        }
                    }
                }
            }
            wam::CloseSock(peer);
        }
    }

    void Stop()
    {
        stop = true;
        if (listener != wam::kInvalidSock) {
            wam::CloseSock(listener);
            listener = wam::kInvalidSock;
        }
        if (worker.joinable()) worker.join();
    }
};

/** The keys the miner actually hashed with, in order. */
struct Seen {
    std::mutex mu;
    std::vector<std::string> jobSeeds;

    size_t Count()
    {
        std::lock_guard<std::mutex> lk(mu);
        return jobSeeds.size();
    }
    std::string At(size_t i)
    {
        std::lock_guard<std::mutex> lk(mu);
        return i < jobSeeds.size() ? jobSeeds[i] : std::string();
    }
};

void Wire(wam::StratumClient& client, Seen& seen)
{
    client.onJob = [&seen](const wam::StratumJob& j) {
        std::lock_guard<std::mutex> lk(seen.mu);
        seen.jobSeeds.push_back(wam::ToHex(j.seed));
    };
}

bool DriveUntil(wam::StratumClient& client, Seen& seen, size_t want)
{
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(8);
    while (std::chrono::steady_clock::now() < deadline) {
        client.Poll();
        if (seen.Count() >= want) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    return false;
}

} // namespace

int main()
{
    std::printf("\n  a future epoch cannot move the key in use\n\n");
    wam::SockStartup();

    // -------------------------------------------------------------------
    //  THE ATTACK. One frame names the next epoch's seedHeight with the
    //  attacker's key, while every job is still in the current epoch.
    //  Epochs here are mainnet's: seedHeight 40960 serves 41024..43071,
    //  43008 serves 43072..45119, 45056 starts at 45120.
    // -------------------------------------------------------------------
    {
        FakePool pool;
        pool.scripts = {
            {
                SetSeed(kCurrent, 40960, 42000),   // honest, current epoch
                Notify(kCurrent, "j1", 42000),
                SetSeed(kAttacker, 43008, 42000),  // ATTACK: next epoch, now
                Notify(kCurrent, "j2", 42001),     // honest, current epoch
                Notify(kCurrent, "j3", 43050),     // honest, still current
                SetSeed(kNext, 43008, 43072),      // the pool's real rotation
                Notify(kNext, "j4", 43072),        // honest, next epoch
            },
            {
                SetSeed(kNext, 43008, 43073),
                Notify(kNext, "j5", 43073),
            },
        };
        if (!pool.Start()) { std::printf("  could not listen\n"); return 1; }

        wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
        Seen seen;
        Wire(client, seen);
        std::string err;
        Check("connected", client.Connect(err), err);
        Check("four jobs delivered", DriveUntil(client, seen, 4));

        Check("job before the attack hashes the pool's key",
              seen.At(0) == kCurrent, "got " + Tag(seen.At(0)));

        // The finding, in three jobs. Each of these was the attacker's key
        // against the code of 8 December.
        Check("the attack frame does not move the key: job 42001",
              seen.At(1) == kCurrent, "got " + Tag(seen.At(1)));
        Check("nor later in the same epoch: job 43050",
              seen.At(2) == kCurrent, "got " + Tag(seen.At(2)));

        // And the recovery, which matters as much: a held announcement must
        // be replaceable, or the pool's real rotation is refused as a
        // rollback and the miner needs a restart.
        Check("the pool's real rotation is adopted, not refused",
              seen.At(3) == kNext, "got " + Tag(seen.At(3)));
        Check("the key in use is the pool's, not the attacker's",
              wam::ToHex(client.LastSeed()) == kNext,
              "got " + Tag(wam::ToHex(client.LastSeed())));

        client.Close();
        Check("reconnected", client.Connect(err), err);
        Check("five jobs delivered", DriveUntil(client, seen, 5));
        Check("and the attacker's key is not there after a reconnect either",
              seen.At(4) == kNext, "got " + Tag(seen.At(4)));

        client.Close();
        pool.Stop();
    }

    // -------------------------------------------------------------------
    //  THE CONTROL. A guard that only proves a refusal has not proved the
    //  thing still works. An honest rotation, with nothing hostile on the
    //  wire, must still be adopted -- including the case the fix touches,
    //  where the announcement arrives BEFORE any job reaches its epoch,
    //  which is exactly how an honest pool sends it.
    // -------------------------------------------------------------------
    {
        FakePool pool;
        pool.scripts = {{
            SetSeed(kCurrent, 40960, 42000),
            Notify(kCurrent, "j1", 42000),
            SetSeed(kNext, 43008, 43072),    // announced before the job
            Notify(kNext, "j2", 43072),
            SetSeed(kAfter, 45056, 45120),
            Notify(kAfter, "j3", 45120),
        }};
        if (!pool.Start()) { std::printf("  could not listen\n"); return 1; }

        wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
        Seen seen;
        Wire(client, seen);
        std::string err;
        client.Connect(err);
        Check("control: three jobs delivered", DriveUntil(client, seen, 3));
        Check("control: two honest rotations in a row are adopted",
              seen.At(0) == kCurrent && seen.At(1) == kNext && seen.At(2) == kAfter,
              "got " + Tag(seen.At(0)) + ", " + Tag(seen.At(1)) + ", " + Tag(seen.At(2)));
        client.Close();
        pool.Stop();
    }

    // -------------------------------------------------------------------
    //  A HELD ANNOUNCEMENT IS CONNECTION STATE. A pool that is no longer
    //  talking to this miner must not keep shaping which key the NEXT
    //  pool's jobs are checked against.
    // -------------------------------------------------------------------
    {
        FakePool pool;
        pool.scripts = {
            {
                SetSeed(kCurrent, 40960, 42000),
                Notify(kCurrent, "j1", 42000),
                SetSeed(kAttacker, 43008, 42000),   // held, never applied
            },
            {
                Notify(kNext, "j2", 43072),         // honest pool, no announcement
            },
        };
        if (!pool.Start()) { std::printf("  could not listen\n"); return 1; }

        wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
        Seen seen;
        Wire(client, seen);
        std::string err;
        client.Connect(err);
        DriveUntil(client, seen, 1);
        client.Close();
        client.Connect(err);
        Check("held announcement delivered, reconnect made",
              DriveUntil(client, seen, 2));
        Check("a held announcement does not cross a reconnect",
              seen.At(1) == kNext, "got " + Tag(seen.At(1)));
        client.Close();
        pool.Stop();
    }

    std::printf("\n  %d passed, %d failed\n\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
