#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  build_openssl.sh -- one pinned OpenSSL, built the same way for all three
# ===========================================================================
#
#      bash scripts/build_openssl.sh --target linux
#      bash scripts/build_openssl.sh --target mingw64
#      bash scripts/build_openssl.sh --target macos-arm64
#      bash scripts/build_openssl.sh --target linux-aarch64
#
#  It prints the install prefix on the last line. Nothing else goes to stdout,
#  so a caller can read it:
#
#      PREFIX="$(bash scripts/build_openssl.sh --target linux | tail -1)"
#
#  WHY THIS EXISTS
#
#  The miner has spoken TLS in its source since v0.1.15, and no binary this
#  project has ever published speaks it. Measured on the published v0.1.16
#  archives on 2026-12-04, not recalled: 0.18 MB on Linux, 0.50 MB on Windows,
#  0.17 MB on macOS. A statically linked OpenSSL adds about 5.5 MB. None of
#  them carries one.
#
#  Three different reasons, one per platform, and each was correct on its own:
#
#    Linux   package_release.sh set WAM_MINER_TLS=0 deliberately. Ubuntu's
#            libcrypto.a carries AVX-512 behind OpenSSL's own CPUID dispatch,
#            and check_isa_baseline.sh reads instructions in the file and
#            cannot see a jump that asks the CPU first. It said the binary
#            would crash on a 2012 laptop. The verdict was a false positive
#            and the guard was NOT taught an exception under release
#            pressure, which was the right call. It sets WAM_MINER_TLS=1 now,
#            against the library this script builds, and the guard passes on
#            the truth rather than on an exception: 0 instructions above the
#            baseline, because no-asm leaves no AVX-512 to find.
#
#    Windows there is no OpenSSL for the mingw cross-toolchain and no depends
#            package builds one.
#
#    macOS   Homebrew's openssl@3 is keg-only, so the probe found nothing and
#            said so in a log nobody read.
#
#  One pinned source answers all three. `no-asm` has no AVX-512 in it to
#  find, so the Linux guard passes on the truth rather than on an exception.
#  The same tarball cross-compiles for mingw, which is the first OpenSSL the
#  Windows miner has ever had. And the same tarball builds on the macOS
#  runner, so the release stops depending on what a machine we do not own
#  happened to have installed.
#
#  WHAT no-asm COSTS, AND WHY IT IS NOTHING HERE
#
#  Assembly in OpenSSL buys AES and SHA throughput. The miner's TLS carries a
#  stratum control channel: a few hundred bytes a second, in bursts, on one
#  socket. RandomX is what eats the CPU on this binary, by six orders of
#  magnitude. Trading a cipher benchmark for a binary that provably runs on
#  every x86-64 made since 2003 is not a trade, it is a correction.
#
#  THE SOURCE IS PINNED AND VERIFIED, AND THAT IS THE POINT
#
#  Adding an upstream to a binary we sign means adding whoever can publish
#  that upstream. So the version and its SHA-256 are constants in this file,
#  the hash is checked before a single line is extracted, and a mismatch is
#  fatal rather than a warning. Bumping it is an edit to this file that shows
#  up in a diff, reviewed like any other.
# ===========================================================================

set -uo pipefail

GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'

# Everything this script says goes to stderr. stdout carries the prefix and
# nothing else, because a caller reads it.
log()  { printf '  %s\n' "$*" >&2; }
ok()   { printf '  %sok%s    %s\n' "$GRN" "$OFF" "$*" >&2; }
warn() { printf '  %s!!%s    %s\n' "$YLW" "$OFF" "$*" >&2; }
die()  { printf '\n  %sFAIL%s  %s\n\n' "$RED" "$OFF" "$*" >&2; exit 1; }

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
. "$HERE/scripts/lib/try_again.sh"

