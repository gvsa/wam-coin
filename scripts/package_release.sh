#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  package_release.sh -- build portable binaries and checksum them
# ===========================================================================
#
#      bash scripts/package_release.sh [--version v0.1.0]
#      bash scripts/package_release.sh [--arch aarch64] [--version v0.1.0]
#
#  Produces, under out/release/:
#
#      wam-coin-<version>-x86_64-linux-gnu.tar.gz   node, cli, tools, wallet
#      wam-miner-<version>-x86_64-linux-gnu.tar.gz  the reference miner
#      wam-coin-<version>-aarch64-linux-gnu.tar.gz  (with --arch aarch64)
#      wam-miner-<version>-aarch64-linux-gnu.tar.gz (with --arch aarch64)
#      SHA256SUMS                                   for both
#
#  PORTABILITY IS THE WHOLE POINT
#  ------------------------------
#  The development build uses `-march=native`, which compiles for exactly the
#  CPU doing the building. That is right for a machine that mines for itself
#  and catastrophic for a release: a binary built on a 2024 laptop with AVX-512
#  dies with SIGILL on anything older, and the miner who downloaded it has no
#  idea why. RandomX is built the same way by default (ARCH=native).
#
#  So the release build compiles RandomX and the miner again, from scratch,
#  against the plain x86-64 baseline. Nothing is lost by this: RandomX detects
#  AES, AVX2 and the rest at *runtime* through randomx_get_flags(), so a
#  generic binary still uses every instruction the host actually has.
#
#  WHAT THIS IS NOT
#  ----------------
#  These are not reproducible builds. Two people running this script will get
#  binaries that differ, and the checksums below prove only that a download
#  arrived intact -- not that it corresponds to this source. Reproducibility
#  needs a pinned toolchain (Guix, as Bitcoin Core does), and until that exists
#  the release notes say so rather than implying a guarantee nobody can check.
# ===========================================================================

set -euo pipefail

# A SCRIPT THAT DIES UNDER set -e MUST SAY WHERE, OR IT SAYS NOTHING AT ALL.
#
# On 2026-10-29 this printed its way happily down to
#
#     ok    wallet        carries 17 library/libraries of its own
#
# and then exited 1 with not one further word, in a release job that had
# already spent twenty-one minutes. `set -e` kills the shell on any
# unchecked non-zero status and prints nothing by design, so the log ends
# mid-sentence and the next move is to guess -- which is how the previous
# hour went.
#
# Every die() in this file explains itself. This is for the failures that
# are not a die(): a cp that found no directory, a test that came out false
# at the end of a && chain, a tool that is not installed. It names the line
# and the command, which is all anybody needs.
trap 'rc=$?; printf "\n  \033[31mFAIL\033[0m  package_release.sh stopped at line %s\n        command: %s\n        exit:    %d\n\n" \
      "$LINENO" "$BASH_COMMAND" "$rc" >&2' ERR

# An interpreter that is actually Python: `python3` on Windows is a
# Microsoft Store stub that runs nothing and exits 49.
SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
. "$SCRIPTS_DIR/lib/python.sh" || exit 2
. "$SCRIPTS_DIR/lib/shared_deps.sh"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"

# Look in this repository first, then in ~/wam.
#
# HERE and REPO are computed on the two lines above and were then ignored in
# favour of $HOME/wam -- correct on exactly one machine, the laptop this was
# written on. Cloned to /opt/wam on the release server it failed with
#
#     error: missing /root/wam/build/wam-core/src/wamd
#
# naming a path the operator never chose. fetch-upstream.sh builds into
# <repo>/build, so the repository already knows where its own tree is. The
# $HOME fallback stays for anyone with a tree built the old way.
#
# Same defect, same fix, as miner/build.sh. A path written from memory of
# where something lives, in a file that could have asked.
for base in "$REPO/build" "$HOME/wam/build"; do
    if [ -d "$base/wam-core" ]; then
        BUILD_BASE="$base"
        break
    fi
done
BUILD_BASE="${BUILD_BASE:-$REPO/build}"

VERSION="${VERSION:-}"
TREE="${TREE:-$BUILD_BASE/wam-core}"
WORK="${WORK:-$BUILD_BASE/release}"
OUT="${OUT:-$REPO/out/release}"
JOBS="${JOBS:-$(nproc)}"
TARGET_ARCH="${TARGET_ARCH:-}"

while [ $# -gt 0 ]; do
    case "$1" in
        --arch)    TARGET_ARCH="${2:-}"; shift 2 ;;
        --arch=*)  TARGET_ARCH="${1#--arch=}"; shift 1 ;;
        --version) VERSION="$2"; shift 2 ;;
        *) printf 'unknown argument: %s\n' "$1" >&2; exit 2 ;;
    esac
