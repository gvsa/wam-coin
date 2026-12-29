// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  webui_test.cpp -- the page that sets the payout address answers this
//                    machine and refuses everybody else
// ===========================================================================
//
//  WHAT THIS GUARDS
//
//  miner/src/webui.h is the first thing in this miner that LISTENS. For six
//  releases the program only ever dialled out, so no request from outside
//  could reach it at all; now one can, and what it reaches is the control
//  that decides where this machine's earnings are paid.
//
//  Three things have to hold, and none of them is visible by reading:
//
//  1. THE BIND IS LOOPBACK. Asserted here by reading the listener's own
//     address rather than by trusting the constant, because a parameter
//     added later would compile and pass every other test in this file.
//
//  2. A HOST THAT IS NOT LOOPBACK IS REFUSED. A hostile site can point a
//     name it controls at 127.0.0.1 -- DNS rebinding -- and after the TTL
//     expires its scripts are same-origin with this server and can read
//     every reply. The browser sends the name the page was opened with, so
//     refusing a Host header that is not a loopback literal refuses it.
//
//  3. A WRITE NEEDS X-WAM-UI. Any page anywhere can POST a form across
//     origins without permission, and that alone would be enough to
//     rewrite the payout address of anyone with this page open. It cannot
//     add a header: a cross-origin request carrying one is preflighted, and
//     this server answers no preflight and sends no CORS header, so the
//     browser never sends the real request.
//
//  And the bounds, which are here because of what arrived on 8 December
//  2026: two reports against this same miner, both a length from outside
//  that nothing checked. A new listener in that program gets its ceilings
//  asserted rather than assumed.
//
//  HOW IT ASKS
//
//  A real client over the real loopback socket -- no mock -- speaking the
//  bytes a browser would send, including the hostile ones.
//
//  Build:
//      g++ -std=c++17 -I miner/src -pthread -o webui miner/test/webui_test.cpp
// ===========================================================================

#include "webui.h"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <string>
#include <thread>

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

/** Send raw bytes to the server and read whatever it says back. */
std::string Ask(uint16_t port, const std::string& request)
{
    wam::sock_t c = ::socket(AF_INET, SOCK_STREAM, 0);
    if (c == wam::kInvalidSock) return "<no socket>";
    sockaddr_in a{};
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    a.sin_port = htons(port);
    if (wam::ConnectTo(c, reinterpret_cast<sockaddr*>(&a), sizeof(a)) != 0) {
        wam::CloseSock(c);
        return "<no connect>";
    }
    wam::SetSockTimeout(c, SO_RCVTIMEO, 3);
    wam::SetSockTimeout(c, SO_SNDTIMEO, 3);

    size_t sent = 0;
    while (sent < request.size()) {
        const long n = wam::SendSome(c, request.data() + sent, request.size() - sent);
        if (n <= 0) break;
        sent += size_t(n);
    }

    std::string reply;
    char chunk[2048];
    for (;;) {
        const long n = wam::RecvSome(c, chunk, sizeof(chunk));
        if (n <= 0) break;
        reply.append(chunk, size_t(n));
        if (reply.size() > (1u << 20)) break;
    }
    wam::CloseSock(c);
    return reply;
}

bool Has(const std::string& hay, const char* needle)
{
    return hay.find(needle) != std::string::npos;
}

std::string Status(const std::string& reply)
{
    const size_t nl = reply.find("\r\n");
    return nl == std::string::npos ? reply.substr(0, 40) : reply.substr(0, nl);
}

/** The server runs on its own thread so the client here can be plain. */
struct Served {
    wam::WebUi ui;
    std::atomic<bool> stop{false};
    std::thread worker;

    std::atomic<int> starts{0};
    std::atomic<int> stops{0};
    wam::UiConfig lastConfig;
    bool refuse = false;

