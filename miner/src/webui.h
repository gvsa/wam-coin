// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  webui.h -- the miner's own window, served to a browser on 127.0.0.1
// ===========================================================================
//
//  WHY A PAGE AND NOT A WINDOW
//
//  The project ships a graphical wallet because upstream Bitcoin Core has
//  one: WAM_WITH_GUI=1 makes depends cross-build Qt and `wam-qt` falls out.
//  There is no upstream miner, so a Qt miner would be ours to build, and Qt
//  is not free to get: there is no cross-Qt for mingw in any Ubuntu
//  repository (checked), so Windows would need Qt built from source and
//  coupled to Core's depends -- which miner/build.sh deliberately does not
//  use -- and macOS cannot be built anywhere but on a Mac. One platform of
//  three is not a release.
//
//  This needs nothing. The miner already speaks HTTP to the node (rpc.h),
//  already parses JSON (json.h), and platform.h gained the listening half
//  of the socket layer it has always had the dialling half of. The build
//  stays one g++ invocation and one translation unit on all three
//  platforms, which is the only reason this can be finished rather than
//  started.
//
//  WHAT IT IS NOT: it is not a window with a title bar, and nothing written
//  about this release may say that it is. It is the miner's own page, in
//  the browser already on the machine.
//
//  EVERY BOUND HERE IS DELIBERATE
//
//  On 8 December 2026 two reports arrived against this same miner, both of
//  the same shape: a length that arrived from outside and nothing checking
//  it. A 900 KB job id drove the process to std::bad_alloc; an announcement
//  for an epoch that had not arrived took the key it hashed with. The fix
//  for both was a bound. This file is new attack surface in a program that
//  has just been shown what unbounded input costs, so the request line, the
//  headers, the body and the number of connections are all capped, and a
//  request that exceeds any of them is answered with a status and dropped.
//
//  AND IT IS LOOPBACK, WHICH IS AN ANSWER TO A REAL ATTACK
//
//  This page sets the payout address. Binding is 127.0.0.1 and not a
//  parameter -- see ListenLoopback in platform.h for why. Two further
//  things, because loopback alone is not enough once a browser is involved:
//
//    * The Host header must name a loopback address. A hostile site can
//      point a name it controls at 127.0.0.1 (DNS rebinding) and then its
//      scripts are same-origin with this server; refusing a Host that is
//      not loopback refuses that, because the browser sends the name the
//      page used.
//
//    * Every write requires the header X-WAM-UI. A form on any page can
//      POST across origins without asking anybody, but it cannot add a
//      header: a cross-origin request carrying a custom header is
//      preflighted, and this server answers no preflight and sends no CORS
//      header, so the browser never sends the real request.
//
//  To watch a rig on another machine, forward the port over ssh. Nothing
//  here listens on a network interface, ever.
// ===========================================================================

#ifndef WAM_WEBUI_H
#define WAM_WEBUI_H

#include "json.h"
#include "platform.h"

#include <algorithm>
#include <cctype>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <functional>
#include <string>
#include <vector>