# --- the pin ---------------------------------------------------------------
#
# 3.5 is the LTS branch (support to 2030-04-08). 3.5.10 is its newest patch,
# published 2026-12-01. The hash is the one openssl/openssl publishes beside
# the tarball on its release page.
OSSL_VERSION="3.5.10"
OSSL_SHA256="809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03"
OSSL_URL="https://github.com/openssl/openssl/releases/download/openssl-${OSSL_VERSION}/openssl-${OSSL_VERSION}.tar.gz"

# Each one is explained where it is used, under "configure and build".
OSSL_OPTIONS="no-shared no-asm no-tests no-docs no-legacy no-comp no-weak-ssl-ciphers no-autoload-config no-dso no-engine"

TARGET=""
BUILD_DIR="${BUILD_DIR:-$HERE/build}"
JOBS="${JOBS:-$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)}"
FORCE=0

while [ $# -gt 0 ]; do
    case "$1" in
        --target) TARGET="${2:-}"; shift 2 ;;
        --jobs)   JOBS="${2:-}";   shift 2 ;;
        --force)  FORCE=1;         shift ;;
        -h|--help)
            sed -n '5,12p' "${BASH_SOURCE[0]}" >&2; exit 0 ;;
        *) die "unknown argument: $1" ;;
    esac
done

[ -n "$TARGET" ] || die "--target is required: linux, mingw64 or macos-arm64"

# --- what each target means ------------------------------------------------
#
# CONFIG_TARGET is OpenSSL's own name for the platform. CROSS is empty for a
# native build and a compiler prefix for a cross one.
case "$TARGET" in
    linux)
        CONFIG_TARGET="linux-x86_64"; CROSS="" ;;
    linux-aarch64)
        CONFIG_TARGET="linux-aarch64"; CROSS="aarch64-linux-gnu-" ;;
    mingw64)
        CONFIG_TARGET="mingw64";      CROSS="x86_64-w64-mingw32-" ;;
    macos-arm64)
        CONFIG_TARGET="darwin64-arm64-cc"; CROSS="" ;;
    macos-x86_64)
        CONFIG_TARGET="darwin64-x86_64-cc"; CROSS="" ;;
    *)  die "unknown target '$TARGET' -- linux, mingw64, macos-arm64 or macos-x86_64" ;;
esac

WORK="$BUILD_DIR/openssl"
SRC_DIR="$WORK/openssl-$OSSL_VERSION"
TARBALL="$WORK/openssl-$OSSL_VERSION.tar.gz"
# The macOS these archives are compiled for is part of their name, for the
# reason the version is: asked for another one, this must not answer with a
# library built for the last.
FLOOR=""
case "$TARGET" in
    macos-*) [ -n "${MACOSX_DEPLOYMENT_TARGET:-}" ] && FLOOR="-min$MACOSX_DEPLOYMENT_TARGET" ;;
esac
PREFIX="$WORK/$TARGET-$OSSL_VERSION$FLOOR"
BUILD_SUB="$WORK/build-$TARGET-$OSSL_VERSION$FLOOR"

printf '\n==================================================================\n' >&2
printf ' %sOpenSSL %s, static, no-asm%s  (%s)\n' "$BLD" "$OSSL_VERSION" "$OFF" "$CONFIG_TARGET" >&2
printf '==================================================================\n\n' >&2

# --- already built? --------------------------------------------------------
#
# The prefix carries the version in its name, so a bump cannot be answered by
# a stale tree: a new version is a new directory and the old one is simply
# not consulted. The options are written inside it, and a library built with
# other ones is built again.
if [ "$FORCE" = "0" ] \
   && [ "$(cat "$PREFIX/options" 2>/dev/null)" = "$OSSL_OPTIONS" ] \
   && [ -f "$PREFIX/lib/libssl.a" ] && [ -f "$PREFIX/lib/libcrypto.a" ] \
   && [ -f "$PREFIX/include/openssl/ssl.h" ]; then
    ok "already built    $PREFIX"
    printf '%s\n' "$PREFIX"
    exit 0
fi

mkdir -p "$WORK" || die "could not create $WORK"