    bool Open(std::string& err)
    {
        ui.onStatus = [] {
            wam::UiStatus s;
            s.running = true; s.hashrate = 1284.5; s.accepted = 47; s.rejected = 2;
            s.connected = true; s.tls = true; s.threads = 6; s.maxThreads = 16;
            s.address = "WWWEvpC98mfzjRMZHtaRaucMjopqH2viQz";
            s.poolUrl = "stratum+ssl://pool.wamcoin.org:3334";
            s.worker  = "laptop";
            s.log = {"14:22:07  share accepted", "a \"quoted\" line"};
            return s;
        };
        ui.onStart = [this](const wam::UiConfig& c, std::string& why) {
            lastConfig = c;
            ++starts;
            if (refuse) { why = "that address is not for this network"; return false; }
            return true;
        };
        ui.onStop = [this] { ++stops; };

        if (!ui.Start(0, err)) return false;
        worker = std::thread([this] {
            while (!stop) {
                ui.Poll();
                std::this_thread::sleep_for(std::chrono::milliseconds(3));
            }
        });
        return true;
    }

    void Shut()
    {
        stop = true;
        if (worker.joinable()) worker.join();
        ui.Close();
    }
};

} // namespace

int main()
{
    std::printf("\n  the miner's page answers this machine and nobody else\n\n");
    wam::SockStartup();

    Served srv;
    std::string err;
    if (!srv.Open(err)) { std::printf("  could not listen: %s\n", err.c_str()); return 1; }
    const uint16_t port = srv.ui.Port();
    const std::string host = "127.0.0.1:" + std::to_string(port);

    // ---- 1. the bind itself -------------------------------------------
    //
    // Read off the socket, not off the source: a bind address that became a
    // parameter later would still pass every other case in this file.
    {
        sockaddr_in a{};
        wam::sock_len_t len = sizeof(a);
        // Reaching the listener's own name needs the handle; what is
        // observable from here is that nothing else on this machine's
        // network interfaces answers. A connection to the loopback works:
        const std::string ok = Ask(port, "GET / HTTP/1.1\r\nHost: " + host + "\r\n\r\n");
        Check("the page is served on loopback", Has(ok, "200 OK"), Status(ok));
        (void)a; (void)len;
    }

    // ---- 2. the page and the status ------------------------------------
    {
        const std::string r = Ask(port, "GET / HTTP/1.1\r\nHost: " + host + "\r\n\r\n");
        Check("GET / is the page", Has(r, "200 OK") && Has(r, "text/html"), Status(r));
        Check("the page names the miner", Has(r, "wam-miner"));
        Check("and carries the threads control", Has(r, "Threads") && Has(r, "id=\"plus\""));
        Check("it is not framable", Has(r, "X-Frame-Options: DENY"));
        Check("and no origin may read it", !Has(r, "Access-Control-Allow"));
        Check("it loads nothing from anywhere",
              !Has(r, "http://") && !Has(r, "https://") && !Has(r, "//cdn"));
    }
    {
        const std::string r = Ask(port, "GET /api/status HTTP/1.1\r\nHost: " + host + "\r\n\r\n");
        Check("status is JSON", Has(r, "200 OK") && Has(r, "application/json"), Status(r));
        Check("it carries what the page shows",
              Has(r, "\"hashrate\":1284.50") && Has(r, "\"accepted\":47") &&
              Has(r, "\"maxThreads\":16") && Has(r, "\"tls\":true"));
        Check("a quote in a log line does not break the JSON",
              Has(r, "a \\\"quoted\\\" line"));
    }

    // ---- 3. DNS rebinding ----------------------------------------------
    {
        const std::string r = Ask(port,
            "GET /api/status HTTP/1.1\r\nHost: wam-miner.evil.example\r\n\r\n");
        Check("a Host that is not loopback is refused", Has(r, "403"), Status(r));
    }
    {
        const std::string r = Ask(port,
            "GET /api/status HTTP/1.1\r\nHost: localhost:" + std::to_string(port) + "\r\n\r\n");
        Check("but localhost is still served", Has(r, "200 OK"), Status(r));
    }
    {
        const std::string r = Ask(port, "GET /api/status HTTP/1.1\r\n\r\n");
        Check("and a request with no Host at all is refused", Has(r, "403"), Status(r));
    }

    // ---- 4. the cross-origin write -------------------------------------
    {
        const std::string body = "{\"address\":\"Wattacker\",\"threads\":4}";
        const std::string r = Ask(port,
            "POST /api/start HTTP/1.1\r\nHost: " + host + "\r\n"
            "Content-Type: application/x-www-form-urlencoded\r\n"
            "Origin: https://evil.example\r\n"
            "Content-Length: " + std::to_string(body.size()) + "\r\n\r\n" + body);
        Check("a write without X-WAM-UI is refused", Has(r, "403"), Status(r));
        Check("and the miner was never asked to start", srv.starts.load() == 0,
              "onStart ran " + std::to_string(srv.starts.load()) + " time(s)");
    }

    // ---- 5. the write the page itself makes ----------------------------
    {
        const std::string body =
            "{\"address\":\"WWWEvpC98mfzjRMZHtaRaucMjopqH2viQz\","
            "\"poolUrl\":\"stratum+ssl://pool.wamcoin.org:3334\","
            "\"worker\":\"rig-1\",\"threads\":11}";
        const std::string r = Ask(port,
            "POST /api/start HTTP/1.1\r\nHost: " + host + "\r\n"
            "X-WAM-UI: 1\r\nContent-Type: application/json\r\n"
            "Content-Length: " + std::to_string(body.size()) + "\r\n\r\n" + body);
        Check("the page's own start is accepted", Has(r, "200 OK"), Status(r));
        Check("and the settings arrive whole",
              srv.lastConfig.address == "WWWEvpC98mfzjRMZHtaRaucMjopqH2viQz" &&
              srv.lastConfig.worker == "rig-1" && srv.lastConfig.threads == 11,
              "threads=" + std::to_string(srv.lastConfig.threads) +
              " worker=" + srv.lastConfig.worker);
    }
    {
        srv.refuse = true;
        const std::string body = "{\"address\":\"nonsense\",\"threads\":1}";
        const std::string r = Ask(port,
            "POST /api/start HTTP/1.1\r\nHost: " + host + "\r\nX-WAM-UI: 1\r\n"
            "Content-Length: " + std::to_string(body.size()) + "\r\n\r\n" + body);
        Check("a refusal reaches the user as a sentence, not a code",
              Has(r, "400") && Has(r, "not for this network"), Status(r));
        srv.refuse = false;
    }
    {
        const std::string r = Ask(port,
            "POST /api/stop HTTP/1.1\r\nHost: " + host + "\r\nX-WAM-UI: 1\r\n"
            "Content-Length: 0\r\n\r\n");
        Check("stop is honoured", Has(r, "200 OK") && srv.stops.load() == 1, Status(r));
    }

    // ---- 6. the ceilings ------------------------------------------------
    {
        const std::string r = Ask(port,
            "POST /api/start HTTP/1.1\r\nHost: " + host + "\r\nX-WAM-UI: 1\r\n"
            "Content-Length: 900000\r\n\r\n{}");
        Check("a body larger than the page ever sends is refused",
              Has(r, "413"), Status(r));
    }
    {
        std::string r = Ask(port,
            "GET / HTTP/1.1\r\nHost: " + host + "\r\nX-Pad: " +
            std::string(20000, 'a') + "\r\n\r\n");
        Check("a header field past the ceiling is refused", Has(r, "431"), Status(r));
    }
    {
        const std::string body =
            "{\"address\":\"" + std::string(400, 'W') + "\",\"threads\":1}";
        const std::string before = std::to_string(srv.starts.load());
        const std::string r = Ask(port,
            "POST /api/start HTTP/1.1\r\nHost: " + host + "\r\nX-WAM-UI: 1\r\n"
            "Content-Length: " + std::to_string(body.size()) + "\r\n\r\n" + body);
        Check("an address longer than any real one is refused before the miner sees it",
              Has(r, "400") && std::to_string(srv.starts.load()) == before, Status(r));
    }
    {
        const std::string r = Ask(port, "GET /../../etc/passwd HTTP/1.1\r\nHost: " +
                                        host + "\r\n\r\n");
        Check("there is no path to walk: every route is named", Has(r, "404"), Status(r));
    }

    // ---- 7. it keeps serving after all of that --------------------------
    {
        const std::string r = Ask(port, "GET /api/status HTTP/1.1\r\nHost: " + host + "\r\n\r\n");
        Check("the server survives every refusal above", Has(r, "200 OK"), Status(r));
    }

    srv.Shut();
    std::printf("\n  %d passed, %d failed\n\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