namespace wam {

/** What the page shows. Filled by the miner each time the page asks. */
struct UiStatus {
    bool        running      = false;
    double      hashrate     = 0.0;
    uint64_t    accepted     = 0;
    uint64_t    rejected     = 0;
    bool        connected    = false;
    bool        tls          = false;
    int         threads      = 0;
    int         maxThreads   = 1;
    int64_t     height       = 0;
    std::string address;
    std::string poolUrl;
    std::string worker;
    std::string note;                 // one line, shown under the buttons
    std::vector<std::string> log;     // newest last
};

/** What the page sets. Validated by the miner, not here. */
struct UiConfig {
    std::string address;
    std::string poolUrl;
    std::string worker;
    int         threads = 0;
};

// ---------------------------------------------------------------------------
//  The page
// ---------------------------------------------------------------------------
//
//  One document, no external resource of any kind: no font, no script, no
//  stylesheet from anywhere. A miner is run on machines that are not on the
//  internet and on machines whose owner would rather this one did not phone
//  anywhere, and both are right.
static const char* const kWebUiPage = R"HTML(<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>wam-miner</title><style>
:root{--bg:#f6f6f4;--card:#fff;--ink:#1a1a18;--dim:#6b6b66;--line:#e2e2dd;
--ok:#1d7a4d;--bad:#b3261e;--accent:#2b2b28}
@media(prefers-color-scheme:dark){:root{--bg:#161614;--card:#1f1f1d;--ink:#eceae4;
--dim:#9a9a92;--line:#333330;--ok:#5dcaa5;--bad:#f09595;--accent:#eceae4}}
*{box-sizing:border-box}
body{margin:0;padding:24px 16px;background:var(--bg);color:var(--ink);
font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:620px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px}
.stats{display:flex;justify-content:space-between;gap:16px;margin-bottom:22px;flex-wrap:wrap}
.stat .k{font-size:13px;color:var(--dim)}
.stat .v{font-size:24px;font-weight:500}
.ok{color:var(--ok)}.bad{color:var(--bad)}
label{display:block;font-size:13px;color:var(--dim);margin:0 0 5px}
input{width:100%;height:38px;padding:0 10px;font:inherit;font-size:14px;
background:transparent;color:var(--ink);border:1px solid var(--line);border-radius:8px}
input:focus{outline:2px solid var(--accent);outline-offset:-1px}
input[readonly]{opacity:.55}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px}
.row{display:grid;grid-template-columns:2fr 1fr;gap:12px;margin-bottom:12px}
.f{margin-bottom:12px}
.cores{display:flex;align-items:center;gap:6px}
.cores button{width:36px;height:38px;padding:0;font-size:17px}
.cores span{flex:1;text-align:center;font-size:16px;font-weight:500}
button{font:inherit;background:transparent;color:var(--ink);border:1px solid var(--line);
border-radius:8px;cursor:pointer;height:38px;padding:0 14px}
button:hover:not(:disabled){border-color:var(--accent)}
button:disabled{opacity:.4;cursor:default}
.go{display:flex;gap:10px;margin:20px 0 14px}
.go button{flex:1;height:44px;font-size:15px}
#note{font-size:13px;min-height:19px;margin-bottom:6px}
#log{border-top:1px solid var(--line);padding-top:12px;margin-top:4px}
#log .k{font-size:13px;color:var(--dim);margin-bottom:6px}
#lines{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
font-size:12px;line-height:1.75;color:var(--dim);white-space:pre-wrap;word-break:break-word}
</style></head><body><div class="wrap"><div class="card">

<div class="stats">
  <div class="stat"><div class="k">Hashrate</div><div class="v" id="hr">--</div></div>
  <div class="stat"><div class="k">Shares</div><div class="v" id="sh">--</div></div>
  <div class="stat"><div class="k">Connection</div><div class="v" id="cn" style="font-size:15px">--</div></div>
</div>

<div class="f"><label for="addr">Wallet address</label>
  <input id="addr" class="mono" spellcheck="false" autocomplete="off"></div>

<div class="row">
  <div><label for="pool">Pool URL</label><input id="pool" spellcheck="false" autocomplete="off"></div>
  <div><label for="worker">Worker name</label><input id="worker" spellcheck="false" autocomplete="off"></div>
</div>

<div class="row">
  <div><label for="thr">Threads</label>
    <div class="cores">
      <button type="button" id="minus" aria-label="Fewer threads">&minus;</button>
      <span id="thr">-</span>
      <button type="button" id="plus" aria-label="More threads">+</button>
    </div></div>
  <div><label for="maxt">Of</label><input id="maxt" readonly tabindex="-1"></div>
</div>

<div class="go">
  <button type="button" id="go">Start mining</button>
</div>
<div id="note"></div>

<div id="log"><div class="k">Log</div><div id="lines"></div></div>

</div></div><script>
var S={threads:1,max:1,running:false},touched=false;
function $(i){return document.getElementById(i)}
function rate(h){if(!h)return"0 H/s";
 var u=["H/s","kH/s","MH/s","GH/s"],i=0;while(h>=1000&&i<u.length-1){h/=1000;i++}
 return (h<10?h.toFixed(2):h<100?h.toFixed(1):Math.round(h))+" "+u[i]}
function send(path,body,done){
 var x=new XMLHttpRequest();x.open("POST",path,true);
 x.setRequestHeader("X-WAM-UI","1");
 x.setRequestHeader("Content-Type","application/json");
 x.onload=function(){var r={};try{r=JSON.parse(x.responseText)}catch(e){}
  if(done)done(x.status===200,r)};
 x.onerror=function(){if(done)done(false,{})};
 x.send(body?JSON.stringify(body):"{}")}
function draw(s){
 S.max=s.maxThreads||1;
 if(!touched)S.threads=s.threads||S.max;
 S.running=!!s.running;
 $("hr").textContent=rate(s.hashrate);
 $("sh").innerHTML=(s.accepted||0)+' <span class="ok" style="font-size:14px">accepted</span>'+
   ((s.rejected|0)?' <span class="bad" style="font-size:14px">'+s.rejected+' rejected</span>':'');
 $("cn").innerHTML=s.connected?(s.tls?'<span class="ok">TLS</span>':'<span class="bad">plaintext</span>')
   :'<span class="dim">not connected</span>';
 $("thr").textContent=S.threads;$("maxt").value=S.max;
 ["addr","pool","worker"].forEach(function(id){
   if(document.activeElement!==$(id)){
     var v=id==="addr"?s.address:id==="pool"?s.poolUrl:s.worker;
     if(v!==undefined&&$(id).value!==v&&!touched)$(id).value=v}});
 ["addr","pool","worker"].forEach(function(id){$(id).readOnly=S.running});
 $("minus").disabled=S.running||S.threads<=1;
 $("plus").disabled=S.running||S.threads>=S.max;
 $("go").textContent=S.running?"Stop mining":"Start mining";
 if(s.note!==undefined&&!$("note").dataset.sticky)$("note").textContent=s.note;
 var L=s.log||[];$("lines").textContent=L.join("\n")}
function poll(){var x=new XMLHttpRequest();x.open("GET","/api/status",true);
 x.onload=function(){try{draw(JSON.parse(x.responseText))}catch(e){}};x.send()}
$("minus").onclick=function(){if(S.threads>1){S.threads--;touched=true;$("thr").textContent=S.threads;
 $("plus").disabled=false;$("minus").disabled=S.threads<=1}};
$("plus").onclick=function(){if(S.threads<S.max){S.threads++;touched=true;$("thr").textContent=S.threads;
 $("minus").disabled=false;$("plus").disabled=S.threads>=S.max}};
$("go").onclick=function(){
 var n=$("note");n.dataset.sticky="1";n.className="";
 if(S.running){n.textContent="stopping...";send("/api/stop",null,function(){
   n.dataset.sticky="";touched=false;poll()});return}
 n.textContent="starting...";
 send("/api/start",{address:$("addr").value.trim(),poolUrl:$("pool").value.trim(),
  worker:$("worker").value.trim(),threads:S.threads},function(ok,r){
   if(!ok){n.className="bad";n.textContent=r.error||"could not start";
     setTimeout(function(){n.dataset.sticky=""},4000)}
   else{n.dataset.sticky="";touched=false}
   poll()})};
poll();setInterval(poll,2000);
</script></body></html>)HTML";

// ---------------------------------------------------------------------------
//  The server
// ---------------------------------------------------------------------------

class WebUi {
public:
    // Asked for the current state, once per request from the page.
    std::function<UiStatus()> onStatus;
    // Asked to start with these settings. Return false and set the string to
    // refuse; that sentence is what the page shows the user.
    std::function<bool(const UiConfig&, std::string&)> onStart;
    std::function<void()> onStop;

