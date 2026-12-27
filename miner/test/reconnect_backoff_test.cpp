// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  reconnect_backoff_test.cpp -- a socket that opened is not a session
// ===========================================================================
//
//      g++ -std=c++17 -I../src -o reconnect_backoff_test \
//          reconnect_backoff_test.cpp
//      ./reconnect_backoff_test
//
//  WHY THIS EXISTS
//
//  The miner's I/O loop reset its reconnect delay to one second on any
//  connect that got past TCP and was not refused at mining.authorize. Being
//  accepted is not the same as being served. A pool that accepts the socket
//  and closes it -- restarting, saturated, or having BANNED the address,
//  which the pool in this repository does by closing the socket after
//  accepting it -- was dialled again as fast as TCP allowed, for as long as
//  it kept doing that. And the wait, when there was one, was served only on
//  the paths that FAILED to connect; a drop after a success went straight
//  back to Connect() with no pause at all.
//
//  It is the same failure the auth-refusal branch was written for on
//  2026-09-14, found by the operator of a 500-miner pool who rehearsed
//  against us and had to throttle his own clients. It came through a
//  different door: that branch asks the pool's ANSWER, and a pool that never
//  answers was never asked.
//
//  Reported by mpit, 10 December 2026.
//
//  WHAT IS CHECKED
//
//  ReconnectBackoff, which owns the rule. The control flow around it is in
//  main.cpp and needs a pool; the rule does not, and the rule is what was
//  wrong. Four copies of `delay = min(delay * 2, 60000)` is how a rule gets
//  one copy wrong, so there is now one.
// ===========================================================================

#include <cstdio>
#include <cstdint>
#include <string>

#include "stratum.h"

using namespace wam;

static int checks   = 0;
static int failures = 0;

static void Ok(bool cond, const std::string& what)
{
    checks++;
    if (cond) { std::printf("  ok    %s\n", what.c_str()); return; }
    failures++;
    std::printf("  FAIL  %s\n", what.c_str());
}

int main()
{
    std::printf("\nreconnect_backoff_test\n\n");

    // ---- the first attempt of a run waits for nothing -------------------
    {
        ReconnectBackoff b;
        Ok(b.Immediate(), "a miner just started dials without waiting");
        Ok(b.Delay() == ReconnectBackoff::kFirstDelayMs,
           "and its first delay is the shortest one");
    }

    // ---- THE FAULT: a pool that accepts and drops ------------------------
    {
        // Ten reconnects, each session lasting a second, which is what an
        // accept-then-close looks like from the miner's side.
        ReconnectBackoff b;
        int64_t last = 0;
        for (int i = 0; i < 10; i++) {
            b.SessionEnded(1000);
            last = b.Delay();
        }
        Ok(!b.Immediate(),
           "a pool that accepts and closes is NOT dialled immediately");
        Ok(last == ReconnectBackoff::kMaxDelayMs,
           "and ten such drops reach the ceiling, not one second: " +
           std::to_string(last) + "ms");
    }

    // ---- a session that worked earns a reset -----------------------------
    {
        ReconnectBackoff b;
        for (int i = 0; i < 6; i++) b.ConnectFailed();   // the pool was down
        Ok(b.Delay() > ReconnectBackoff::kFirstDelayMs,
           "six failed connects back off");

        b.SessionEnded(ReconnectBackoff::kGoodSessionMs);
        Ok(b.Delay() == ReconnectBackoff::kFirstDelayMs,
           "and a session that lasted long enough resets the delay");
        Ok(b.Immediate(),
           "and the next attempt after it does not wait");
    }

    // ---- the boundary ----------------------------------------------------
    {
        ReconnectBackoff b;
        b.SessionEnded(ReconnectBackoff::kGoodSessionMs - 1);
        Ok(!b.Immediate() && b.Delay() > ReconnectBackoff::kFirstDelayMs,
           "one millisecond short of a good session does not reset it");
    }
    {
        ReconnectBackoff b;
        b.SessionEnded(ReconnectBackoff::kGoodSessionMs);
        Ok(b.Immediate(), "and exactly long enough does");
    }

    // ---- a refused address still backs off -------------------------------
    {
        // The 2026-09-14 fix must survive this change: a mistyped address is
        // a pool that answers, and answering is not being served either.
        ReconnectBackoff b;
        int64_t prev = b.Delay();
        bool rising = true;
        for (int i = 0; i < 8; i++) {
            b.AuthRefused();
            if (b.Delay() < prev) rising = false;
            prev = b.Delay();
        }
        Ok(rising && prev == ReconnectBackoff::kMaxDelayMs,
           "a refused address still climbs to the ceiling");
        Ok(!b.Immediate(), "and never dials without waiting");
    }

    // ---- the ceiling holds -----------------------------------------------
    {
        ReconnectBackoff b;
        for (int i = 0; i < 200; i++) b.ConnectFailed();
        Ok(b.Delay() == ReconnectBackoff::kMaxDelayMs,
           "two hundred failures do not overflow the delay: " +
           std::to_string(b.Delay()) + "ms");
    }

    // ---- what the rule must NOT become -----------------------------------
    {
        // A miner that gives up is worse than a miner that waits. The
        // ceiling is a minute: a pool that comes back must be found again
        // without anybody restarting the miner.
        Ok(ReconnectBackoff::kMaxDelayMs <= 60000,
           "the longest wait is a minute, so a pool that returns is found");
        Ok(ReconnectBackoff::kGoodSessionMs >= 10000,
           "and a 'good' session is long enough to mean something");
    }

    std::printf("\n  %d checks, %d failure(s)\n\n", checks, failures);
    return failures ? 1 : 0;
}