done

if [ -z "$TARGET_ARCH" ]; then
    case "${HOST:-}" in
        aarch64-linux-gnu) TARGET_ARCH="aarch64" ;;
        x86_64-pc-linux-gnu|x86_64-linux-gnu|"") TARGET_ARCH="x86_64" ;;
        *) printf 'unsupported HOST: %s\n' "$HOST" >&2; exit 2 ;;
    esac
fi

case "$TARGET_ARCH" in
    x86_64)
        PLATFORM="x86_64-linux-gnu"
        HOST_TRIPLET="x86_64-pc-linux-gnu"
        CROSS_PREFIX=""
        RX_ARCH="x86-64"
        OSSL_TARGET="linux"
        PORTABLE_FLAGS="-O3 -mtune=generic"
        NOTE_PLATFORM="linux"
        ;;
    aarch64|arm64)
        TARGET_ARCH="aarch64"
        PLATFORM="aarch64-linux-gnu"
        HOST_TRIPLET="aarch64-linux-gnu"
        CROSS_PREFIX="aarch64-linux-gnu-"
        RX_ARCH="armv8-a"
        OSSL_TARGET="linux-aarch64"
        PORTABLE_FLAGS="-O3 -march=armv8-a"
        NOTE_PLATFORM="linux-arm64"
        ;;
    *)
        printf 'unsupported target architecture: %s (expected x86_64 or aarch64)\n' "$TARGET_ARCH" >&2
        exit 2
        ;;
esac

HOST_ARCH="$(uname -m)"
IS_CROSS=0
[ "$TARGET_ARCH" != "$HOST_ARCH" ] && IS_CROSS=1

[ -n "$VERSION" ] || VERSION="v0.1.0-$(date -u +%Y%m%d)"

fail() { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }
ok()   { printf '  \033[32mok\033[0m    %s\n' "$*"; }
step() { printf '\n\033[1m%s\033[0m\n' "$*"; }

echo "=================================================================="
echo " Packaging WAM Coin $VERSION for $PLATFORM"
echo "=================================================================="

# ---------------------------------------------------------------------------
step "1. the node binaries"

NODE_BINS=(wamd wam-cli wam-tx wam-util wam-wallet)
for b in "${NODE_BINS[@]}"; do
    [ -x "$TREE/src/$b" ] || fail "missing $TREE/src/$b -- run ./install.sh --build-only first"
done
# The GUI is optional, and its absence is not an error.
#
# install.sh builds --without-gui on purpose. Adding Qt would pull X11,
# fontconfig, freetype, harfbuzz, dbus and thirty more shared libraries into a
# package that was just cut from seventeen dependencies to two -- and a person
# reviewing a testnet on a headless VPS has no use for a window.
#
# Refusing to package because a component nobody asked for is missing is the
# script deciding for the operator. It now packages what exists and says what
# did not.
HAVE_GUI=0
if [ -x "$TREE/src/qt/wam-qt" ]; then
    HAVE_GUI=1
    ok "found ${#NODE_BINS[@]} programs, the wallet, and the GUI"
else
    ok "found ${#NODE_BINS[@]} programs and the wallet"
    printf '  \033[33mnote\033[0m  no GUI in this build (--without-gui). The node, CLI and\n'
    printf '        miner are packaged; scripts/build_qt.sh builds the GUI if wanted.\n'
fi

# Bitcoin Core's configure does not add -march, so these are already portable.
# Assert it rather than assume it: a stray CXXFLAGS in someone's environment
# would produce a release that crashes on half the machines that download it.
if grep -qE '^CXXFLAGS.*-march=' "$TREE/config.log" 2>/dev/null; then
    fail "the node was configured with -march=. Reconfigure without it before releasing."
fi
ok "node build carries no -march= flag"

# ---------------------------------------------------------------------------
step "2. RandomX, rebuilt for the baseline"

RX_SRC="${RX_SRC:-$BUILD_BASE/randomx}"
[ -d "$RX_SRC" ] || fail "RandomX sources not found at $RX_SRC"

RX_BUILD="$WORK/randomx-$TARGET_ARCH"
# Always asked of make, which rebuilds what is older than its source. This ran
# only when no library was there, so a machine that had packaged a release in
# August linked that August's library in December -- built before the assembly
# carried its stack note -- and the v0.1.17 miner shipped with an executable
# stack that v0.1.13 to v0.1.16 did not have.
mkdir -p "$RX_BUILD"
if [ "$IS_CROSS" = "1" ]; then
    RX_CMAKE_ARGS=(
        -DCMAKE_SYSTEM_NAME=Linux
        -DCMAKE_SYSTEM_PROCESSOR="$TARGET_ARCH"
        -DCMAKE_C_COMPILER="${CROSS_PREFIX}gcc"
        -DCMAKE_CXX_COMPILER="${CROSS_PREFIX}g++"
    )
