#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  build_macos.sh -- the node, the wallet and the miner for macOS
# ===========================================================================
#
#      bash scripts/fetch-upstream.sh          # fetch and patch Core first
#      bash scripts/build_macos.sh
#
#  ON A MAC it builds for that Mac, with the compiler Apple ships, and runs the
#  tests on the spot. It is the way for anybody who has one.
#
#  ON LINUX it builds for Apple Silicon with clang and lld against Apple's SDK,
#  which is how Bitcoin Core makes its own Mac releases. The file
#  contrib/macdeploy/README.md, in the tree fetch-upstream.sh brings, says what
#  the SDK is and what its hash has to be. SDK_PATH names the folder it was
#  unpacked in.
#
#  Nothing made that way can be started on the machine that made it. So the
#  tests are built too, and left in out/macos-arm64-tests: a Mac runs them,
#  with scripts/test/try_on_a_mac.sh, before a release is signed.
#
#  TWO MACS, NOT ONE
#
#  Every Mac sold since 2020 is arm64 and everything before it is x86_64, and
#  a binary for one does not run on the other. On a Mac this builds for the one
#  it is running on; on Linux, for Apple Silicon. The folder says which.
#
#  ARCH FOR RANDOMX, WHICH IS NOT THE SAME QUESTION ON ARM
#
#  scripts/fetch-upstream.sh passes ARCH=x86-64 to RandomX, never native,
#  because a release built with native carried 746 AVX-512 instructions and
#  died with SIGILL on a CPU without them.
#
#  ARCH is an x86 option. Passing x86-64 on Apple Silicon is meaningless at
#  best, so this passes it only on an Intel Mac and lets RandomX decide on
#  arm64 -- and never passes native anywhere. The Apple Silicon baseline is a
#  real question that this does not answer: check_isa_baseline.sh now says so
#  out loud instead of reporting an arm64 binary as within an x86-64 baseline.
# ===========================================================================

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
cd "$HERE"

GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'

log()  { printf '  %s\n' "$*"; }
ok()   { printf '  %sok%s    %s\n' "$GRN" "$OFF" "$*"; }
warn() { printf '  %s!!%s    %s\n' "$YLW" "$OFF" "$*"; }
die()  { printf '\n  %sFAIL%s  %s\n\n' "$RED" "$OFF" "$*" >&2; exit 1; }

case "$(uname -s)" in
    Darwin) CROSS=0; MACH="$(uname -m)" ;;      # arm64 or x86_64
    Linux)  CROSS=1; MACH="arm64" ;;
    *) die "this runs on a Mac, or on Linux with clang, lld and Apple's SDK.
          For Windows use scripts/build_windows.sh." ;;
esac
BUILD_DIR="${BUILD_DIR:-$HERE/build}"
CORE_DIR="$BUILD_DIR/wam-core"
RANDOMX_DIR="$BUILD_DIR/randomx"
JOBS="${JOBS:-$(sysctl -n hw.ncpu 2>/dev/null || nproc 2>/dev/null || echo 4)}"

# What every release's node must be able to do, for all three platforms, in
# one file. See its header for why it is not three lines in three scripts.
. "$HERE/scripts/lib/release_capabilities.sh"
. "$HERE/scripts/lib/try_again.sh"
OUT_DIR="${OUT_DIR:-$HERE/out/macos-$MACH}"
TESTS_DIR="$OUT_DIR-tests"

echo
echo "=================================================================="
echo " ${BLD}building the WAM node for macOS${OFF}  ($MACH)"
echo "=================================================================="
echo

if [ "$CROSS" = "1" ]; then
    # Ubuntu keeps the plain names, clang and llvm-ar and ld64.lld, in a folder
    # of their own, and depends asks for the plain names.
    PATH="${LLVM_BIN:-/usr/lib/llvm-18/bin}:$PATH"; export PATH
    for t in cmake autoconf automake libtoolize pkg-config clang clang++ ld64.lld \
             llvm-ar llvm-nm llvm-ranlib llvm-strip llvm-objdump dsymutil; do
        command -v "$t" >/dev/null || die "$t is not installed. On Ubuntu 24.04:
          sudo apt-get install cmake autoconf automake libtool pkg-config \\
                               clang-18 llvm-18 lld-18
          LLVM_BIN names their folder, if it is not /usr/lib/llvm-18/bin"
    done
