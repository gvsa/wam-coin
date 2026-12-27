// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  solo_memory_test.cpp -- a block can be sent for as long as somebody is
//                          hashing it, and is held not one template longer
// ===========================================================================
//
//      g++ -std=c++17 -I../src -pthread -o solo_memory_test solo_memory_test.cpp
//
//  WHAT THIS GUARDS
//
//  A solved header is worth nothing without the transactions its merkle root
//  commits to, so the solo miner has to keep them until nobody can solve that
//  job any more. It used to keep them in a list with a bound, and there were
//  four bounds in eleven weeks:
//
//    the last 8 jobs       threw away the block a miner solved at height 7838
//    4,096 jobs            counted entries and not bytes            (Martam)
//    256 MiB, oldest out   threw away the job being hashed     (Radenlingga)
//    256 MiB, never one    dropped nothing at all while the tip stood
//    for this tip          still, so memory grew until OOM           (mpit)
//
//  Each repair of one half broke the other, because the list could not know
//  what a worker was holding. The transactions now travel with the job, and
//  both halves are asserted here together so that neither can be traded for
//  the other again:
//
//    forty templates on a tip that does not move, and two bodies are held;
//    the oldest of the forty, still under a worker, is sent whole.
//
//  It needs no node. A loopback listener answers getblocktemplate with
//  whatever a case asks for and keeps what submitblock was given.
// ===========================================================================

#include <atomic>
#include <cstdio>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#include "platform.h"
#include "rpc.h"
#include "solo.h"

using namespace wam;

namespace {

int checks = 0;
int failures = 0;

void Is(bool cond, const char* what, const std::string& otherwise)
{
    checks++;
    if (cond) { std::printf("  ok    %s\n", what); return; }
    failures++;
    std::printf("  FAIL  %s\n          %s\n", what, otherwise.c_str());
}

const char* const kAddress = "wamrt1q9uynnmupf5jl920vgztyef0v3esfjvdzfxfhyt";
const char* const kTipA =
    "11dca7308c1f95b844aa630cc6ffc8701015c5edd123a3a5ee5c53c08219c224";
const char* const kTipB =
    "22dca7308c1f95b844aa630cc6ffc8701015c5edd123a3a5ee5c53c08219c224";

/** Four bytes that belong to template `n` and to no other. */
std::string Marker(int n)
{
    char hex[9];
    std::snprintf(hex, sizeof(hex), "%08x", 0xa5000000u | unsigned(n));
    return hex;
}

/** The template a running wamd gave on regtest, carrying one transaction. */
std::string TemplateJson(int n, const std::string& tip, size_t txBytes)
{
    const std::string data = Marker(n) + std::string((txBytes - 4) * 2, '0');
    const std::string txid = Marker(n) + std::string(56, '1');
    return
        "{\"version\":536870912,\"rules\":[\"csv\",\"!segwit\",\"taproot\"],"
        "\"previousblockhash\":\"" + tip + "\","
        "\"transactions\":[{\"data\":\"" + data + "\",\"txid\":\"" + txid +
        "\",\"hash\":\"" + txid + "\",\"fee\":0}],"
        "\"coinbasevalue\":5000000000,\"curtime\":1789855038,"
        "\"bits\":\"207fffff\",\"height\":89,"
        "\"devfee\":{\"amount\":250000000,"
        "\"script\":\"76a914a21b54367f4bd15b9b33e6e9e8b87c5b2fab5c1688ac\","
        "\"last_height\":400000,\"active\":true},"
        "\"randomx_seedhash\":\"eca37065ee2bcb3fa020a90ccfb6c71b75d741fb5bac"
        "83023a1f14c68f5b1d4f\",\"randomx_seedheight\":64}";
}

/** A node on the loopback: one template at a time, and it accepts any block. */
struct FakeNode {
    sock_t      listener = kInvalidSock;
    uint16_t    port = 0;
    int         serve = 1;              // set between calls, read during them
    std::string tip = kTipA;
    size_t      txBytes = 256 * 1024;
    int         blocks = 0;
    std::thread worker;

    bool Start()
    {
        std::string err;
        listener = ListenLoopback(0, port, err);
        if (listener == kInvalidSock) {
            std::printf("  FAIL  no loopback listener: %s\n", err.c_str());
            return false;
        }
        worker = std::thread([this] { while (Answer()) {} });
        return true;
    }

    /** One request, one reply. False once it was asked to stop. */
    bool Answer()
    {
        const sock_t peer = AcceptOne(listener);
        if (peer == kInvalidSock) return false;

        std::string req;
        size_t want = std::string::npos;
        char chunk[8192];
        while (want == std::string::npos || req.size() < want) {
            const long n = RecvSome(peer, chunk, sizeof(chunk));
            if (n <= 0) break;
            req.append(chunk, size_t(n));
            const size_t end = req.find("\r\n\r\n");
            if (want == std::string::npos && end != std::string::npos) {
                const size_t cl = req.find("Content-Length: ");
                want = end + 4 + size_t(std::atol(req.c_str() + cl + 16));
            }
        }

        const bool stop = req.find("\"method\":\"stop\"") != std::string::npos;
        std::string result = "null";
        if (req.find("\"method\":\"getblocktemplate\"") != std::string::npos) {
            result = TemplateJson(serve, tip, txBytes);
        } else if (req.find("\"method\":\"submitblock\"") != std::string::npos) {
            blocks++;
        }

        const std::string out =
            "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
            "Connection: close\r\n\r\n"
            "{\"result\":" + result + ",\"error\":null,\"id\":\"wam-miner\"}";
        size_t sent = 0;
        while (sent < out.size()) {
            const long n = SendSome(peer, out.data() + sent, out.size() - sent);
            if (n <= 0) break;
            sent += size_t(n);
        }
        CloseSock(peer);
        return !stop;
    }
};

using Body = std::weak_ptr<const std::vector<TemplateTx>>;

size_t Alive(const std::vector<Body>& bodies)
{
    size_t n = 0;
    for (const Body& b : bodies) if (!b.expired()) n++;
    return n;
}

} // namespace