else
    RX_CMAKE_ARGS=()
fi
(
    cd "$RX_BUILD"
    cmake "$RX_SRC" -DARCH="$RX_ARCH" -DCMAKE_BUILD_TYPE=Release "${RX_CMAKE_ARGS[@]}" > /tmp/wam_rx_cmake.log 2>&1 \
        || { tail -20 /tmp/wam_rx_cmake.log; exit 1; }
    make -j"$JOBS" randomx > /tmp/wam_rx_make.log 2>&1 \
        || { tail -20 /tmp/wam_rx_make.log; exit 1; }
) || fail "could not build a portable RandomX -- see /tmp/wam_rx_make.log"
[ -f "$RX_BUILD/librandomx.a" ] || fail "the portable RandomX build produced no library"
ok "librandomx.a  ARCH=$RX_ARCH, not native"

# ---------------------------------------------------------------------------
step "3. the miner, rebuilt for the baseline"

# THIS IS WHERE TLS LEFT THE PUBLISHED BINARY, AND WHERE IT COMES BACK.
#
# TLS arrived in the miner's SOURCE in v0.1.15 and reached no published
# binary at all. Two gates refused it, and both of them were right.
#
# The first: left to itself, miner/build.sh finds the runner's OpenSSL
# headers and links -lssl -lcrypto -- correct for a person building on their
# own machine, wrong for a published one.
#
#     FAIL  wam-miner    asks for: libcrypto.so.3 libssl.so.3
#
# Linking Ubuntu's archives statically answered that and was refused by the
# second gate:
#
#     wam-miner    922 above    WILL CRASH on a CPU without AVX-512
#                  kmovb %k1,%r14d
#
# Ubuntu's libcrypto.a carries AVX-512 behind OpenSSL's own CPUID dispatch,
# so the binary would not actually have crashed -- measured with every
# capability masked off. But check_isa_baseline.sh reads instructions in the
# file and cannot see a jump that asks the CPU first, which is exactly why it
# is trusted, and it was not taught an exception under release pressure.
#
# So this file set WAM_MINER_TLS=0 and said what it would take to do it
# properly: "an OpenSSL built from pinned, signature-verified source with
# no-asm, which has no AVX-512 to find."
#
# That is scripts/build_openssl.sh, and it is what runs now. One pinned
# tarball, hash-checked before it is unpacked, built static and no-asm for
# all three platforms from the same source. Measured on 2026-12-04:
#
#     check_isa_baseline.sh    0 above, "runs on any x86-64"
#     ldd                      no libssl, no libcrypto, base system only
#     tls_test                 5 passed, self-signed and wrong-name refused
#
# Both gates pass on the truth rather than on an exception, and the Windows
# and macOS builds link the same library from the same tarball -- which is
# the whole point. A platform that silently shipped without TLS is how this
# started.
OSSL_PREFIX="$(BUILD_DIR="$WORK" JOBS="$JOBS" \
    bash "$REPO/scripts/build_openssl.sh" --target "$OSSL_TARGET" \
    2> /tmp/wam_openssl_release.log | tail -1)"
[ -n "$OSSL_PREFIX" ] && [ -f "$OSSL_PREFIX/lib/libssl.a" ] \
    || { tail -25 /tmp/wam_openssl_release.log
         fail "the pinned OpenSSL did not build -- see /tmp/wam_openssl_release.log"; }
ok "OpenSSL       $(basename "$OSSL_PREFIX"), static, no-asm"

MINER_OUT="$WORK/wam-miner-$TARGET_ARCH"
MINER_RUN_TEST=1
[ "$IS_CROSS" = "1" ] && MINER_RUN_TEST=0

CXX="${CROSS_PREFIX}g++" \
RANDOMX_INCLUDE="$RX_SRC/src" \
RANDOMX_LIB="$RX_BUILD/librandomx.a" \
CXXFLAGS="$PORTABLE_FLAGS" \
OPENSSL_PREFIX="$OSSL_PREFIX" \
WAM_MINER_TLS=1 \
WAM_MINER_TLS_STATIC=1 \
RUN_SELF_TEST="$MINER_RUN_TEST" \
OUT="$MINER_OUT" \
    bash "$REPO/miner/build.sh" > /tmp/wam_miner_release.log 2>&1 \
    || { tail -25 /tmp/wam_miner_release.log; fail "the portable miner build failed"; }
