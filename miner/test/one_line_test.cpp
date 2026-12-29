// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  one_line_test.cpp -- a pool's words can be read and cannot be obeyed
// ===========================================================================
//
//  OneLine() stands between what a pool sends and the terminal it is shown in.
//  This hands it the sequences that do harm there, and the text of people who
//  do not write in English, which has to come out as it went in.

#include "../src/util.h"

#include <cstdio>
#include <string>

using wam::OneLine;

static int failed = 0;

static void Check(const char* what, const std::string& in, const std::string& want)
{
    const std::string got = OneLine(in);
    const bool ok = got == want;
    std::printf("  %s  %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) { std::printf("        got  %s\n        want %s\n", got.c_str(), want.c_str()); failed++; }
}

int main()
{
    Check("plain words are not touched", "low difficulty share", "low difficulty share");
    Check("filling the clipboard", "\x1b]52;c;dHdhbTE=\x07", "\\x1b]52;c;dHdhbTE=\\x07");
    Check("clearing the screen", "\x1b[2J\x1b[H", "\\x1b[2J\\x1b[H");
    Check("concealing what follows", "no\x1b[8m", "no\\x1b[8m");
    Check("a line this miner never wrote", "no\r\n10:00:00 accept", "no\\x0d\\x0a10:00:00 accept");
    Check("the same escape in two bytes", "\xc2\x9b" "2J", "\\x9b2J");
    Check("the same escape in one byte", "\x9b" "2J", "\\x9b2J");
    Check("the same escape written too long", "\xe0\x80\x9b[2J", "\\x1b[2J");
    Check("a line turned around", "\xe2\x80\xae" "detcejer", "\\u202edetcejer");
    Check("a line separator", "a\xe2\x80\xa8" "b", "a\\u2028b");
    Check("a zero byte", std::string("a\0b", 3), "a\\x00b");

    Check("Arabic", "\xd8\xb1\xd9\x81\xd8\xb6", "\xd8\xb1\xd9\x81\xd8\xb6");
    Check("Chinese", "\xe6\x8b\x92\xe7\xbb\x9d", "\xe6\x8b\x92\xe7\xbb\x9d");
    Check("four bytes to a character", "\xf0\x9f\x91\x8d", "\xf0\x9f\x91\x8d");
    Check("one letter of an older alphabet", "caf\xe9", "caf\xe9");
    Check("a character cut in half", "\xe6\x8b", "\xe6\\x8b");

    const std::string flood(100000, 'x');
    const std::string shown = OneLine(flood);
    Check("a flood is cut, and said to be", shown.substr(wam::kMaxOneLine), "...[100000 bytes]");

    std::printf("\n  %s\n", failed ? "FAILED" : "all passed");
    return failed ? 1 : 0;
}