# --- the tarball, and the hash before anything is unpacked -----------------
if [ ! -f "$TARBALL" ]; then
    log "fetching openssl-$OSSL_VERSION.tar.gz"
    if command -v curl >/dev/null 2>&1; then
        try_again curl -fsSL --max-time 300 -o "$TARBALL.part" "$OSSL_URL" \
            || die "could not download $OSSL_URL"
    elif command -v wget >/dev/null 2>&1; then
        try_again wget -q -O "$TARBALL.part" "$OSSL_URL" \
            || die "could not download $OSSL_URL"
    else
        die "neither curl nor wget is here, and the source has to come from somewhere"
    fi
    mv "$TARBALL.part" "$TARBALL"
fi

# THE HASH IS CHECKED BEFORE A SINGLE LINE IS EXTRACTED.
#
# A tarball that does not match is not unpacked, not inspected and not kept:
# whatever it is, it is not what this file says it is, and the next run must
# start from a clean fetch rather than from a file somebody already has.
if command -v sha256sum >/dev/null 2>&1; then
    GOT="$(sha256sum "$TARBALL" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
    GOT="$(shasum -a 256 "$TARBALL" | awk '{print $1}')"
else
    die "no sha256sum and no shasum -- the source cannot be verified, so it is not used"
fi

if [ "$GOT" != "$OSSL_SHA256" ]; then
    rm -f "$TARBALL"
    die "openssl-$OSSL_VERSION.tar.gz does not match the hash pinned in this file.
     expected  $OSSL_SHA256
     got       $GOT
     The file has been removed. Nothing was unpacked."
fi
ok "sha256           $GOT"

# --- unpack ----------------------------------------------------------------
if [ ! -f "$SRC_DIR/Configure" ]; then
    rm -rf "$SRC_DIR"
    tar -xzf "$TARBALL" -C "$WORK" || die "could not unpack $TARBALL"
    [ -f "$SRC_DIR/Configure" ] || die "the tarball did not contain openssl-$OSSL_VERSION/Configure"
fi
ok "source           $SRC_DIR"

command -v perl >/dev/null 2>&1 || die "OpenSSL's Configure is a perl script and perl is not here.
     Debian and Ubuntu: apt-get install perl
     macOS: it is in the base system"

if [ -n "$CROSS" ]; then
    command -v "${CROSS}gcc" >/dev/null 2>&1 \
        || die "the cross compiler ${CROSS}gcc is not on PATH.
     Debian and Ubuntu: apt-get install g++-mingw-w64-x86-64"
fi

# --- configure and build ---------------------------------------------------
#
#  no-shared              archives only; a published binary carries its own
#  no-asm                 the whole point -- see the header
#  no-tests no-docs       nothing here consumes either, and they are most of
#                         the build time
#  no-legacy              the legacy provider is MD4, RC4 and friends. A TLS
#                         1.2+ client needs none of it, and shipping a cipher
#                         nobody should negotiate is surface for nothing
#  no-comp                TLS compression is CRIME; it has no business here
#  no-weak-ssl-ciphers    says what it is
#  no-autoload-config     OpenSSL opens <openssldir>/openssl.cnf by itself and
#  no-dso no-engine       loads any library that file names. On Windows that
#                         folder is at the root of the drive, where every
#                         account may create one, so another person's code
#                         could run inside this miner. It reads no such file
#                         now, on any system, and has no code left to load a
#                         library with. check_miner_tls.sh asks the finished
#                         program
#  --openssldir           the OPENSSLDIR compiled into the library. It is
#                         deliberately the most common Linux path rather than
#                         something under build/: miner/src/tls.h loads the
#                         defaults FIRST and then adds every store a
#                         distribution actually ships, so this is one
#                         candidate among several and never the only one. On
#                         Windows the certificates come from the system store
#                         instead.
rm -rf "$BUILD_SUB"
mkdir -p "$BUILD_SUB" || die "could not create $BUILD_SUB"

CONF_LOG="$BUILD_SUB/configure.log"
MAKE_LOG="$BUILD_SUB/make.log"
INST_LOG="$BUILD_SUB/install.log"