else
    for t in cmake autoconf automake libtool pkg-config; do
        command -v "$t" >/dev/null || die "$t is not installed. On macOS:
          brew install automake libtool pkg-config cmake
          (boost, libevent and sqlite come from depends, not brew --
           see the comment above section 2)"
    done
fi
ok "build tools present"

[ -d "$CORE_DIR" ] || die "$CORE_DIR is not here. Run scripts/fetch-upstream.sh first."
[ -d "$RANDOMX_DIR" ] || die "$RANDOMX_DIR is not here. Run scripts/fetch-upstream.sh first."
ok "patched Core tree and RandomX source are present"

# ---------------------------------------------------------------------------
# THE OLDEST macOS THESE FILES RUN ON, FROM THE FILE THAT DECIDES IT.
#
# depends gives this number to the node and the wallet. RandomX, OpenSSL and
# the miner are built outside depends, and a compiler that is not told takes
# the version of the machine it runs on: the miners of v0.1.15 and v0.1.16
# asked for macOS 26 beside a node that asked for 11. So it is read here and
# given to all three, and scripts/check_macos_files.py reads it back out of
# the finished files.
HOST_TRIPLET="$MACH-apple-darwin"
darwin_mk() { sed -n "s/^$1 *= *//p" "$CORE_DIR/depends/hosts/darwin.mk" 2>/dev/null | head -1; }
OSX_FLOOR="$(darwin_mk OSX_MIN_VERSION)"
case "$OSX_FLOOR" in
    [0-9]*.[0-9]*) ok "every file will ask for macOS $OSX_FLOOR or newer" ;;
    *) die "could not read OSX_MIN_VERSION from depends/hosts/darwin.mk, so the
          miner would ask for whatever macOS this machine runs" ;;
esac

# ONE COMPILER FOR EVERYTHING, AND IT IS THE ONE depends USES.
#
# On a Mac that is the system's. On Linux it is clang with a line of flags that
# name the SDK, the system and the linker, and that line is asked of depends
# rather than written again here. RandomX, OpenSSL and the miner take a compiler
# by its name, so the line goes into a file with a name.
#
# depends tells the linker not to sign, because Bitcoin Core signs afterwards
# with a certificate. We have none, and Apple Silicon starts nothing unsigned,
# so the linker is told to: -adhoc_codesign, after theirs, and the last wins.
CC_FOR_MAC=""; CXX_FOR_MAC="${CXX:-clang++}"; NODE_LDFLAGS=(); STRIP="strip"
if [ "$CROSS" = "1" ]; then
    export SDK_PATH="${SDK_PATH:-$CORE_DIR/depends/SDKs}"
    SDK="$SDK_PATH/Xcode-$(darwin_mk XCODE_VERSION)-$(darwin_mk XCODE_BUILD_ID)-extracted-SDK-with-libcxx-headers"
    [ -d "$SDK/usr/include" ] || die "Apple's SDK is not at
          $SDK
          $CORE_DIR/contrib/macdeploy/README.md says where
          it comes from and what its hash is. Unpack it, and give the folder it
          is in as SDK_PATH."
    asked() { make -s -C "$CORE_DIR/depends" "HOST=$HOST_TRIPLET" "print-darwin_$1" | sed -n "s/^darwin_$1 *= *//p"; }
    TOOLS="$BUILD_DIR/macos-tools"
    mkdir -p "$TOOLS" || die "could not make $TOOLS"
    FLAGS="-mmacos-version-min=$OSX_FLOOR -mlinker-version=$(darwin_mk LLD_VERSION) $(asked LDFLAGS)"
    FLAGS="$FLAGS -Wl,-adhoc_codesign -Wno-unused-command-line-argument"
    for t in CC CXX; do
        LINE="$(asked "$t")"
        case "$LINE" in
            *"--target=$HOST_TRIPLET"*) ;;
            *) die "depends did not say which compiler it uses for $HOST_TRIPLET.
          It answered: $LINE" ;;
        esac
        printf '#!/bin/sh\nexec %s %s "$@"\n' "$LINE" "$FLAGS" > "$TOOLS/$t"
        chmod +x "$TOOLS/$t"
    done
    CC_FOR_MAC="$TOOLS/CC"; CXX_FOR_MAC="$TOOLS/CXX"; STRIP="llvm-strip"
    NODE_LDFLAGS=(LDFLAGS=-Wl,-adhoc_codesign)
    ok "$(clang --version | head -1), and Apple's SDK $(darwin_mk OSX_SDK_VERSION)"
