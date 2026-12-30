#!/bin/bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  release_note.sh -- the note inside every archive, for every platform
# ===========================================================================
#
#      bash scripts/release_note.sh --platform linux       --version v0.1.8
#      bash scripts/release_note.sh --platform windows     --version v0.1.8
#      bash scripts/release_note.sh --platform macos-arm64 --version v0.1.8
#      bash scripts/release_note.sh --platform linux-arm64 --version v0.1.8
#
#      --with-gui      this release has a wallet, so the note names its file
#      --part wallet   the note that goes in the wallet's own archive
#
#  It prints the note and nothing else, so it can be read by a test.
#  scripts/test/test_release_note.sh reads all of them in a second, with no
#  binaries, no archive and no runner.
#
#  ONE FILE FOR ALL THREE PLATFORMS
#
#  The Linux note used to be written by package_release.sh and the other two
#  here. The Linux one then went on telling people to install two libraries
#  the node had stopped needing, and to use a test network that had given way
#  to the real one, through five releases. What is the same for everybody is
#  written once below; only what differs is chosen by platform.
#
#  WHAT BELONGS HERE
#
#  Only what was done to the files being packed, stated so that a stranger can
#  check it. When a step is removed from a release, its sentence is removed
#  here on the same day. Anything not measured goes in the "What is NOT
#  claimed" list.
#
#  bash 3.2, which is what a Mac ships, reads neither a heredoc nested in
#  another nor one inside $( ). So these are plain heredocs, one after another.
# ===========================================================================

set -uo pipefail

PLATFORM=""; VERSION=""; WITH_GUI=0; PART="node"

while [ $# -gt 0 ]; do
    case "$1" in
        --platform) PLATFORM="${2:-}"; shift 2 ;;
        --version)  VERSION="${2:-}";  shift 2 ;;
        --with-gui) WITH_GUI=1;         shift 1 ;;
        --part)     PART="${2:-}";     shift 2 ;;
        -h|--help)  sed -n '5,36p' "$0"; exit 0 ;;
        *) printf 'unknown argument: %s\n' "$1" >&2; exit 2 ;;
    esac
done

[ -n "$PLATFORM" ] && [ -n "$VERSION" ] || {
    printf 'usage: %s --platform PLATFORM --version vX.Y.Z\n' "${0##*/}" >&2
    exit 2; }
case "$VERSION" in v*) ;; *) VERSION="v$VERSION" ;; esac
case "$PART" in
    node|wallet) ;;
    *) printf 'release_note.sh: unknown part: %s\n' "$PART" >&2; exit 2 ;;
esac

# Whole paragraphs, wrapped here, and never fragments dropped into the middle
# of a sentence: where a fragment ends is not where a line should break.
case "$PLATFORM" in
    linux)
        TRIPLET="x86_64-linux-gnu"; EXT="tar.gz"; SYSTEM="Linux"
        BUILT="Compiled on Ubuntu 22.04, on a machine of this project. It runs on any 64-bit
Intel or AMD processor and needs nothing installed beyond glibc 2.35 or newer:
Ubuntu 22.04, Debian 12, or anything of that age. DEPENDENCIES.txt has the
measurements."
        ;;
    linux-arm64)
        TRIPLET="aarch64-linux-gnu"; EXT="tar.gz"; SYSTEM="Linux"
        BUILT="Cross-compiled on Linux, on a machine of this project, and then run on
64-bit ARM. It runs on ARMv8-A or newer (such as Raspberry Pi 4 or ARM
servers) and needs nothing installed beyond glibc 2.35 or newer: Ubuntu
22.04, Debian 12, or anything of that age. DEPENDENCIES.txt has the
measurements."
        ;;
    windows)
        TRIPLET="x86_64-w64-mingw32"; EXT="zip"; SYSTEM="Windows"
        BUILT="Cross-compiled on Linux, on a machine of this project, and then run on
Windows. It needs nothing installed: no WSL, and no Linux."
        ;;
    macos-arm64)
        TRIPLET="arm64-apple-darwin"; EXT="tar.gz"; SYSTEM="macOS"
        BUILT="Cross-compiled on Linux, on a machine of this project, the way Bitcoin Core