ok "wam-miner     built with $PORTABLE_FLAGS"

# ASSERTED, NOT ASSUMED, AND NOW IN THE OPPOSITE DIRECTION.
#
# This check used to prove TLS was ABSENT. It proves it is present and static,
# because the failure this release exists to end is a platform shipping
# without it while every page says the miner speaks it. A build that quietly
# fell back to no-TLS must stop the packaging here, not be discovered by
# somebody measuring an archive a fortnight later.
grep -q "OpenSSL linked statically" /tmp/wam_miner_release.log \
    || { tail -25 /tmp/wam_miner_release.log
         fail "the release miner did not link OpenSSL statically. It would ship
     without TLS, or asking a downloader for a library it does not carry."; }
ok "TLS           in the published binary, statically linked"

if [ "$IS_CROSS" = "0" ]; then
    "$MINER_OUT" --self-test --no-colour > /tmp/wam_miner_selftest.log 2>&1 \
        || { tail -20 /tmp/wam_miner_selftest.log; fail "the release miner fails its own self-test"; }
    ok "self-test     passed on the release binary"
else
    printf '  \033[33mnote\033[0m  cross-build (%s): skipping --self-test on %s host (run on ARM64 hardware)\n' "$PLATFORM" "$HOST_ARCH"
fi

# AND THE SAME QUESTION THE OTHER TWO PLATFORMS ARE ASKED.
#
# The grep above proves the BUILD LOG said OpenSSL was linked statically.
# This asks the BINARY, in the words it uses about itself, and it is the
# identical check the Windows and macOS runners make on theirs. Three
# platforms answering one question is the thing that was missing when all
# three shipped without TLS for different reasons and nothing compared them.
if [ "$IS_CROSS" = "0" ]; then
    bash "$REPO/scripts/check_miner_tls.sh" "$MINER_OUT" > /tmp/wam_miner_tls.log 2>&1 \
        || { cat /tmp/wam_miner_tls.log
             fail "the release miner does not speak TLS, or found no trust store"; }
    ok "TLS           proven on the binary, not inferred from its size"
else
    printf '  \033[33mnote\033[0m  cross-build (%s): skipping runtime check_miner_tls.sh on %s host\n' "$PLATFORM" "$HOST_ARCH"
fi

# ---------------------------------------------------------------------------
step "4. assembling"

rm -rf "$WORK/stage" && mkdir -p "$WORK/stage"
mkdir -p "$OUT"

NODE_DIR="$WORK/stage/wam-coin-$VERSION/bin"
MINER_DIR="$WORK/stage/wam-miner-$VERSION"

# THE GRAPHICAL WALLET SHIPS ON ITS OWN, AND THE REASON IS THE SIZE.
#
# wam-qt is about 20 MB stripped, against roughly 5 MB for the whole node
# package. Putting it in bin/ beside wamd -- which is what this script used to
# do -- makes every person who wants a node, a seed or a miner download four
# times as much for a window they will never open. The founder asked for it in
# a file of its own before v0.1.10 and it is the first thing he checked when
# the wallet was finally built.
WALLET_DIR="$WORK/stage/wam-qt-$VERSION"
mkdir -p "$NODE_DIR" "$MINER_DIR"

for b in "${NODE_BINS[@]}"; do
    cp "$TREE/src/$b" "$NODE_DIR/"
done
if [ "$HAVE_GUI" = "1" ]; then
    mkdir -p "$WALLET_DIR/bin"
    cp "$TREE/src/qt/wam-qt" "$WALLET_DIR/bin/"
fi
cp "$MINER_OUT" "$MINER_DIR/wam-miner"

# Debug symbols are most of the size and none of the use. 339 MB -> ~30 MB.
"${CROSS_PREFIX}strip" "$NODE_DIR"/* "$MINER_DIR"/wam-miner 2>/dev/null || true
[ "$HAVE_GUI" = "1" ] && "${CROSS_PREFIX}strip" "$WALLET_DIR/bin/wam-qt" 2>/dev/null || true
ok "stripped      symbols removed"

# THE WALLET CARRIES ITS LIBRARIES, THE SAME WAY THE NODE DOES.
#
# The node swallows boost, libevent and sqlite whole, because depends builds
# those as static archives. It cannot do that with the X11 stack: upstream's
# depends/packages/libxcb.mk sets --disable-static, so libxcb, libxkbcommon,
# fontconfig, freetype and the rest are shared objects by that project's own
# decision, and wam-qt links them from depends and then sails without them.
#
# On 2026-10-29 the release build said so, at the last gate, after
# twenty-eight minutes:
#
#     FAIL  wam-qt  asks for: libfontconfig.so.1 libfreetype.so.6
#                   libxcb-icccm.so.4 ... libxkbcommon.so.0     (17 of them)
#
# Allowing those seventeen by name in check_shared_deps.sh was the short
# answer and probably even defensible -- a machine with no libxcb cannot draw
# a window for any program. It is still an exception, and an exception is a
# hole that grows without anybody deciding, which is how --disable-zmq lived
# in three build scripts for a year.
#
# So they travel in the archive, beside the binary, and wam-qt is given an
# RPATH of $ORIGIN/../lib so it finds them wherever the user unpacks it. The
# rule keeps no list of names: ask a stranger for nothing but glibc.
if [ "$HAVE_GUI" = "1" ]; then
    DEPENDS_LIB="$TREE/depends/$HOST_TRIPLET/lib"
    if carry_libs "$WALLET_DIR/bin/wam-qt" "$DEPENDS_LIB" "$WALLET_DIR/lib"; then
        CARRIED_N="$(find "$WALLET_DIR/lib" -name '*.so*' -type f 2>/dev/null | wc -l)"
        ok "wallet        carries $CARRIED_N library/libraries of its own"
    else
        die "wam-qt needs libraries that are not in $DEPENDS_LIB, so the
          wallet would ask a stranger's machine for them. Nothing is kept.
          This is the failure v0.1.12 shipped with; see scripts/lib/shared_deps.sh."
    fi
fi

for f in COPYING README.md WHITEPAPER.md SECURITY.md; do
    [ -f "$REPO/$f" ] && cp "$REPO/$f" "$WORK/stage/wam-coin-$VERSION/"
done
cp "$REPO/COPYING" "$REPO/miner/README.md" "$MINER_DIR/" 2>/dev/null || true

# The notes for all three platforms are written by one script, and the node's
# names the wallet's file, so a reader who wants a window knows where it is.
NOTE_GUI=""
if [ "$HAVE_GUI" = "1" ]; then
    NOTE_GUI="--with-gui"
    cp "$REPO/COPYING" "$WALLET_DIR/" 2>/dev/null || true

    # It needs nothing installed: what it links that a bare glibc system lacks
    # was just put in lib/ beside it, and check_shared_deps.sh refuses the
    # release below if anything is left over.
    bash "$REPO/scripts/release_note.sh" --platform "$NOTE_PLATFORM" --version "$VERSION" \
        --part wallet > "$WALLET_DIR/README.txt" \
        || fail "release_note.sh failed for the wallet"
fi

bash "$REPO/scripts/release_note.sh" --platform "$NOTE_PLATFORM" --version "$VERSION" \
    $NOTE_GUI > "$WORK/stage/wam-coin-$VERSION/RELEASE.txt" \
    || fail "release_note.sh failed"

# ---------------------------------------------------------------------------
# What will this actually need on a machine that is not this one?
#
# A binary copied to a clean Ubuntu box died with
#
#     error while loading shared libraries: libevent_pthreads-2.1.so.7
#
# which a downloader cannot read as "install one package". The build had been
# linking ZMQ -- a feature nothing here uses -- and that alone pulled in twelve
# libraries including the whole of Kerberos.
#
# So the packager now reads its own output and writes the answer into the
# tarball. Anything appearing here that is not libevent or libsqlite3 is a
# dependency that crept back in, and it is visible at package time rather than
# on a stranger's machine.
step "4b. runtime dependencies"

BASE_LIBS='linux-vdso|ld-linux|libc\.so|libm\.so|libgcc_s|libstdc\+\+|libpthread|libdl|librt|libanl|libresolv'
# `|| true`, and this one is the clearest case of the three. An empty NEEDED
# is the SUCCESS message four lines down -- "no dependencies beyond the C
# library -- this runs anywhere" -- and grep exits 1 when it filters
# everything away, so under pipefail the script died exactly when the answer
# was the one this whole release exists to produce. Third time today: the Qt
# sonames, the glibc symbol floor, and now this. One shape, three places, and
# every one of them fired on good news.
if [ "$IS_CROSS" = "0" ]; then
    NEEDED="$(ldd "$WORK/stage/wam-coin-$VERSION/bin/wamd" 2>/dev/null \
              | awk '/=>/ {print $1}' | grep -vE "$BASE_LIBS" | sort -u || true)"
else
    NEEDED="$(readelf -d "$WORK/stage/wam-coin-$VERSION/bin/wamd" 2>/dev/null \
              | sed -n 's/.*(NEEDED).*Shared library: \[\(.*\)\].*/\1/p' \
              | grep -vE "$BASE_LIBS" | sort -u || true)"
fi

if [ -z "$NEEDED" ]; then
    ok "no dependencies beyond the C library -- this runs anywhere"
else
    printf '  needs, beyond a bare glibc system:\n'
    printf '%s\n' "$NEEDED" | sed 's/^/    /'
    # Anything unexpected is loud. Twelve of these were shipping silently.
    UNEXPECTED="$(printf '%s\n' "$NEEDED" | grep -vE 'libevent|libsqlite3' || true)"
    if [ -n "$UNEXPECTED" ]; then
        printf '\n  \033[33mwarn\033[0m  unexpected dependencies, each one a package the\n'
        printf '        downloader must already have:\n'
        printf '%s\n' "$UNEXPECTED" | sed 's/^/          /'
        printf '        Was a feature enabled by accident?\n'
    fi
fi

# ---------------------------------------------------------------------------
step "4c. will it start on the oldest system we promise?"

# The library *names* above are only half the question. A binary can link
# exactly the right libraries and still refuse to start, because it was
# compiled against a newer libstdc++ or glibc than the target has: the loader
# needs specific symbol versions, not just the file.
#
# This is not hypothetical. The first release was built on 24.04 and required
# GLIBCXX_3.4.32, which is GCC 14. Ubuntu 22.04 tops out at 3.4.30, so it did
# not start there at all -- while the file it shipped with cheerfully claimed
# "Ubuntu 22.04 / 24.04". Nobody noticed because it was only ever run on the
# machine that built it and on a server of the same version.
#
# The floor is glibc 2.35 / GLIBCXX_3.4.30: Ubuntu 22.04 LTS, which is what
# most providers still hand you by default. Measured, not asserted, and a
# build that exceeds it stops here rather than on a stranger's machine.
BASELINE_GLIBC="2.35"
BASELINE_GLIBCXX="3.4.30"

vermax() { tr ' ' '\n' | sed 's/^[A-Z_]*_//' | sort -V | tail -1; }

# EVERY BINARY THAT SHIPS, NOT ONE OF THEM.
#
# This read bin/wamd and nothing else. The miner was never examined, and when
# the graphical wallet moved into an archive of its own on 2026-09-27 it left
# the only file this check looked at -- so a wallet that cannot start on the
# oldest system we promise would have shipped without a word. The GUI is the
# likeliest one to fail it: it links Qt, and Qt is where a newer symbol
# requirement comes from.
#
# The worst requirement across all of them decides, because a release is only
# as portable as the file a person happens to run.
PORT_BINS=""
for b in "$WORK/stage/wam-coin-$VERSION/bin"/*; do
    [ -f "$b" ] && PORT_BINS="$PORT_BINS $b"
done
[ -f "$MINER_DIR/wam-miner" ] && PORT_BINS="$PORT_BINS $MINER_DIR/wam-miner"
if [ "$HAVE_GUI" = "1" ] && [ -f "$WALLET_DIR/bin/wam-qt" ]; then
    PORT_BINS="$PORT_BINS $WALLET_DIR/bin/wam-qt"
fi

REQ_GLIBC=0; REQ_GLIBCXX=0
for b in $PORT_BINS; do
    # `|| true` on all three, for the same reason the Qt line above needed it:
    # grep exits 1 on no match, pipefail carries it, set -e kills the shell.
    # The `${bg:-0}` defaults say plainly that the author expected an empty
    # answer to be possible -- a binary with no versioned GLIBCXX symbol is an
    # ordinary thing -- and the script would have died before reaching them.
    # Latent only because every binary here happens to be C++; the first C one
    # would have found it the hard way, in a release.
    bsyms="$("${CROSS_PREFIX}objdump" -T "$b" 2>/dev/null \
             | grep -oE 'GLIBCXX_[0-9.]+|GLIBC_[0-9.]+' | sort -u || true)"
    bg="$(printf '%s\n' "$bsyms" | grep '^GLIBC_'   | vermax || true)"; bg="${bg:-0}"
    bx="$(printf '%s\n' "$bsyms" | grep '^GLIBCXX_' | vermax || true)"; bx="${bx:-0}"
    printf '  %-14s glibc %-8s GLIBCXX %s\n' "$(basename "$b")" "$bg" "$bx"
    [ "$(printf '%s\n%s\n' "$bg" "$REQ_GLIBC"   | sort -V | tail -1)" = "$bg" ] && REQ_GLIBC="$bg"
    [ "$(printf '%s\n%s\n' "$bx" "$REQ_GLIBCXX" | sort -V | tail -1)" = "$bx" ] && REQ_GLIBCXX="$bx"
done

# `sort -V | head -1` picking the baseline means the requirement is <= it.
newer_than() { [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | head -1)" != "$1" ]; }

PORTABLE=1
if newer_than "$REQ_GLIBC" "$BASELINE_GLIBC"; then
    PORTABLE=0
    printf '  \033[31mfail\033[0m  needs glibc %s; the baseline is %s\n' \
           "$REQ_GLIBC" "$BASELINE_GLIBC"
fi
if newer_than "$REQ_GLIBCXX" "$BASELINE_GLIBCXX"; then
    PORTABLE=0
    printf '  \033[31mfail\033[0m  needs GLIBCXX_%s; the baseline is %s\n' \
           "$REQ_GLIBCXX" "$BASELINE_GLIBCXX"
fi

if [ "$PORTABLE" = "0" ]; then
    printf '\n  This build will not start on Ubuntu 22.04. It is not a flag that\n'
    printf '  can be added -- the compiler on this machine is too new. Build it\n'
    printf '  on 22.04, or let the release workflow do it (it runs there for\n'
    printf '  exactly this reason).\n\n'
    fail "the binary is not portable to the oldest system this release claims"
fi
ok "glibc <= $BASELINE_GLIBC (needs $REQ_GLIBC), GLIBCXX <= $BASELINE_GLIBCXX (needs $REQ_GLIBCXX)"

# THE OTHER HALF OF PORTABILITY, WHICH THIS GATE COULD NEVER HAVE SEEN.
#
# Everything above reads symbol versions out of objdump -T. That is a real
# check and it passed on every release -- including the ones that could not
# start. DT_NEEDED is not a symbol version, so no amount of running the code
# above would ever have noticed that wamd asks a stranger's machine for
# libevent-2.1.so.7, or that wam-qt asks for that and five Qt libraries.
#
# Jeeves found it on 2026-10-18 by downloading v0.1.12 onto Ubuntu 26, which
# is the most expensive way for this project to learn anything.
printf '\n'
if ! bash "$REPO/scripts/check_shared_deps.sh" $PORT_BINS; then
    fail "a shipped binary links a library it does not carry. Build through
      scripts/build_linux.sh, which runs depends the way the Windows and
      macOS builds already do."
fi

# And none of them asks for an executable stack. The sweep asks that of what has
# already been published, and answers "could not check" on a machine without
# readelf -- which is where the sweep is run.
if ! bash "$REPO/scripts/check_binary_hardening.sh" $PORT_BINS; then
    fail "a shipped binary asks for an executable stack, or could not be read"
fi

# The tarball says what it needs, in the file people open first -- and it says
# it from measurement. A hand-written compatibility line is a claim nobody
# rechecks; this one cannot be wrong without the build failing above.
#
# IT WAS WRONG ANYWAY, UNTIL 2026-10-18. This file listed glibc and libstdc++,
# called itself measured, and was read by people deciding whether the download
# would run -- while wamd also loaded libevent and sqlite from the system. It
# measured one thing honestly and presented it as the whole answer. So the
# sonames are read out too now, and if the gate above ever has to allow one,
# the person opening this file learns it from the same place.
NODE_SONAMES="$(for b in "$WORK/stage/wam-coin-$VERSION/bin"/*; do
                    [ -f "$b" ] && readelf -d "$b" 2>/dev/null
                done | sed -n 's/.*Shared library: \[\(.*\)\].*/\1/p' \
                | sort -u | tr '\n' ' ')"

cat > "$WORK/stage/wam-coin-$VERSION/DEPENDENCIES.txt" <<DEPS
WAM Coin $VERSION -- what this needs to run
===========================================

Measured from this exact binary, not assumed:

    glibc     $REQ_GLIBC or newer
    libstdc++  GLIBCXX_$REQ_GLIBCXX or newer  (GCC 12 and up)

    it loads: $NODE_SONAMES

That is Ubuntu 22.04 LTS or newer, Debian 12 or newer, and anything of a
similar age. If your system is older than that, build from source -- no flag
on this binary will make it start.

The node carries its own libraries. boost, libevent, sqlite and ZeroMQ are
built from source into the binary, so there is nothing to install and no
package name to look up: the list above is the whole of what it loads from
your system, and it is the C library and its companions.

That changed in v0.1.13. Until v0.1.12 this file told you to run

    sudo apt-get install -y libevent-2.1-7t64 libsqlite3-0

because the binary really did ask for them -- and on a clean Ubuntu the
first of those two is not installed, so the node stopped with "error while
loading shared libraries: libevent-2.1.so.7" and named a file rather than a
package. That is the least helpful failure a program can have, and it is
why this build is made differently.

ZeroMQ is compiled in, not left out: a node can publish block and
transaction notifications over it, which is how an indexer learns a block
arrived without polling for it. It is linked statically, so it adds no
library for you to find.

If the node still exits with "error while loading shared libraries", the
missing file is named in the message and something is wrong with this
archive rather than with your machine -- please say so, with the line it
printed.

Verify what your copy actually wants:

    ldd bin/wamd | grep 'not found'

Empty output means the libraries are present. To check the versions too:

    ldd bin/wamd >/dev/null && echo ok

Anything about GLIBCXX or GLIBC there means your system is older than this
build; use a newer one or build from source.
DEPS

TARBALL_NODE="wam-coin-$VERSION-$PLATFORM.tar.gz"
TARBALL_MINER="wam-miner-$VERSION-$PLATFORM.tar.gz"
TARBALL_WALLET="wam-qt-$VERSION-$PLATFORM.tar.gz"

# Owned by root, by number. tar would write the login name and the number of
# whoever packed this, and root unpacking it would hand the programs to the
# account that has the number there.
pack() { tar --owner=0 --group=0 --numeric-owner -czf "$OUT/$1" -C "$WORK/stage" "$2"; }

ARCHIVES=("$TARBALL_NODE" "$TARBALL_MINER")
pack "$TARBALL_NODE"  "wam-coin-$VERSION"
pack "$TARBALL_MINER" "wam-miner-$VERSION"
ok "$TARBALL_NODE  ($(( $(stat -c%s "$OUT/$TARBALL_NODE") / 1024 / 1024 )) MB)"
ok "$TARBALL_MINER  ($(( $(stat -c%s "$OUT/$TARBALL_MINER") / 1024 )) KB)"
if [ "$HAVE_GUI" = "1" ]; then
    ARCHIVES+=("$TARBALL_WALLET")
    pack "$TARBALL_WALLET" "wam-qt-$VERSION"
    ok "$TARBALL_WALLET  ($(( $(stat -c%s "$OUT/$TARBALL_WALLET") / 1024 / 1024 )) MB)"
fi
( cd "$OUT" && "$PY" "$REPO/scripts/check_builder_name.py" "${ARCHIVES[@]}" ) \
    || fail "an archive names the person who built it"

# ---------------------------------------------------------------------------
step "4d. instructions the machine downloading this may not have"

# 4c asks whether the loader will accept the binary. This asks whether the CPU
# will accept its instructions, and it is a separate question that was answered
# wrongly for a whole release.
#
# v0.1.2 passed every check in this file. Step 1 confirmed the node carried no
# -march= flag, which was true. Step 2 rebuilt RandomX for the baseline -- and
# gave that copy to the miner, while the node kept the ARCH=native library it
# had been linked against during the build. So a release went out with 746
# AVX-512 instructions inside wamd, and died with SIGILL on the first machine
# that lacked them:
#
#     wamd.service: Main process exited, code=dumped, status=4/ILL
#
# Flags describe intent. This reads the file.
if bash "$REPO/scripts/check_isa_baseline.sh" \
        "$WORK/stage/wam-coin-$VERSION/bin/"* \
        "$WORK/stage/wam-miner-$VERSION/"* >/tmp/wam_isa.log 2>&1; then
    ok "every packaged binary stays within the $RX_ARCH baseline"
else
    sed 's/^/  /' /tmp/wam_isa.log
    fail "a packaged binary carries instructions the baseline does not have"
fi

# ---------------------------------------------------------------------------
step "5. checksums"

# The wallet is listed only when it was built. A SHA256SUMS naming a file
# that is not published is the same lie as a published file named nowhere:
# verify_release.sh would report a missing download about a release that is
# whole.
if [ "$HAVE_GUI" = "1" ]; then
    ( cd "$OUT" && sha256sum "$TARBALL_NODE" "$TARBALL_MINER" "$TARBALL_WALLET" > SHA256SUMS )
else
    ( cd "$OUT" && sha256sum "$TARBALL_NODE" "$TARBALL_MINER" > SHA256SUMS )
fi
cat "$OUT/SHA256SUMS" | sed 's/^/  /'

# ---------------------------------------------------------------------------
# NOTHING IS SIGNED HERE, WHATEVER KEYS THIS MACHINE HAS.
#
# One signature covers the nine files of a release. scripts/sign_release.sh
# makes it, by the founder's hand, from the key on the USB stick. This list
# holds one system of three, and a signature over it would look like the whole.
echo
echo "=================================================================="
echo " Staged in $OUT, and not signed"
echo
echo "   $TARBALL_NODE"
echo "   $TARBALL_MINER"
[ "$HAVE_GUI" = "1" ] && echo "   $TARBALL_WALLET"
echo "   SHA256SUMS"
echo
echo " Windows and macOS join it before it is signed: docs/RELEASING.md."
echo "=================================================================="