fi

# ---------------------------------------------------------------------------
printf '\n%s1. librandomx.a%s\n' "$BLD" "$OFF"

# In a directory of its own, named for what it is built for. fetch-upstream.sh
# has already built one in build/ to check the sources with, for whatever macOS
# this machine runs, and that one must not be what gets linked.
RX_BUILD="$RANDOMX_DIR/build-$MACH-min$OSX_FLOOR"
RX_ARGS=(-DCMAKE_BUILD_TYPE=Release "-DCMAKE_OSX_DEPLOYMENT_TARGET=$OSX_FLOOR")
if [ "$MACH" = "x86_64" ]; then
    # Never native. See the header.
    RX_ARGS+=(-DARCH=x86-64)
    log "cmake, ARCH=x86-64"
else
    log "cmake, arm64 (ARCH is an x86 option and is not passed)"
fi
if [ "$CROSS" = "1" ]; then
    RX_ARGS+=(-DCMAKE_SYSTEM_NAME=Darwin "-DCMAKE_SYSTEM_PROCESSOR=$MACH"
              "-DCMAKE_OSX_SYSROOT=$SDK"
              "-DCMAKE_C_COMPILER=$CC_FOR_MAC" "-DCMAKE_CXX_COMPILER=$CXX_FOR_MAC"
              "-DCMAKE_AR=$(command -v llvm-ar)" "-DCMAKE_RANLIB=$(command -v llvm-ranlib)")
fi
cmake -S "$RANDOMX_DIR" -B "$RX_BUILD" "${RX_ARGS[@]}" >/dev/null \
    || die "cmake could not configure RandomX"
cmake --build "$RX_BUILD" -j"$JOBS" >/dev/null \
    || die "librandomx.a did not build"
[ -f "$RX_BUILD/librandomx.a" ] || die "librandomx.a was not produced"

if [ "$CROSS" = "1" ]; then
    [ -f "$RX_BUILD/randomx-tests" ] || die "randomx-tests was not built, so no Mac could
          check RandomX's reference vectors"
    warn "RandomX's reference vectors have NOT run: they need a Mac"
elif [ -x "$RX_BUILD/randomx-tests" ]; then
    "$RX_BUILD/randomx-tests" >/dev/null 2>&1 \
        && ok "librandomx passes RandomX's own reference vectors" \
        || die "librandomx FAILS the reference test vectors on $MACH.
          A node built on this would compute a different proof-of-work from
          every other node and could not stay on the chain. This is the one
          failure here that must never be worked around."
else
    warn "randomx-tests was not built -- the reference vectors were not run"
fi


cd "$CORE_DIR"
[ -f ./configure ] || ./autogen.sh >/dev/null || die "autogen.sh failed"

RANDOMX_CFLAGS="-I$RANDOMX_DIR/src"
RANDOMX_LIBS="$RX_BUILD/librandomx.a"

# depends, not Homebrew.
#
# The first version of this pointed configure at Homebrew's boost, libevent
# and sqlite, and it failed on the macos-14 runner with twenty errors starting
# here:
#
#     boost/multi_index_container.hpp:354  mp11::mp_at_c<index_type_list,N>
#     ./txmempool.h:396: error: use of undeclared identifier 'txiter'
#
# Homebrew installs the NEWEST boost. Bitcoin Core v28 does not build against
# it -- multi_index fails to instantiate, txiter never gets declared, and half
# the header collapses after it. Nothing about that is macOS, or arm64, or
# WAM. It is the same shape as the mingw finding on Windows: a dependency
# version, discovered by building against whatever a package manager happened
# to have that day.
#
# depends is upstream's answer and it is already how the Windows build here
# works: it fetches and builds the versions Core expects -- boost 1.81.0 --
# so the result does not depend on what Homebrew shipped this week. That makes
# the two platforms consistent rather than each carrying its own accident.
#
printf '\n%s2. depends for %s%s\n' "$BLD" "$HOST_TRIPLET" "$OFF"
log "boost 1.81, libevent, sqlite3 -- 20 to 60 minutes the first time"