makes its own, and then run on a Mac. It runs on Apple Silicon, on macOS 11
or newer."
        ;;
    macos-x86_64)
        TRIPLET="x86_64-apple-darwin"; EXT="tar.gz"; SYSTEM="macOS"
        BUILT="Compiled on a Mac. It runs on an Intel Mac, on macOS 11 or newer."
        ;;
    *)
        printf 'release_note.sh: unknown platform: %s\n' "$PLATFORM" >&2
        exit 2 ;;
esac

# ---------------------------------------------------------------------------
if [ "$PART" = "wallet" ]; then
    printf 'WAM Coin graphical wallet %s -- %s\n' "$VERSION" "$TRIPLET"
else
    printf 'WAM Coin %s -- %s\n' "$VERSION" "$TRIPLET"
fi

# --- check it --------------------------------------------------------------
#
# The checker and the key come from the repository and the archive from our own
# server, so that one host cannot replace both.
D="https://wamcoin.org/downloads/$VERSION"
R="https://gitlab.com/WAMCoin/wam-coin/-/raw/main"
printf '\nCHECK IT BEFORE YOU RUN IT\n--------------------------\n'
if [ "$PLATFORM" = "windows" ]; then
    cat <<TXT
In PowerShell, in the folder that holds the file you downloaded:

  curl.exe -LO $D/SHA256SUMS
  curl.exe -LO $D/SHA256SUMS.asc
  curl.exe -LO $R/SIGNING-KEY.asc
  curl.exe -LO $R/scripts/verify_release.ps1
  powershell -ExecutionPolicy Bypass -File verify_release.ps1
TXT
else
    cat <<TXT
In the folder that holds the file you downloaded:

  curl -LO $D/SHA256SUMS
  curl -LO $D/SHA256SUMS.asc
  curl -LO $R/SIGNING-KEY.asc
  curl -LO $R/scripts/verify_release.sh
  bash verify_release.sh .
TXT
fi
cat <<'TXT'

It checks who signed the list, and that every file there is the one that was
signed. The key is kept offline. Its fingerprint is published at
https://wamcoin.org/security/ and in SECURITY.md in the source:

  4BD4 A8D3 AFD4 3F5C BCB5  00E2 3798 462F E00A DBA4

If the check refuses, do not run anything in that folder.
TXT

# --- what is here, and how to start it --------------------------------------
if [ "$PART" = "wallet" ]; then
    if [ "$PLATFORM" = "windows" ]; then
        printf '\nOPEN IT\n-------\n  bin\\wam-qt.exe       double-click it\n'
    else
        printf '\nOPEN IT\n-------\n  ./bin/wam-qt\n'
    fi
    { [ "$PLATFORM" = "linux" ] || [ "$PLATFORM" = "linux-arm64" ]; } && cat <<'TXT'

The libraries it needs are in lib/, beside bin/. Keep the two together.
TXT
    cat <<'TXT'

It is the same node with a window. It keeps the chain and your wallet in the
same data directory as wamd, so use it instead of wamd and never both at once
on one directory. If wamd is running, stop it first. Nothing else is needed.

Make a backup of your wallet before you receive anything: File, Backup Wallet.
TXT
else
    printf '\nWHAT IS HERE\n------------\n'
    if [ "$PLATFORM" = "windows" ]; then
        cat <<'TXT'
  bin\wamd.exe          the node
  bin\wam-cli.exe       asks a running node
  bin\wam-tx.exe        builds and reads raw transactions
  bin\wam-util.exe      small tools
  bin\wam-wallet.exe    wallet maintenance, offline
TXT
    else
        cat <<'TXT'
  bin/wamd              the node
  bin/wam-cli           asks a running node
  bin/wam-tx            builds and reads raw transactions
  bin/wam-util          small tools
  bin/wam-wallet        wallet maintenance, offline
