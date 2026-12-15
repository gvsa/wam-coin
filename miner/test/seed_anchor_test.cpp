// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  seed_anchor_test.cpp -- a job's claimed height cannot buy an epoch
// ===========================================================================
//
//  WHAT THIS GUARDS
//
//  Reported 10 December 2026 by Doms99, against the v0.1.17 tag, with a
//  proof that compiled against miner/src/stratum.h and ran over loopback.
//
//  The future-epoch guard shipped the day before held a set_seedhash whose
//  height was above every job height seen so far. The line that kept that
//  anchor carried this comment:
//
//      "It is read out of the coinbase this miner is about to hash, so a
//       pool cannot assert it the way it asserts the height inside an
//       announcement."
//
//  That is false. coinb1 arrives on the same wire from the same peer, and
//  ParseCoinbaseHeight reads the BIP34 push out of it. The miner holds no
//  chain and cannot contradict it. So ONE mining.notify carrying the honest
//  key and a coinbase height of 999999 moved the anchor out of reach, and the
//  very next frame -- the capture the guard existed to stop -- was no longer
//  "ahead" of anything and was adopted on the spot. The anchor was not
//  cleared in Close() either, so the poisoning outlived the connection.
//
//  A cap on how far one job may move the anchor was considered and rejected:
//  it only changes how many frames the attacker sends.
//
//  WHAT THE FIX IS
//
//  The anchor is gone. While a key is in use every announcement is HELD, and
//  a key travels by job: mining.notify carries its seed in params[9] and the
//  job path adopts it. Nothing a peer writes can shorten that path, because
//  there is no longer a number being consulted.
//
//  The cost is bounded and self-healing: an attacker's held announcement can
//  make the miner refuse ONE honest rotation job, and the pool's next
//  announcement replaces the held one, after which the rotation lands. The
//  real key is in use throughout.
//
//  THE SEQUENCE BELOW IS THE REPORTER'S, FRAME FOR FRAME
//
//    1. set_seedhash(current,  40960, 42000)   honest announcement
//    2. notify(current, "j1",  42000)          honest job
//    3. notify(current, "jX",  999999)         ATTACK 1 -- poison the anchor
//    4. set_seedhash(attacker, 43008, 42000)   ATTACK 2 -- the capture
//    5. notify(current, "j2",  42001)          honest current-epoch job
//    6. notify(next,    "j3",  43072)          honest next-epoch job
//    7. set_seedhash(next,     43008, 43072)   the pool's real rotation
//    8. notify(next,    "j4",  43073)          honest next-epoch job again
//
//  Against the code of 10 December, jobs 2, 3 and 4 came back carrying the
//  attacker's key. Against this code the attacker's key never reaches a job
//  at all, and the miner is mining the real next-epoch key by the end.
//
//  Build:
//      g++ -std=c++17 -I miner/src -pthread -o seed_anchor \
//          miner/test/seed_anchor_test.cpp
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

std::string Tag(const std::string& hex)
{
    if (hex == kAttacker) return "ATTACKER";
    if (hex == kCurrent)  return "honest-current";
    if (hex == kNext)     return "honest-next";
    if (hex.empty())      return "(none)";
    return hex.substr(0, 8);
}

/** set_seedhash exactly as pool/lib/stratumServer.js sends it. */
std::string SetSeed(const std::string& hex, long long seedHeight,
                    long long height)
{
    return "{\"id\":null,\"method\":\"mining.set_seedhash\",\"params\":[\""
           + hex + "\"," + std::to_string(seedHeight) + ","
           + std::to_string(height) + "]}";
}