# THE GRAPHICAL WALLET IS OFF BY DEFAULT HERE TOO, AND FOR THE SAME REASON
# build_windows.sh gives: depends has to cross-build Qt before anything can
# link against it, and that is an hour or more spent before a line of WAM
# code is reached. The node, the seed and the miner want none of it.
#
# WAM_WITH_GUI=1 asks for it. Nothing else about this script changes when it
# is off: the build that produced every macOS release so far must not become
# slower or more fragile because a wallet now exists.
WITH_GUI="${WAM_WITH_GUI:-0}"
QT_OPT="NO_QT=1"
if [ "$WITH_GUI" = "1" ]; then
    QT_OPT=""
    log "WAM_WITH_GUI=1 -- depends will build Qt for $HOST_TRIPLET as well"
fi

# Their sources first, and by themselves: it is the only part that waits on
# other people's servers, and the only part worth asking for again. With -k a
# file that does not arrive leaves the others to be fetched.
try_again make -k -C "$CORE_DIR/depends" \
    "HOST=$HOST_TRIPLET" $QT_OPT NO_UPNP=1 NO_NATPMP=1 NO_USDT=1 \
    download-one > "$BUILD_DIR/depends-macos.log" 2>&1 \
    || die "a source that depends needs could not be fetched. The last 30 lines:
$(tail -30 "$BUILD_DIR/depends-macos.log" | sed 's/^/          /')
          Full log: $BUILD_DIR/depends-macos.log"
ok "the sources are here"

make -C "$CORE_DIR/depends" \
    "HOST=$HOST_TRIPLET" $QT_OPT NO_UPNP=1 NO_NATPMP=1 NO_USDT=1 \
    -j"$JOBS" >> "$BUILD_DIR/depends-macos.log" 2>&1 \
    || die "depends failed for $HOST_TRIPLET. The last 30 lines:
$(tail -30 "$BUILD_DIR/depends-macos.log" | sed 's/^/          /')
          Full log: $BUILD_DIR/depends-macos.log"

CONFIG_SITE_PATH="$CORE_DIR/depends/$HOST_TRIPLET/share/config.site"
[ -f "$CONFIG_SITE_PATH" ] || die "depends produced no config.site at $CONFIG_SITE_PATH"
ok "depends built, config.site present"

printf '\n%s3. the node%s\n' "$BLD" "$OFF"
log "configure --host=$HOST_TRIPLET"
GUI_FLAG="--without-gui"
[ "$WITH_GUI" = "1" ] && GUI_FLAG="--with-gui=qt5"
CONFIG_SITE="$CONFIG_SITE_PATH" ./configure \
    --prefix=/ \
    "$GUI_FLAG" \
    --disable-tests-fuzz-binary \
    CPPFLAGS="$RANDOMX_CFLAGS" \
    LIBS="$RANDOMX_LIBS" \
    ${NODE_LDFLAGS[@]+"${NODE_LDFLAGS[@]}"} \
    > "$BUILD_DIR/configure-macos.log" 2>&1 \
    || die "configure failed. The last 30 lines:
$(tail -30 "$BUILD_DIR/configure-macos.log" | sed 's/^/          /')
          Full log: $BUILD_DIR/configure-macos.log
          Core's own: $CORE_DIR/config.log"
ok "configured"

# The same list every platform is held to. A release is Windows, Linux and
# macOS together, so a capability proved on one of them is proved on none.
assert_release_capabilities macos "$BUILD_DIR/configure-macos.log"

log "compiling with $JOBS jobs"
make -j"$JOBS" > "$BUILD_DIR/make-macos.log" 2>&1 \
    || die "the build failed. The last 40 lines:
$(tail -40 "$BUILD_DIR/make-macos.log" | sed 's/^/          /')
          Full log: $BUILD_DIR/make-macos.log"
ok "compiled"