    ~WebUi() { Close(); }

    /** Bind 127.0.0.1:port. Pass 0 for any free port; Port() then says which. */
    bool Start(uint16_t port, std::string& err)
    {
        Close();
        if (!SockStartup()) { err = "the socket library would not start"; return false; }
        m_listener = ListenLoopback(port, m_port, err);
        if (m_listener == kInvalidSock) return false;
        if (!SetNonBlocking(m_listener, true)) {
            err = "could not make the listener non-blocking";
            CloseSock(m_listener);
            m_listener = kInvalidSock;
            return false;
        }
        return true;
    }

    void Close()
    {
        if (m_listener != kInvalidSock) { CloseSock(m_listener); m_listener = kInvalidSock; }
        m_port = 0;
    }

    bool IsOpen() const { return m_listener != kInvalidSock; }
    uint16_t Port() const { return m_port; }

    /**
     * Serve whatever is waiting, and return.
     *
     * Called from the miner's own loop beside the pool poll, so it must never
     * block: at most kPerPoll connections are taken, each is read with a short
     * deadline, answered, and closed. No keep-alive and no second thread --
     * a browser asking once every two seconds does not need either, and a
     * thread here would need a lock around every counter it reads.
     */
    void Poll()
    {
        if (m_listener == kInvalidSock) return;
        for (int i = 0; i < kPerPoll; i++) {
            sock_t peer = AcceptOne(m_listener);
            if (peer == kInvalidSock) return;          // nothing waiting
            SetSockTimeout(peer, SO_RCVTIMEO, 2);
            SetSockTimeout(peer, SO_SNDTIMEO, 2);
            SetNonBlocking(peer, false);
            Serve(peer);
            CloseSock(peer);
        }
    }

private:
    static constexpr int    kPerPoll     = 4;
    static constexpr size_t kMaxRequest  = 8192;   // headers and body together
    static constexpr size_t kMaxBody     = 2048;

