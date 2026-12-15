// ===========================================================================
//  seed_no_veto_test.cpp -- the job in front of the miner is the key, and a
//                           refusal must never be something an attacker can
//                           turn around and point at the truth.
// ===========================================================================
//
//  THREE REPORTS IN THREE DAYS, ALL ONE MISTAKE
//
//  miner/src/stratum.h used to refuse a job's RandomX key in two cases, and
//  both were reported as the way in:
//
//    10 Dec, Doms99 -- an announcement for an epoch "not yet reached" was
//      held, and "not yet reached" was judged against the highest job height
//      seen, a number read out of the coinbase the pool writes. Fixed by
//      removing that anchor: every announcement is held while a key is in
//      use. seed_anchor_test.cpp is that sequence.
//
//    11 Dec, Doms99 -- but a HELD announcement still recorded itself, and
//      contradictsAnnouncement still let it overrule every later job at or
//      above its height. One mining.set_seedhash injected after the pool's
//      rotation announcement therefore froze the miner on the OLD key for
//      the whole epoch, not for one job, because the reference pool announces
//      once per rotation (pool/lib/stratumServer.js sendJob) and never again.
//
//    and the same shape through the other door, which needs no announcement:
//      isReplay refused a job carrying "the key this miner moved away from",
//      and m_previousSeed is written from whatever the peer last said. Inject
//      one job and the pool's real key is a replay for the rest of the
//      connection.
//
//  So both refusals are gone. The job is the key, always. An announcement
//  says which key the next epoch will use and cannot overrule anything, so
//  injecting one buys nothing; a disagreement is logged and decides nothing.
//
//  WHAT THIS FILE IS FOR
//
//  The 11 December report landed on a BOUND stated in a commit message and
//  never tested: "an attacker's held announcement can make the miner refuse
//  ONE honest rotation job; the pool's next announcement replaces the held
//  one". Both halves were false and no test would have caught it, because no
//  test asserted them.
//
//  The new bound is: an attacker who injects a JOB gets that job's key
//  hashed, and the next honest job takes it straight back. One job interval,
//  self-healing. That is asserted here, in the cases below, including the
//  cost -- the injected job really is hashed -- so the claim cannot quietly
//  stop being true.
//
//  Build:
//    g++ -std=c++17 -I miner/src -pthread -o seed_no_veto \
//        miner/test/seed_no_veto_test.cpp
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

std::string SetSeed(const std::string& hex, long long seedHeight,
                    long long height)
{
    return "{\"id\":null,\"method\":\"mining.set_seedhash\",\"params\":[\""
           + hex + "\"," + std::to_string(seedHeight) + ","
           + std::to_string(height) + "]}";
}

/** mining.notify, with the BIP34 height in coinb1 and the seed in params[9]. */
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