# ---------------------------------------------------------------------------
printf '\n%s4. the consensus tests, before anything is kept%s\n' "$BLD" "$OFF"

# install.sh refuses to install a Linux binary that fails these. A binary for
# a new platform has more reason to run them, not less: the monetary schedule
# and the 5% treasury rule are the two things a different compiler on a
# different architecture could quietly get wrong, and a node that gets either
# wrong forks itself off the chain at block 1.
if [ "$CROSS" = "1" ]; then
    [ -f ./src/test/test_bitcoin ] || die "test_bitcoin was not built, so no Mac could run
          the consensus tests"
    warn "the consensus tests have NOT run: they need a Mac"
elif [ -x ./src/test/test_bitcoin ]; then
    ./src/test/test_bitcoin --run_test='wam_*' \
        > "$BUILD_DIR/tests-macos.log" 2>&1 \
        || die "the WAM unit tests FAIL on $MACH. Refusing to keep this
          binary. The last 20 lines:
$(tail -20 "$BUILD_DIR/tests-macos.log" | sed 's/^/          /')"
    ok "every wam_* unit test passes on $MACH"
else
    warn "test_bitcoin was not built -- the consensus tests did not run"
fi

# ---------------------------------------------------------------------------
printf '\n%swhat came out%s\n' "$BLD" "$OFF"

mkdir -p "$OUT_DIR"
FOUND=0
# wam-qt is built into src/qt, and only when the GUI was asked for -- its
# absence on a node-only build is not a failure.
GUI_EXES=""
[ "$WITH_GUI" = "1" ] && GUI_EXES="qt/wam-qt qt/bitcoin-qt"

for exe in wamd wam-cli wam-tx wam-util wam-wallet $GUI_EXES; do
    p="src/$exe"
    [ -f "$p" ] || continue
    FMT="$(file -bL "$p")"
    case "$FMT" in
        *Mach-O*)
            cp "$p" "$OUT_DIR/"
            ok "$exe  $(du -h "$p" | cut -f1)  ($FMT)"
            FOUND=$((FOUND + 1)) ;;
        *)
            die "$p is $FMT, not Mach-O" ;;
    esac
done

echo
[ "$FOUND" -gt 0 ] || die "no macOS executable was produced and make reported
          success. Look in $CORE_DIR/src for what was actually built."

# ---------------------------------------------------------------------------
#  wam-miner
# ---------------------------------------------------------------------------
#
#  The same omission Windows had, found the same way: this script built five
#  node binaries and stopped, so a Mac owner would have got a wallet and no
#  way to take part in the proof of work. WAM uses RandomX precisely so that
#  an ordinary desktop processor competes, and a Mac is an ordinary desktop.
#
#  Cheaper here than it was for Windows, in two ways. Nothing needed porting:
#  miner/src/platform.h exists because Winsock disagrees with Berkeley
#  sockets, and macOS does not -- it compiles as written. And the self-test
#  RUNS when this script is executing on the machine the binary is for. Made on
#  Linux, it waits for a Mac with the rest of the tests.
printf '\n%swam-miner%s\n' "$BLD" "$OFF"

MINER_OUT="$OUT_DIR/wam-miner"

# -mtune=generic is an x86 option. Passing it to clang on Apple Silicon is
# either an error or a warning that hides a real one, so the portable-baseline
# flag is chosen by architecture rather than copied from the Linux path. On
# arm64 there is nothing to choose: every Mac with that chip has the same
# baseline, which is why check_isa_baseline.sh reports "does not apply" here
# instead of inventing an answer.
case "$MACH" in
    x86_64) MINER_CXXFLAGS="-O3 -mtune=generic" ;;
    *)      MINER_CXXFLAGS="-O3" ;;
esac