    sock_t   m_listener = kInvalidSock;
    uint16_t m_port     = 0;

    static void Send(sock_t s, const std::string& out)
    {
        size_t sent = 0;
        while (sent < out.size()) {
            const long n = SendSome(s, out.data() + sent, out.size() - sent);
            if (n <= 0) return;
            sent += size_t(n);
        }
    }

    static void Reply(sock_t s, const char* status, const char* type,
                      const std::string& body)
    {
        std::string h;
        h += "HTTP/1.1 "; h += status; h += "\r\n";
        h += "Content-Type: "; h += type; h += "\r\n";
        h += "Content-Length: " + std::to_string(body.size()) + "\r\n";
        // No CORS header of any kind, deliberately: a browser must not let
        // another origin read this. And nothing here may be framed or
        // sniffed into something else.
        h += "X-Content-Type-Options: nosniff\r\n";
        h += "X-Frame-Options: DENY\r\n";
        h += "Cache-Control: no-store\r\n";
        h += "Connection: close\r\n\r\n";
        Send(s, h + body);
    }

    static std::string JsonError(const std::string& why)
    {
        return "{\"error\":\"" + json::Escape(why) + "\"}";
    }

    /** Case-insensitive header lookup over the raw head. */
    static std::string Header(const std::string& head, const std::string& name)
    {
        std::string lowHead, lowName = name;
        lowHead.reserve(head.size());
        for (char c : head) lowHead += char(::tolower((unsigned char)c));
        for (char& c : lowName) c = char(::tolower((unsigned char)c));
        size_t at = 0;
        while ((at = lowHead.find("\r\n" + lowName + ":", at)) != std::string::npos) {
            const size_t vs = at + 2 + lowName.size() + 1;
            const size_t ve = head.find("\r\n", vs);
            if (ve == std::string::npos) return std::string();
            std::string v = head.substr(vs, ve - vs);
            size_t b = v.find_first_not_of(" \t");
            size_t e = v.find_last_not_of(" \t");
            return b == std::string::npos ? std::string() : v.substr(b, e - b + 1);
        }
        return std::string();
    }

    /**
     * Is this Host a loopback name?
     *
     * The browser sends the authority the page was opened with, so a site
     * that pointed evil.example.com at 127.0.0.1 would send that name here
     * and its scripts would be same-origin with this server. Refusing any
     * Host that is not a loopback literal is what stops it, and there is no
     * list to keep current: 127.0.0.1, ::1 and the one name every resolver
     * is required to map to them.
     */
    static bool LoopbackHost(const std::string& host)
    {
        if (host.empty()) return false;
        std::string h = host;
        if (!h.empty() && h[0] == '[') {                 // [::1]:8088
            const size_t end = h.find(']');
            if (end == std::string::npos) return false;
            return h.substr(1, end - 1) == "::1";
        }
        const size_t colon = h.rfind(':');
        if (colon != std::string::npos && h.find(':') == colon) h = h.substr(0, colon);
        return h == "127.0.0.1" || h == "localhost" || h == "::1";
    }

    void Serve(sock_t s)
    {
        // ---- read, with a ceiling on everything -------------------------
        std::string buf;
        char chunk[1024];
        size_t headEnd = std::string::npos;
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);

        while (std::chrono::steady_clock::now() < deadline) {
            if (buf.size() > kMaxRequest) {
                Reply(s, "431 Request Header Fields Too Large", "text/plain", "too large\n");
                return;
            }
            if (headEnd == std::string::npos) headEnd = buf.find("\r\n\r\n");
            if (headEnd != std::string::npos) {
                const std::string head = buf.substr(0, headEnd + 2);
                const std::string lenStr = Header(head, "Content-Length");
                size_t want = 0;
                if (!lenStr.empty()) {
                    errno = 0;
                    const long long v = ::strtoll(lenStr.c_str(), nullptr, 10);
                    if (v < 0 || v > (long long)kMaxBody) {
                        Reply(s, "413 Payload Too Large", "application/json",
                              JsonError("that body is larger than this page ever sends"));
                        return;
                    }
                    want = size_t(v);
                }
                if (buf.size() >= headEnd + 4 + want) break;      // whole request in
            }
            const long n = RecvSome(s, chunk, sizeof(chunk));
            if (n == 0) break;
            if (n < 0) {
                if (SockWouldBlock(SockErr()) || SockInterrupted(SockErr())) continue;
                return;
            }
            buf.append(chunk, size_t(n));
        }
        if (headEnd == std::string::npos) return;                 // never finished

        const std::string head = buf.substr(0, headEnd + 2);
        const std::string body = buf.substr(std::min(buf.size(), headEnd + 4));