int main()
{
    std::printf("\nsolo_memory_test\n\n");

    FakeNode node;
    if (!node.Start()) return 1;
    RpcClient rpc("127.0.0.1", node.port, "u", "p", "");
    SoloSession solo(rpc, kAddress, NetParamsFor("regtest"), "/wam-miner/");

    std::string error;
    auto refresh = [&](int n) {
        node.serve = n;
        if (solo.Refresh(error)) return;
        checks++; failures++;
        std::printf("  FAIL  template %d was not taken: %s\n", n, error.c_str());
    };

    // ---- a tip that does not move, and a mempool that does ---------------
    refresh(1);
    StratumJob underAWorker = solo.Current().job;    // what a worker copies
    std::vector<Body> bodies{solo.Current().job.txs};

    int published = 0;
    for (int n = 2; n <= 40; n++) {
        refresh(n);
        if (solo.WasNew()) published++;
        bodies.push_back(solo.Current().job.txs);
    }
    Is(published == 39,
       "every better template on the same tip is handed to the workers",
       std::to_string(published) + " of 39 were; the rest were hashed by "
       "nobody, and the fees in them were left on the table");
    Is(Alive(bodies) == 2,
       "forty templates later two are held: the newest, and the one being hashed",
       std::to_string(Alive(bodies)) + " are. The node chooses how large a "
       "template is and how often it changes, so whatever is held per template "
       "is memory it decides the size of");

    // ---- and the one being hashed is still a whole block -----------------
    {
        const Bytes en2(size_t(underAWorker.extranonce2Size), 0);
        std::string hex, reason = "it threw";
        try {
            reason = solo.Submit(underAWorker, en2, 7, nullptr, &hex);
        } catch (const std::exception& e) {
            reason = e.what();
        }
        Is(reason.empty() && node.blocks == 1,
           "a block solved on the oldest of them is sent",
           "it was not: " + reason);
        Is(hex.find(Marker(1)) != std::string::npos &&
           hex.find(Marker(40)) == std::string::npos,
           "with its own transactions and nobody else's",
           "the body does not belong to the header that was solved, so the "
           "merkle root is wrong and the node refuses the block");
    }

    // ---- and it goes when he moves on ------------------------------------
    underAWorker = solo.Current().job;
    Is(Alive(bodies) == 1, "when the worker moves on, the old one is freed",
       std::to_string(Alive(bodies)) + " are still held with nobody on them");

    // ---- a node with nothing new to say ----------------------------------
    {
        const std::string id = solo.Current().job.jobId;
        int minted = 0;
        for (int i = 0; i < 20; i++) {
            refresh(40);
            if (solo.WasNew() || solo.Current().job.jobId != id) minted++;
            bodies.push_back(solo.Current().job.txs);
        }
        Is(minted == 0, "twenty polls of an idle node are still one job",
           std::to_string(minted) + " new jobs were made out of the same work");
        Is(solo.Current().job.txs == underAWorker.txs,
           "and still one copy of the block, not one per poll",
           "each poll keeps its own copy of a body that did not change");
    }

    // ---- the tip moves under a solution ----------------------------------
    //
    // A block solved on the previous tip moments after it moved is a
    // competitor at the same height, and has won races before.
    {
        const StratumJob previous = solo.Current().job;
        node.tip = kTipB;
        refresh(41);
        Is(solo.WasNew() && solo.Current().job.cleanJobs,
           "a new tip is a new job, and says so",
           "the workers would go on hashing a block nobody can use");
        const Bytes en2(size_t(previous.extranonce2Size), 0);
        std::string hex, reason = "it threw";
        try {
            reason = solo.Submit(previous, en2, 7, nullptr, &hex);
        } catch (const std::exception& e) {
            reason = e.what();
        }
        Is(reason.empty() && node.blocks == 2 &&
           hex.find(Marker(40)) != std::string::npos,
           "the block solved as it moved is sent, whole",
           "it was not: " + reason);
    }

    // ---- and a job that never had a body is refused, not sent empty ------
    {
        StratumJob fromAPool;
        fromAPool.jobId = "p1";
        bool refused = false;
        try {
            solo.Submit(fromAPool, Bytes(4, 0), 7, nullptr);
        } catch (const std::exception&) {
            refused = true;
        }
        Is(refused && node.blocks == 2,
           "a job with no transactions of its own is refused",
           "it was sent as a block with an empty body");
    }

    try { rpc.Call("stop", "[]"); } catch (const std::exception&) {}
    node.worker.join();
    CloseSock(node.listener);

    std::printf("\n  %d checks, %d failure(s)\n\n", checks, failures);
    return failures ? 1 : 0;
}