# THE MAC IS THE PLATFORM WE OWN NO HARDWARE FOR, SO IT IS THE ONE THAT HID
# THIS LONGEST.
#
# Homebrew's openssl@3 is keg-only: it is not on clang's default include or
# library path, so the probe in miner/build.sh found nothing and every macOS
# miner this project ever published was built WITHOUT TLS -- measured on the
# v0.1.15 run of 2026-11-21, which said so in its own log:
#
#     !!    this binary was built without TLS, so the verification
#           cases were not checked at all.
#
# PKG_CONFIG_PATH pointing at the keg fixed the probe and left a worse
# problem standing: the release would then carry whatever OpenSSL Homebrew
# had that morning, on a machine nobody here can inspect, while Linux carried
# Ubuntu's and Windows carried none. Three platforms, three different
# answers, and the published archives measured 0.17, 0.18 and 0.50 MB on
# 2026-12-04 -- not one of them with TLS in it.
#
# scripts/build_openssl.sh ends that: one pinned tarball, hash-checked, built
# static and no-asm, the same source for all three. Homebrew is no longer
# consulted, so what a runner we do not own happened to have installed stops
# deciding what this project ships.
#
# WAM_MINER_TLS=1, not auto -- a Mac build that cannot link OpenSSL must fail
# here rather than hand back the honest smaller binary that nobody notices.
MAC_SSL_TARGET="macos-arm64"
[ "$MACH" = "x86_64" ] && MAC_SSL_TARGET="macos-x86_64"
log "OpenSSL for $MAC_SSL_TARGET (cached after the first run)"
if [ "$CROSS" = "1" ]; then
    # OpenSSL's Configure reads these four by name.
    CC="$CC_FOR_MAC"; CXX="$CXX_FOR_MAC"; AR="$(command -v llvm-ar)"; RANLIB="$(command -v llvm-ranlib)"
    export CC CXX AR RANLIB
    WAM_MINER_SELF_TEST=0
fi
MAC_SSL_PREFIX="$(BUILD_DIR="$BUILD_DIR" JOBS="$JOBS" \
    MACOSX_DEPLOYMENT_TARGET="$OSX_FLOOR" \
    bash "$HERE/scripts/build_openssl.sh" --target "$MAC_SSL_TARGET" \
    2> "$BUILD_DIR/make-openssl-macos.log" | tail -1)"
if [ -z "$MAC_SSL_PREFIX" ] || [ ! -f "$MAC_SSL_PREFIX/lib/libssl.a" ]; then
    die "OpenSSL for $MAC_SSL_TARGET did not build, so this macOS miner would
     ship without TLS -- which is what every macOS release before this one
     did. The last 25 lines:
$(tail -25 "$BUILD_DIR/make-openssl-macos.log" 2>/dev/null | sed 's/^/          /')
          Full log: $BUILD_DIR/make-openssl-macos.log"
fi
ok "OpenSSL    $(basename "$MAC_SSL_PREFIX"), static, no-asm"

if CXX="$CXX_FOR_MAC" \
   CXXFLAGS="$MINER_CXXFLAGS" \
   RANDOMX_INCLUDE="$RANDOMX_DIR/src" \
   RANDOMX_LIB="$RX_BUILD/librandomx.a" \
   OPENSSL_PREFIX="$MAC_SSL_PREFIX" \
   WAM_MINER_TLS=1 \
   WAM_MINER_TLS_STATIC=1 \
   MACOSX_DEPLOYMENT_TARGET="$OSX_FLOOR" \
   RUN_SELF_TEST="${WAM_MINER_SELF_TEST:-1}" \
   OUT="$MINER_OUT" \
   bash "$HERE/miner/build.sh" > "$BUILD_DIR/make-miner-macos.log" 2>&1
then
    MFMT="$(file -bL "$MINER_OUT" 2>/dev/null || echo unknown)"
    case "$MFMT" in
        *Mach-O*)
            ok "wam-miner  $(du -h "$MINER_OUT" | cut -f1)  ($MFMT)"
            if [ "${WAM_MINER_SELF_TEST:-1}" = "0" ]; then
                warn "its tests have NOT run yet; WAM_MINER_SELF_TEST=0 was asked for"
            else
                ok "its tests passed here, on the machine it was built for"
            fi
            FOUND=$((FOUND + 1)) ;;
        *)  die "wam-miner is $MFMT, not Mach-O" ;;
    esac
else
    die "the miner did not build. The last 30 lines:
$(tail -30 "$BUILD_DIR/make-miner-macos.log" | sed 's/^/          /')
          Full log: $BUILD_DIR/make-miner-macos.log"
fi