CONF_ARGS=(
    "$CONFIG_TARGET"
    $OSSL_OPTIONS
    --prefix="$PREFIX"
    --openssldir=/etc/ssl
)
[ -n "$CROSS" ] && CONF_ARGS+=( --cross-compile-prefix="$CROSS" )

log "configuring      ${CONF_ARGS[*]:0:1} no-shared no-asm ..."
(
    cd "$BUILD_SUB" && perl "$SRC_DIR/Configure" "${CONF_ARGS[@]}"
) > "$CONF_LOG" 2>&1 || die "OpenSSL's Configure failed. The last 25 lines:
$(tail -25 "$CONF_LOG" | sed 's/^/          /')
          Full log: $CONF_LOG"
ok "configured       --prefix=$PREFIX"

# build_libs, not all: the `openssl` command-line tool is most of the build
# and nothing here runs it.
log "building         make -j$JOBS build_libs"
( cd "$BUILD_SUB" && make -j"$JOBS" build_libs ) > "$MAKE_LOG" 2>&1 \
    || die "the OpenSSL build failed. The last 25 lines:
$(tail -25 "$MAKE_LOG" | sed 's/^/          /')
          Full log: $MAKE_LOG"

# install_dev installs headers and archives and nothing else -- no man pages,
# no apps, no certificate directory.
( cd "$BUILD_SUB" && make install_dev ) > "$INST_LOG" 2>&1 \
    || die "installing the OpenSSL headers and archives failed. The last 25 lines:
$(tail -25 "$INST_LOG" | sed 's/^/          /')
          Full log: $INST_LOG"

# Some targets install into lib64. Everything downstream says lib/, so make
# that true here once rather than in three callers.
if [ ! -d "$PREFIX/lib" ] && [ -d "$PREFIX/lib64" ]; then
    ln -s lib64 "$PREFIX/lib" || die "could not point $PREFIX/lib at lib64"
fi

[ -f "$PREFIX/lib/libssl.a" ]    || die "no libssl.a under $PREFIX/lib"
[ -f "$PREFIX/lib/libcrypto.a" ] || die "no libcrypto.a under $PREFIX/lib"
[ -f "$PREFIX/include/openssl/ssl.h" ] || die "no headers under $PREFIX/include"
printf '%s\n' "$OSSL_OPTIONS" > "$PREFIX/options"

# -L, because lib/ may be the symlink to lib64 made just above, and du on a
# symlink measures the link.
SZ="$(du -shL "$PREFIX/lib" 2>/dev/null | cut -f1)"
ok "libssl.a         $(du -h "$PREFIX/lib/libssl.a" | cut -f1)"
ok "libcrypto.a      $(du -h "$PREFIX/lib/libcrypto.a" | cut -f1)   (lib/ total $SZ)"

# ASSERTED, NOT ASSUMED.
#
# no-asm is the reason the Linux release can carry this at all. If a future
# edit drops it, the archives gain AVX-512 again and check_isa_baseline.sh
# fires thirty minutes later, during packaging, about a file nobody changed.
# So the question is asked here, where the answer is cheap and the cause is
# obvious. objdump is not on macOS, where this check is skipped rather than
# faked.
if command -v objdump >/dev/null 2>&1 && [ "$TARGET" != "macos-arm64" ] \
   && [ "$TARGET" != "macos-x86_64" ]; then
    OBJD="objdump"
    [ -n "$CROSS" ] && command -v "${CROSS}objdump" >/dev/null 2>&1 && OBJD="${CROSS}objdump"
    if "$OBJD" -d "$PREFIX/lib/libcrypto.a" 2>/dev/null \
            | grep -qE '%k[0-7]|%zmm[0-9]+|vpternlog|kmov'; then
        die "libcrypto.a still carries AVX-512 after no-asm. That is the one
     thing this build exists to prevent -- check_isa_baseline.sh would refuse
     the release and blame the miner. Do not ship this archive."
    fi
    ok "no AVX-512       checked in libcrypto.a, not assumed"
fi

printf '\n' >&2
printf '%s\n' "$PREFIX"
