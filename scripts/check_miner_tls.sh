#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_miner_tls.sh -- a published miner speaks TLS, on every platform
# ===========================================================================
#
#      bash scripts/check_miner_tls.sh path/to/wam-miner [more...]
#
#  WHY THIS EXISTS
#
#  On 2026-12-04 the three published v0.1.16 miner archives were measured:
#  0.18 MB on Linux, 0.50 MB on Windows, 0.17 MB on macOS. A statically
#  linked OpenSSL adds about 5.5 MB, so none of them carried one -- and the
#  release announcement said the miner speaks TLS. It did, in the source.
#
#  Three different causes, one per platform, and every one of them was a
#  local decision that looked correct where it was made:
#
#    Linux    package_release.sh set WAM_MINER_TLS=0, to satisfy an ISA
#             guard that was telling the truth about Ubuntu's libcrypto.a
#    Windows  no OpenSSL exists for the mingw cross-toolchain
#    macOS    Homebrew's openssl@3 is keg-only, so the probe found nothing
#             and said so in a log nobody read
#
#  Each platform had something that would have caught its own failure, and
#  nothing asked the question across all three at once. A guard on one
#  platform of three is not a guard: it is three separate opinions, and the
#  release ships whatever they happen to agree on.
#
#  So this is one question asked identically of every binary, from the
#  binary's own mouth, on the machine that will have to run it. It is cheap
#  enough to run everywhere and it needs no network: the miner's --self-test
#  builds a TLS context and tries to load this machine's trust store without
#  connecting to anything.
#
#  WHAT IT PROVES, AND WHAT IT DOES NOT
#
#  It proves the binary was built with TLS and that the machine it is running
#  on can produce trust anchors to verify a pool against. It does not prove a
#  handshake against a real pool -- miner/test/tls_test.cpp does that, on a
#  loopback server with a self-signed certificate, because nothing of ours
#  connects anywhere from a machine we do not own.
#
#  EXIT CODES, this project's convention
#
#      0  every binary named speaks TLS and found a store
#      1  one of them did not -- do not publish it
#      2  the question could not be put: a binary that would not run
# ===========================================================================

set -uo pipefail

GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'

if [ $# -lt 1 ]; then
    printf 'usage: bash scripts/check_miner_tls.sh BINARY [BINARY...]\n' >&2
    exit 2
fi

printf '\n%sa published miner speaks TLS%s\n\n' "$BLD" "$OFF"

bad=0
unasked=0

for bin in "$@"; do
    name="$(basename "$bin")"

    if [ ! -f "$bin" ]; then
        printf '  %s??%s    %-16s is not a file\n' "$YLW" "$OFF" "$name"
        unasked=$((unasked + 1))
        continue
    fi

    out="$("$bin" --self-test --no-colour 2>&1)"
    rc=$?

    if [ "$rc" -ne 0 ]; then
        printf '  %sFAIL%s  %-16s its own self-test failed (exit %d)\n' \
            "$RED" "$OFF" "$name" "$rc"
        printf '%s\n' "$out" | tail -12 | sed 's/^/          /'
        bad=$((bad + 1))
        continue
    fi

    # The miner prints a TLS section at the end of --self-test. Without TLS
    # it says so and still exits 0, because a stranger building on a machine
    # with no OpenSSL has not done anything wrong. A PUBLISHED binary has.
    if printf '%s\n' "$out" | grep -q "built without TLS"; then
        printf '  %sFAIL%s  %-16s built WITHOUT TLS\n' "$RED" "$OFF" "$name"
        printf '          stratum+ssl:// would be refused and every pool\n'
        printf '          connection would be cleartext, while the pages say\n'
        printf '          this miner speaks TLS. Build it with\n'
        printf '          OPENSSL_PREFIX from scripts/build_openssl.sh.\n'
        bad=$((bad + 1))
        continue
    fi

    if ! printf '%s\n' "$out" | grep -q "certificate store"; then
        printf '  %sFAIL%s  %-16s TLS is in it, but no trust store was found\n' \
            "$RED" "$OFF" "$name"
        printf '          A verifying client with no anchors verifies nothing.\n'
        printf '%s\n' "$out" | sed -n '/^TLS$/,$p' | sed 's/^/          /'
        bad=$((bad + 1))
        continue
    fi

    ver="$(printf '%s\n' "$out" | grep -o 'OpenSSL [0-9][^ ]*' | head -1)"
    printf '  %sok%s    %-16s TLS, %s, trust store found\n' \
        "$GRN" "$OFF" "$name" "${ver:-OpenSSL}"
done

printf '\n'
if [ "$bad" -gt 0 ]; then
    printf '  %s%d binary(ies) would ship without working TLS%s\n' "$RED" "$bad" "$OFF"
    printf '  Three platforms go out together or none does.\n\n'
    exit 1
fi
if [ "$unasked" -gt 0 ]; then
    printf '  %s%d binary(ies) could not be asked%s\n' "$YLW" "$unasked" "$OFF"
    printf '  A binary that cannot be asked is not one that passed.\n\n'
    exit 2
fi
printf '  %s%severy miner named speaks TLS and can verify a pool%s\n\n' "$GRN" "$BLD" "$OFF"
exit 0