# ---------------------------------------------------------------------------
#  Debug symbols
# ---------------------------------------------------------------------------
#
#  Before the Windows path, nothing in this project stripped a binary except
#  package_release.sh, and platform-build #10 uploaded 197 MB of symbols
#  nobody could download on a slow connection. Stripping here rather than at
#  packaging time is deliberate for the same reason it is on Windows: the
#  consensus gate runs on what comes out of this directory, so the bytes that
#  sync the chain from genesis are the bytes that get published.
printf '\n%sdebug symbols%s\n' "$BLD" "$OFF"
if command -v "$STRIP" >/dev/null 2>&1; then
    BEFORE=$(du -sk "$OUT_DIR" | cut -f1)
    # -S, not -s. A full strip of a Mach-O removes symbols the dynamic linker
    # needs and macOS then refuses to run the file; -S removes debug symbols
    # and leaves the symbol table alone, which is what Apple's own guidance
    # says and what the size is in anyway.
    "$STRIP" -S "$OUT_DIR"/* 2>/dev/null || true
    AFTER=$(du -sk "$OUT_DIR" | cut -f1)
    ok "stripped  $(( BEFORE / 1024 )) MB -> $(( AFTER / 1024 )) MB"
else
    warn "$STRIP not found -- shipping $(du -sh "$OUT_DIR" | cut -f1) of symbols"
fi

# The tests a Mac has to run, in a folder of their own: package_platform.sh
# packs everything it is given.
if [ "$CROSS" = "1" ]; then
    printf '\n%sthe tests, for a Mac to run%s\n' "$BLD" "$OFF"
    rm -rf "$TESTS_DIR"
    mkdir -p "$TESTS_DIR/miner" || die "could not make $TESTS_DIR"
    cp "$CORE_DIR/src/test/test_bitcoin" "$RX_BUILD/randomx-tests" "$TESTS_DIR/" \
        || die "the node's tests could not be kept"
    for t in "$HERE"/miner/test/*_test.cpp; do
        name="$(basename "$t" .cpp)"
        # The flags miner/build.sh gives the same file. solo_jobs_test asks a
        # running node, and is run by scripts/solo_gate.sh on Linux.
        [ "$name" = "solo_jobs_test" ] && continue
        "$CXX_FOR_MAC" -std=c++17 -O1 -I"$HERE/miner/src" -DWAM_MINER_TLS \
            -I"$MAC_SSL_PREFIX/include" "$t" \
            "$MAC_SSL_PREFIX/lib/libssl.a" "$MAC_SSL_PREFIX/lib/libcrypto.a" -lpthread \
            -o "$TESTS_DIR/miner/$name" > "$BUILD_DIR/make-miner-tests-macos.log" 2>&1 \
            || die "$name did not compile. Full log: $BUILD_DIR/make-miner-tests-macos.log"
    done
    find "$TESTS_DIR" -type f -exec "$STRIP" -S {} + || die "the tests could not be stripped"
    ok "test_bitcoin, randomx-tests, and $(find "$TESTS_DIR/miner" -type f | wc -l | tr -d ' ') of the miner's, in $TESTS_DIR"
fi

python3 "$HERE/scripts/check_macos_files.py" "$OUT_DIR" \
    || die "a file here would not start on a stranger's Mac"
[ "$CROSS" = "0" ] || python3 "$HERE/scripts/check_macos_files.py" "$TESTS_DIR" >/dev/null \
    || die "one of the tests would not start on a Mac"

echo "=================================================================="
printf ' %s%d macOS (%s) executable(s) in %s%s\n' "$GRN" "$FOUND" "$MACH" "$OUT_DIR" "$OFF"
echo "=================================================================="
echo
if [ "$CROSS" = "1" ]; then
    echo "  ${BLD}Nothing here has been started.${OFF} A Mac has to run the tests, on the"
    echo "  archives package_platform.sh makes of these files:"
    echo
    echo "      bash scripts/test/try_on_a_mac.sh <archives> $(basename "$TESTS_DIR")"
else
    echo "  ${BLD}Compiling is not the gate.${OFF} The gate is agreeing with the chain. On a"
    echo "  Mac of your own, scripts/test/test_platform_consensus.sh compares this"
    echo "  binary's block hashes with the ones the Linux nodes already have."
fi
echo