        // ---- method and path, bounded -----------------------------------
        const size_t sp1 = head.find(' ');
        const size_t sp2 = sp1 == std::string::npos ? sp1 : head.find(' ', sp1 + 1);
        if (sp1 == std::string::npos || sp2 == std::string::npos || sp2 - sp1 > 256) {
            Reply(s, "400 Bad Request", "text/plain", "bad request\n");
            return;
        }
        const std::string method = head.substr(0, sp1);
        std::string path = head.substr(sp1 + 1, sp2 - sp1 - 1);
        const size_t q = path.find('?');
        if (q != std::string::npos) path.erase(q);

        // ---- the two refusals that make loopback mean something ---------
        if (!LoopbackHost(Header(head, "Host"))) {
            Reply(s, "403 Forbidden", "text/plain",
                  "this page is served to this machine only\n");
            return;
        }
        if (method != "GET" && Header(head, "X-WAM-UI").empty()) {
            Reply(s, "403 Forbidden", "application/json",
                  JsonError("a write needs the X-WAM-UI header; another site cannot "
                            "add one without a preflight this server does not answer"));
            return;
        }

        // ---- routes -----------------------------------------------------
        if (method == "GET" && (path == "/" || path == "/index.html")) {
            Reply(s, "200 OK", "text/html; charset=utf-8", kWebUiPage);
            return;
        }
        if (method == "GET" && path == "/api/status") {
            Reply(s, "200 OK", "application/json", StatusJson());
            return;
        }
        if (method == "POST" && path == "/api/stop") {
            if (onStop) onStop();
            Reply(s, "200 OK", "application/json", "{\"ok\":true}");
            return;
        }
        if (method == "POST" && path == "/api/start") {
            UiConfig cfg;
            std::string parseErr;
            json::Value v;
            if (!json::ParseLine(body, v, parseErr) || !v.IsObject()) {
                Reply(s, "400 Bad Request", "application/json",
                      JsonError("that was not an object this page sends"));
                return;
            }
            cfg.address = v["address"].AsString();
            cfg.poolUrl = v["poolUrl"].AsString();
            cfg.worker  = v["worker"].AsString();
            cfg.threads = int(v["threads"].AsInt(0));

            // Lengths, here rather than in the miner, because this is where
            // they arrive. Generous, and still a bound.
            if (cfg.address.size() > 128 || cfg.poolUrl.size() > 256 ||
                cfg.worker.size() > 64) {
                Reply(s, "400 Bad Request", "application/json",
                      JsonError("one of those is longer than any real value"));
                return;
            }

            std::string why = "the miner would not start";
            const bool ok = onStart ? onStart(cfg, why) : false;
            Reply(s, ok ? "200 OK" : "400 Bad Request", "application/json",
                  ok ? std::string("{\"ok\":true}") : JsonError(why));
            return;
        }

        Reply(s, "404 Not Found", "text/plain", "no such page\n");
    }

    std::string StatusJson()
    {
        UiStatus st;
        if (onStatus) st = onStatus();

        std::string j = "{";
        j += "\"running\":";   j += st.running ? "true" : "false";
        j += ",\"connected\":";j += st.connected ? "true" : "false";
        j += ",\"tls\":";      j += st.tls ? "true" : "false";
        j += ",\"hashrate\":" + Number(st.hashrate);
        j += ",\"accepted\":" + std::to_string(st.accepted);
        j += ",\"rejected\":" + std::to_string(st.rejected);
        j += ",\"threads\":"  + std::to_string(st.threads);
        j += ",\"maxThreads\":" + std::to_string(st.maxThreads);
        j += ",\"height\":"   + std::to_string(st.height);
        j += ",\"address\":\"" + json::Escape(st.address) + "\"";
        j += ",\"poolUrl\":\"" + json::Escape(st.poolUrl) + "\"";
        j += ",\"worker\":\""  + json::Escape(st.worker)  + "\"";
        j += ",\"note\":\""    + json::Escape(st.note)    + "\"";
        j += ",\"log\":[";
        for (size_t i = 0; i < st.log.size(); i++) {
            if (i) j += ",";
            j += "\"" + json::Escape(st.log[i]) + "\"";
        }
        j += "]}";
        return j;
    }

    /** A number JSON can carry: never nan or inf, which parse as nothing. */
    static std::string Number(double d)
    {
        if (!(d == d) || d > 1e18 || d < -1e18) return "0";
        char b[32];
        std::snprintf(b, sizeof(b), "%.2f", d);
        return b;
    }
};

} // namespace wam

#endif // WAM_WEBUI_H
