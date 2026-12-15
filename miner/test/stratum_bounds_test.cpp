// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  stratum_bounds_test.cpp -- nothing a pool sends may grow without a ceiling
// ===========================================================================
//
//  WHAT THIS GUARDS
//
//  Reported 8 December 2026 against aecb333, with measurements: a miner at
//  91-99 H/s went from 272 MB to 950 MB of RSS in thirty seconds, and under
//  a 700 MB cap it took SIGABRT out of an uncaught std::bad_alloc eighteen
//  seconds after one mining.notify. A 16-thread miner reaches that in
//  seconds. No local access and no authentication: the pool sends it, or
//  anyone on the path does, because stratum is plaintext unless TLS is on.
//
//  THREE STRUCTURES, ONE MISSING IDEA
//
//  The job id in mining.notify is an opaque handle the miner echoes back in
//  every share. It was never length-checked -- the only cap was 1 MiB on the
//  whole line -- so a ~900 KB id passed. Every share then queued another heap
//  copy of it into m_pendingSubmits, which had no ceiling and no drop policy,
//  while the send path sat behind a 10 s SO_SNDTIMEO on a peer that had
//  stopped reading. At the pool's own difficulty floor roughly one hash in
//  four is a share, so the queue grew at share_rate x len(jobId).
//
//  Beside it, m_submitIds gained one std::set node per submit and was erased
//  only when the pool answered that exact id -- so a pool that reads every
//  share and answers none leaked for the life of the process, across
//  reconnects. And m_nextId was a 32-bit int, which is undefined behaviour at
//  2^31 submissions rather than a wrap.
//
//  Each of those is the same missing idea in a different place: a number
//  chosen by the far end decided how much this miner allocates.
//
//  WHAT THIS ASKS
//
//    1. an oversized job id is refused, and SAID -- the job is dropped, not
//       truncated, because a truncated id would be echoed back as a share
//       the pool cannot match and the miner would hash for nothing
//    2. the connection survives it, and the next honest job is taken. A
//       guard that only proves a refusal has not proved the miner still
//       mines.
//    3. the submit queue stops growing, and says so when it does. A miner
//       silently discarding its own shares is the failure that looks
//       healthiest from outside, so it is never quiet.
//
//  Build:
//      g++ -std=c++17 -I miner/src -pthread -o stratum_bounds \
//          miner/test/stratum_bounds_test.cpp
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

std::string Notify(const std::string& jobId, long long height)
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
    std::string zeros, seed;
    for (int i = 0; i < 32; i++) { zeros += "00"; seed += "bb"; }
    return std::string("{\"id\":null,\"method\":\"mining.notify\",\"params\":[\"")
         + jobId + "\",\"" + zeros + "\",\"" + coinb1 + "\",\"00\",[],"
           "\"20000000\",\"1d00ffff\",\"65000000\",true,\"" + seed + "\"]}";
}

struct FakePool {
    wam::sock_t listener = wam::kInvalidSock;
    uint16_t port = 0;
    std::vector<std::string> script;
    bool readAfterAuth = true;        // false: stop reading, as the attack does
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
        wam::sock_t peer = ::accept(listener, nullptr, nullptr);
        if (peer == wam::kInvalidSock) return;
        wam::SetSockTimeout(peer, SO_RCVTIMEO, 1);
        std::string buf;
        char chunk[4096];
        bool sent = false;
        auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(25);
        while (!stop && std::chrono::steady_clock::now() < deadline) {
            if (sent && !readAfterAuth) {          // the stalled peer
                std::this_thread::sleep_for(std::chrono::milliseconds(50));
                continue;
            }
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
                            std::this_thread::sleep_for(std::chrono::milliseconds(40));
                        }
                    }
                }
            }
        }
        wam::CloseSock(peer);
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

struct Heard {
    std::mutex mu;
    std::vector<std::string> jobIds;
    std::vector<std::string> errors;

    size_t Jobs()   { std::lock_guard<std::mutex> lk(mu); return jobIds.size(); }
    bool ErrorSaying(const char* needle)
    {
        std::lock_guard<std::mutex> lk(mu);
        for (const auto& e : errors)
            if (e.find(needle) != std::string::npos) return true;
        return false;
    }
    std::string FirstJob()
    {
        std::lock_guard<std::mutex> lk(mu);
        return jobIds.empty() ? std::string() : jobIds.front();
    }
};

void Wire(wam::StratumClient& client, Heard& heard)
{
    client.onJob = [&heard](const wam::StratumJob& j) {
        std::lock_guard<std::mutex> lk(heard.mu);
        heard.jobIds.push_back(j.jobId);
    };
    client.onError = [&heard](const std::string& m) {
        std::lock_guard<std::mutex> lk(heard.mu);
        heard.errors.push_back(m);
    };
}

void Drive(wam::StratumClient& client, int seconds)
{
    const auto deadline = std::chrono::steady_clock::now()
                        + std::chrono::seconds(seconds);
    while (std::chrono::steady_clock::now() < deadline) {
        client.Poll();
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
}

} // namespace

int main()
{
    std::printf("\n  nothing a pool sends may grow without a ceiling\n\n");
    wam::SockStartup();

    // -------------------------------------------------------------------
    //  1 & 2. The oversized job id is refused, said out loud, and the
    //  connection carries on. 700 KB sits inside the 1 MiB line cap, which
    //  is exactly why the line cap was not a bound on this.
    // -------------------------------------------------------------------
    {
        const std::string huge(700u * 1024u, 'a');
        FakePool pool;
        pool.script = { Notify(huge, 42000), Notify("ok1", 42001) };
        if (!pool.Start()) { std::printf("  could not listen\n"); return 1; }

        wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
        Heard heard;
        Wire(client, heard);
        std::string err;
        Check("connected", client.Connect(err), err);
        Drive(client, 4);

        Check("the 700 KB job id is refused, not taken",
              heard.Jobs() == 1 && heard.FirstJob() == "ok1",
              "jobs=" + std::to_string(heard.Jobs()) +
              " first=" + heard.FirstJob().substr(0, 16));
        Check("and the refusal says what was wrong",
              heard.ErrorSaying("job id"));
        Check("the connection survives it and the next job is mined",
              heard.FirstJob() == "ok1");

        client.Close();
        pool.Stop();
    }

    // -------------------------------------------------------------------
    //  3. The submit queue stops growing against a peer that has stopped
    //  reading, and says so. Without a ceiling this is the allocation that
    //  reached std::bad_alloc.
    // -------------------------------------------------------------------
    {
        FakePool pool;
        pool.script = { Notify("j1", 42000) };
        pool.readAfterAuth = false;            // stop reading, as the attack does
        if (!pool.Start()) { std::printf("  could not listen\n"); return 1; }

        wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
        Heard heard;
        Wire(client, heard);
        std::string err;
        client.Connect(err);
        Drive(client, 2);

        // Far past any sane ceiling, at the largest id the miner now accepts.
        const std::string id(64, 'a');
        for (int i = 0; i < 200000; ++i) {
            client.QueueSubmit(id, "00000001", "65000000", "deadbeef");
        }
        Drive(client, 3);

        Check("the queue reports its ceiling rather than growing",
              heard.ErrorSaying("submit queue reached its ceiling"));

        client.Close();
        pool.Stop();
    }

    std::printf("\n  %d passed, %d failed\n\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