struct FakePool {
    wam::sock_t listener = wam::kInvalidSock;
    uint16_t port = 0;
    std::vector<std::string> script;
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
        wam::sock_t peer = ::accept(listener, nullptr, nullptr);
        if (peer == wam::kInvalidSock) return;
        wam::SetSockTimeout(peer, SO_RCVTIMEO, 1);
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

/** Play one script, return the keys the miner was told to hash, in order. */
void Run(const std::vector<std::string>& script, size_t want, Seen& seen,
         std::string& lastSeedOut)
{
    FakePool pool;
    pool.script = script;
    if (!pool.Start()) { Check("the test could listen on loopback", false); return; }

    wam::StratumClient client("127.0.0.1", pool.port, "Waddr", "x");
    client.onJob = [&seen](const wam::StratumJob& j) {
        std::lock_guard<std::mutex> lk(seen.mu);
        seen.jobSeeds.push_back(wam::ToHex(j.seed));
    };
    std::string err;
    if (!client.Connect(err)) { Check("connected to the fake pool", false, err); }

    const auto deadline = std::chrono::steady_clock::now()
                        + std::chrono::seconds(8);
    while (std::chrono::steady_clock::now() < deadline) {
        client.Poll();
        if (seen.Count() >= want) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    lastSeedOut = wam::ToHex(client.LastSeed());
    client.Close();
    pool.Stop();
}

void Dump(Seen& seen)
{
    for (size_t i = 0; i < seen.Count(); i++) {
        std::printf("        job %zu seed=%s\n", i, Tag(seen.At(i)).c_str());
    }
}


// -------------------------------------------------------------------------
//  Doms99, 11 December. The exact frame order of his proof.
// -------------------------------------------------------------------------
void TestHeldAnnouncementCannotVetoAnEpoch()
{
    std::printf("\n  an injected announcement cannot veto the rotation\n");
    Seen seen;
    std::string last;
    Run({
        SetSeed(kCurrent,  40960, 42000),   // honest announcement, adopted
        Notify(kCurrent,  "j1",   42000),   // honest current-epoch job
        SetSeed(kNext,     43008, 43072),   // the pool's one rotation notice
        SetSeed(kAttacker, 43008, 43072),   // ONE injected frame
        Notify(kNext,     "j2",   43072),   // first honest new-epoch job
        Notify(kNext,     "j3",   43073),
        Notify(kNext,     "j4",   43100),
        Notify(kNext,     "j5",   44000),
    }, 5, seen, last);
    Dump(seen);

    Check("the first new-epoch job carries the new key, not the old one",
          seen.At(1) == kNext, "got " + Tag(seen.At(1)));
    Check("and so does every job after it",
          seen.Count() >= 5 && seen.At(2) == kNext && seen.At(3) == kNext
              && seen.At(4) == kNext);
    Check("the key in use rotated", last == kNext, "got " + Tag(last));
    Check("the attacker's key never reaches a job", !seen.Any(kAttacker));
}

// -------------------------------------------------------------------------
//  THE COST, NAMED AND ASSERTED. An injected JOB is hashed -- that is the
//  honest half of the bound -- and the next honest job takes it back.
//  A bound that is claimed and not tested is what produced the report above.
// -------------------------------------------------------------------------
void TestInjectedJobIsHashedOnceAndHealsItself()
{
    std::printf("\n  an injected job costs one job, and heals\n");
    Seen seen;
    std::string last;
    Run({
        SetSeed(kCurrent,  40960, 42000),
        Notify(kCurrent,  "j1",   42000),
        Notify(kAttacker, "bad",  42001),   // injected job
        Notify(kCurrent,  "j2",   42002),   // the pool's next honest job
        Notify(kCurrent,  "j3",   42003),
    }, 4, seen, last);
    Dump(seen);

    Check("the cost is real: the injected job's key is the one hashed",
          seen.At(1) == kAttacker, "got " + Tag(seen.At(1)));
    Check("the very next honest job takes it back",
          seen.At(2) == kCurrent, "got " + Tag(seen.At(2)));
    Check("and it stays back", seen.Count() >= 4 && seen.At(3) == kCurrent);
    Check("the key in use is the pool's", last == kCurrent,
          "got " + Tag(last));
}

// -------------------------------------------------------------------------
//  Radenlingga, 26 November, sequence 1: notify A, notify B, notify A.
//  It is no longer REFUSED -- it is followed and undone. Asserted as such,
//  because the refusal that used to pass this was the one an attacker could
//  turn around and point at the pool's own key.
// -------------------------------------------------------------------------
void TestReplayedKeyIsUndoneByTheNextJob()
{
    std::printf("\n  a replayed key is undone, not wedged\n");
    Seen seen;
    std::string last;
    Run({
        Notify(kCurrent,  "j1", 42000),
        Notify(kNext,     "j2", 42001),
        Notify(kCurrent,  "j3", 42002),   // the replay
        Notify(kNext,     "j4", 42003),   // the pool's current key again
        Notify(kNext,     "j5", 42004),
    }, 5, seen, last);
    Dump(seen);

    Check("the replayed key is hashed for its one job",
          seen.At(2) == kCurrent, "got " + Tag(seen.At(2)));
    Check("THE POINT: the pool's own key is accepted straight after it",
          seen.At(3) == kNext, "got " + Tag(seen.At(3)));
    Check("the miner is not wedged on either", last == kNext,
          "got " + Tag(last));
}

// -------------------------------------------------------------------------
//  Radenlingga, sequence 2: set_seedhash B, notify A, set_seedhash B.
//  The complaint was that the client ended wedged and refused the pool's
//  CURRENT key. It no longer wedges: the next job decides.
// -------------------------------------------------------------------------
void TestAnnouncementAndJobDisagreeWithoutWedging()
{
    std::printf("\n  announcement and job disagree: no wedge\n");
    Seen seen;
    std::string last;
    Run({
        Notify(kCurrent,  "j0", 42000),   // a key is in use
        SetSeed(kNext,     43008, 43072), // announcement for the next epoch
        Notify(kAttacker, "bad", 43072),  // a job that disagrees with it
        SetSeed(kNext,     43008, 43073), // announced again
        Notify(kNext,     "j1", 43073),   // the pool's own key
        Notify(kNext,     "j2", 43074),
    }, 4, seen, last);
    Dump(seen);

    Check("the disagreeing job is hashed and nothing is frozen",
          seen.At(1) == kAttacker, "got " + Tag(seen.At(1)));
    Check("THE POINT: the pool's key is accepted on its next job",
          seen.At(2) == kNext, "got " + Tag(seen.At(2)));
    Check("and the one after it", seen.Count() >= 4 && seen.At(3) == kNext);
    Check("the key in use is the pool's", last == kNext, "got " + Tag(last));
}

// -------------------------------------------------------------------------
//  Controls: the honest paths must be untouched by all of the above.
// -------------------------------------------------------------------------
void TestHonestRotationStillLands()
{
    std::printf("\n  control: an unattacked rotation\n");
    Seen seen;
    std::string last;
    Run({
        SetSeed(kCurrent, 40960, 42000),
        Notify(kCurrent, "j1",  42000),
        SetSeed(kNext,    43008, 43072),
        Notify(kNext,    "j2",  43072),
        Notify(kNext,    "j3",  43073),
    }, 3, seen, last);
    Dump(seen);
    Check("the rotation lands on the first job of the new epoch",
          seen.At(1) == kNext && seen.At(2) == kNext);
    Check("the key in use is the new one", last == kNext);
}

void TestFirstKeyStillArrives()
{
    std::printf("\n  control: a miner with no key takes its first one\n");
    Seen seen;
    std::string last;
    Run({
        SetSeed(kCurrent, 40960, 42000),
        Notify(kCurrent, "j1",  42000),
    }, 1, seen, last);
    Dump(seen);
    Check("an announcement with no key in use is adopted", last == kCurrent,
          "got " + Tag(last));
    Check("and the job carries it", seen.At(0) == kCurrent);
}

} // namespace


int main()
{
    std::printf("\n  the job in front of the miner is the key\n");
    wam::SockStartup();

    TestHeldAnnouncementCannotVetoAnEpoch();
    TestInjectedJobIsHashedOnceAndHealsItself();
    TestReplayedKeyIsUndoneByTheNextJob();
    TestAnnouncementAndJobDisagreeWithoutWedging();
    TestHonestRotationStillLands();
    TestFirstKeyStillArrives();

    std::printf("\n  %d passed, %d failed\n\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