TXT
    fi
    printf '\nThe miner is a file of its own, beside this one:\n\n'
    printf '  wam-miner-%s-%s.%s\n' "$VERSION" "$TRIPLET" "$EXT"
    # The node has to name the wallet's file, or the wallet is a download
    # nobody is told about. And only when there is one.
    if [ "$WITH_GUI" = "1" ]; then
        printf '\nSo is the wallet with a window. Use it instead of wamd, never both at once\n'
        printf 'on one data directory:\n\n'
        printf '  wam-qt-%s-%s.%s\n' "$VERSION" "$TRIPLET" "$EXT"
    fi

    printf '\nSTART A NODE\n------------\n'
    if [ "$PLATFORM" = "windows" ]; then
        cat <<'TXT'
  bin\wamd.exe                          leave this window open
  bin\wam-cli.exe getblockchaininfo     in a second window
  bin\wam-cli.exe getsupplyinfo
  bin\wam-cli.exe stop
TXT
    else
        cat <<'TXT'
  ./bin/wamd -daemon
  ./bin/wam-cli getblockchaininfo
  ./bin/wam-cli getsupplyinfo
  ./bin/wam-cli stop
TXT
    fi
    cat <<'TXT'

It finds the network by itself, fetches the chain, and checks every block for
itself. It trusts nobody, including us.
TXT
fi

# --- what each system says about a file it does not know --------------------
if [ "$SYSTEM" = "macOS" ]; then
    cat <<'TXT'

macOS MAY REFUSE THESE FILES THE FIRST TIME
-------------------------------------------
Apple approves programs through a paid developer account, and this project has
none. Once the check above has passed, this removes the mark macOS puts on
downloads, from these files and nothing else:

  xattr -d com.apple.quarantine bin/*
TXT
fi

if [ "$PLATFORM" = "windows" ] && [ "$PART" = "node" ]; then
    cat <<'WARN'

YOUR ANTIVIRUS WILL PROBABLY OBJECT TO THE MINER, AND IT IS WRONG.

On 12 September, during testing, Windows Defender deleted wam-miner.exe
fourteen seconds after it started hashing and called it

    Trojan:Win32/Bearfoos.A!ml      (Severe)

!ml means a machine-learning guess. A program that opens a network
connection and then uses every core is behaving exactly like the
cryptojacking malware that infects people's computers without asking, and
no scanner can tell the two apart by behaviour -- the difference is that
you chose this one and it mines to your address only.

We have not paid for a publisher certificate, which is the only thing that
removes the warning, so we are telling you about it instead of letting it
surprise you. What to do:

  1. Check the file yourself, as above. The signature is proof that these are
     the bytes we made. An antivirus verdict is an opinion; a signature is
     evidence.
  2. If you want to run it, allow that one file by name in your antivirus
     -- not a whole folder, and never the whole machine.
  3. If you would rather not, do not. The node in this archive is not a
     miner and is not usually flagged, and you can run a node without ever
     mining.

Anyone claiming to be us and asking you to switch your antivirus off
entirely is not us.
WARN
fi

# --- what was done, and what was not ----------------------------------------
cat <<TXT

HOW IT WAS MADE, AND WHAT WAS CHECKED
-------------------------------------
$BUILT

On $SYSTEM, before these files were signed:

  * this coin's consensus tests passed: the supply, the treasury rule, the
    lock on the founder's reserve, and the difficulty rule
TXT
if [ "$PART" = "wallet" ]; then
    cat <<'TXT'
  * the wallet started, on a private chain of its own, and finished loading
TXT
else
    cat <<'TXT'
  * the miner matched the published vectors of RandomX and SHA-256. One that
    did not would hash all day, find nothing, and report no error
  * the node accepted a block built by the miner, on a private chain of their
    own that nobody else is on
TXT
fi
cat <<'TXT'

What is NOT claimed:

  * these are not reproducible builds. The signature proves these are the files
    we made. It does not prove they were compiled from the published source.
    If that matters to you, build it yourself; docs/BUILD.md has the steps
  * there has been no paid security audit
TXT
[ "$SYSTEM" = "macOS" ] && cat <<'TXT'
  * nobody on this project owns a Mac, so nobody here has used these by hand
TXT
printf '\nSource and downloads: https://wamcoin.org\n'