/** mining.notify with the BIP34 height in coinb1 and the seed in params[9]. */
std::string Notify(const std::string& seedHex, const char* jobId,
                   long long height)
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
        if (::bind(listener, reinterpret_cast<sockaddr*>(&a), sizeof(a)) != 0) {
            return false;
        }
        if (::listen(listener, 4) != 0) return false;
        socklen_t len = sizeof(a);
        if (::getsockname(listener, reinterpret_cast<sockaddr*>(&a), &len) != 0) {
            return false;
        }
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
            auto deadline = std::chrono::steady_clock::now()
                          + std::chrono::seconds(15);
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
                        Send("{\"id\":1,\"error\":null,\"result\":[[[\"mining"
                             ".set_difficulty\",\"sd1\"],[\"mining.notify\","
                             "\"nt1\"]],\"a1b2c3d4\",4]}");
                    } else if (msg.find("mining.authorize") != std::string::npos) {
                        Send("{\"id\":2,\"result\":true,\"error\":null}");
                        if (!sent) {
                            sent = true;
                            for (const auto& line : script) {
                                Send(line);
                                std::this_thread::sleep_for(
                                    std::chrono::milliseconds(60));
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
    bool Any(const std::string& hex)
    {
        std::lock_guard<std::mutex> lk(mu);
        for (const auto& s : jobSeeds) if (s == hex) return true;
        return false;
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
    const auto deadline = std::chrono::steady_clock::now()
                        + std::chrono::seconds(8);
    while (std::chrono::steady_clock::now() < deadline) {
        client.Poll();
        if (seen.Count() >= want) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    return seen.Count() >= want;
}

// -------------------------------------------------------------------------
//  1. The reporter's sequence, frame for frame.
// -------------------------------------------------------------------------
void TestAnchorCannotBeBought()
{
    std::printf("\n  a job's claimed height does not buy an epoch\n");
    FakePool pool;
    pool.scripts = {{
        SetSeed(kCurrent,  40960, 42000),
        Notify(kCurrent,  "j1",   42000),
        Notify(kCurrent,  "jX",  999999),   // ATTACK 1: poison the anchor
        SetSeed(kAttacker, 43008, 42000),   // ATTACK 2: the capture
        Notify(kCurrent,  "j2",   42001),
        Notify(kNext,     "j3",   43072),
        SetSeed(kNext,     43008, 43072),   // the pool's real rotation
        Notify(kNext,     "j4",   43073),
    }};
    if (!pool.Start()) { Check("could listen", false); return; }

    wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
    Seen seen;
    Wire(client, seen);
    std::string err;
    Check("connected", client.Connect(err), err);
    DriveUntil(client, seen, 5);

    for (size_t i = 0; i < seen.Count(); i++) {
        std::printf("        job %zu seed=%s\n", i, Tag(seen.At(i)).c_str());
    }

    Check("the attacker's key never reaches a single job",
          !seen.Any(kAttacker));
    Check("the honest current key is still in use after both attack frames",
          seen.At(2) == kCurrent, "got " + Tag(seen.At(2)));
    Check("and the miner is mining the real next-epoch key by the end",
          seen.At(seen.Count() - 1) == kNext,
          "got " + Tag(seen.At(seen.Count() - 1)));
    Check("the key in use is the pool's, not the attacker's",
          wam::ToHex(client.LastSeed()) == kNext,
          "got " + Tag(wam::ToHex(client.LastSeed())));

    client.Close();
    pool.Stop();
}

// -------------------------------------------------------------------------
//  2. The control. A guard that only proves a refusal has not proved that
//     the feature it guards still works.
// -------------------------------------------------------------------------
void TestHonestRotationStillLands()
{
    std::printf("\n  and an honest rotation, with nobody attacking\n");
    FakePool pool;
    pool.scripts = {{
        SetSeed(kCurrent, 40960, 42000),
        Notify(kCurrent, "j1", 42000),
        SetSeed(kNext,    43008, 42500),   // announced early, as pools do
        Notify(kCurrent, "j2", 42501),     // still the current epoch
        Notify(kNext,    "j3", 43072),     // the first job of the new epoch
        Notify(kNext,    "j4", 43073),
    }};
    if (!pool.Start()) { Check("could listen", false); return; }

    wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
    Seen seen;
    Wire(client, seen);
    std::string err;
    Check("connected", client.Connect(err), err);
    DriveUntil(client, seen, 4);

    for (size_t i = 0; i < seen.Count(); i++) {
        std::printf("        job %zu seed=%s\n", i, Tag(seen.At(i)).c_str());
    }

    Check("jobs before the epoch keep the current key",
          seen.At(0) == kCurrent && seen.At(1) == kCurrent);
    Check("the first job of the new epoch rotates the key",
          seen.At(2) == kNext, "got " + Tag(seen.At(2)));
    Check("and it stays rotated",
          seen.At(3) == kNext, "got " + Tag(seen.At(3)));

    client.Close();
    pool.Stop();
}

// -------------------------------------------------------------------------
//  3. A fresh miner with no key must still take its first one from an
//     announcement, or it has nothing to hash with before the first job.
// -------------------------------------------------------------------------
void TestFirstKeyStillArrives()
{
    std::printf("\n  a miner with no key yet still takes the first one\n");
    FakePool pool;
    pool.scripts = {{
        SetSeed(kCurrent, 40960, 42000),
        Notify("", "j1", 42000),           // no seed in the job at all
    }};
    if (!pool.Start()) { Check("could listen", false); return; }

    wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
    Seen seen;
    Wire(client, seen);
    std::string err;
    Check("connected", client.Connect(err), err);
    DriveUntil(client, seen, 1);

    Check("the announcement supplied the key the first job needed",
          seen.Count() >= 1 && seen.At(0) == kCurrent,
          seen.Count() ? "got " + Tag(seen.At(0)) : "no job was delivered");

    client.Close();
    pool.Stop();
}

} // namespace


int main()
{
    std::printf("\n  the height a pool writes cannot move the key in use\n");
    wam::SockStartup();

    TestAnchorCannotBeBought();
    TestHonestRotationStillLands();
    TestFirstKeyStillArrives();

    std::printf("\n  %d passed, %d failed\n\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
