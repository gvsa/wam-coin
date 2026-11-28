#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  bootstrap.sh -- turn a bare Ubuntu rootfs into a stranger's machine
# ===========================================================================
#
#      bash bootstrap.sh                    # inside the soak container only
#      VERSION=v0.1.15 bash bootstrap.sh
#
#  WHY THIS EXISTS
#
#  Everything this project tests, it tests on the machine that built it. That
#  machine has the toolchain, the source tree, the libraries the build pulled
#  in, and six months of apt history. A stranger has none of those, and the
#  things that break for a stranger break there and nowhere else.
#
#  So: a separate Linux instance on the laptop, created from a rootfs that
#  has never seen this project, with its own disk image and its own
#  filesystem, that cannot see the development tree at all. It gets the
#  release the way the website tells a stranger to get it -- download,
#  verify the signature, unpack -- and the pool the way an operator gets it,
#  by cloning the tag.
#
#  WHAT IT IS NOT
#
#  It is not the main system. It never touches C:\wam-blockchain-core, it
#  never touches the live network, and it never touches the signing key.
#  The only thing it shares with the laptop is the kernel.
#
#  THE NETWORK IS OPEN HERE AND SEALED LATER
#
#  This script needs the internet: that is the whole point of downloading
#  like a stranger. soak.sh, which runs afterwards, re-execs itself inside a
#  network namespace with nothing but loopback, so that nothing it does can
#  reach the live chain, the live pool or any host at all. Setup is open.
#  The soak is sealed.
# ===========================================================================
set -uo pipefail

VERSION="${VERSION:-v0.1.15}"
BASE="${BASE:-https://wamcoin.org}"
REPO="${REPO:-https://github.com/wamcoin-Project/wam-coin.git}"
HOME_DIR="${HOME_DIR:-/opt/soak}"

RED=$'\033[31m'; GRN=$'\033[32m'; YEL=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'
ok()   { printf '  %sok%s    %s\n'   "$GRN" "$OFF" "$1"; }
bad()  { printf '  %sFAIL%s  %s\n'   "$RED" "$OFF" "$1"; FAILED=$((FAILED+1)); }
note() { printf '  %s..%s    %s\n'   "$YEL" "$OFF" "$1"; }
FAILED=0

# ---------------------------------------------------------------------------
# 0. REFUSE TO RUN ANYWHERE BUT IN THE CONTAINER
#
# A bootstrap that apt-installs and clones is harmless in a throwaway
# instance and is vandalism on the machine somebody works on. The marker is
# written by the creation step and by nothing else.
# ---------------------------------------------------------------------------
if [ ! -f /etc/wam-soak-container ]; then
    printf '\n  %sRefused.%s This is the bootstrap for the soak container and\n' "$RED" "$OFF"
    printf '  /etc/wam-soak-container does not exist, so this is not it.\n\n'
    printf '  On the laptop, from an elevated PowerShell:\n\n'
    printf '    wsl --import wam-soak C:\\wam-soak\\fs C:\\wam-soak\\rootfs.tar.gz\n'
    printf '    wsl -d wam-soak -u root -- sh -c "touch /etc/wam-soak-container"\n\n'
    exit 2
fi
if [ -n "${CI:-}${GITHUB_ACTIONS:-}" ]; then
    printf '\n  %sRefused.%s This builds and later mines. Not on a hosted runner.\n\n' "$RED" "$OFF"
    exit 2
fi

printf '\n%sa stranger'"'"'s machine, from nothing%s\n\n' "$BLD" "$OFF"
printf '  kernel    : %s\n' "$(uname -r)"
printf '  distro    : %s\n' "$(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}")"
printf '  memory    : %s MB\n' "$(( $(grep -m1 MemTotal /proc/meminfo | tr -dc 0-9) / 1024 ))"
printf '  cpus      : %s\n' "$(nproc)"
printf '  version   : %s\n\n' "$VERSION"

# ---------------------------------------------------------------------------
# 1. THE PACKAGES A STRANGER HAS TO INSTALL, AND WHAT EACH IS FOR
#
# Listed one per line with a reason, because a reader who is deciding
# whether to trust this needs to see that none of them is a build toolchain
# for the node. The node arrives as a binary. The toolchain here is for the
# POOL's native addon, which an operator does build.
# ---------------------------------------------------------------------------
echo "=== 1. what a stranger has to install ==="
export DEBIAN_FRONTEND=noninteractive
PKGS=(
    ca-certificates        # to talk to wamcoin.org at all
    curl                   # to download the release
    gnupg                  # to verify its signature
    git                    # to clone the pool at the tag
    python3                # the harness and several checks
    redis-server           # the pool's ledger
    nodejs npm             # the pool and the explorer
    build-essential cmake  # the pool's RandomX addon, which operators build
    jq                     # reading the pool's own JSON back
    procps psmisc          # ps, kill, fuser -- the soak kills things
    util-linux             # unshare, for sealing the network
)
apt-get update -qq >/tmp/apt.log 2>&1 \
    && apt-get install -y -qq "${PKGS[@]}" >>/tmp/apt.log 2>&1 \
    && ok "$(echo "${PKGS[@]}" | wc -w) packages installed" \
    || bad "apt failed -- see /tmp/apt.log: $(tail -3 /tmp/apt.log | head -1)"

for need in curl gpg git python3 redis-server node npm cmake unshare; do
    command -v "$need" >/dev/null 2>&1 || bad "$need is still missing after apt"
done

mkdir -p "$HOME_DIR"/{dl,bin,repo,work}
cd "$HOME_DIR" || exit 2

# ---------------------------------------------------------------------------
# 2. DOWNLOAD THE WAY THE WEBSITE SAYS TO
#
# Not from the build tree, not from a cache, not from a path somebody typed
# in. The URLs on the download page, the checksums file, the detached
# signature and the project's own verifier -- the four things a stranger is
# told to fetch, fetched in that order.
# ---------------------------------------------------------------------------
echo
echo "=== 2. download, like a stranger ==="

fetch() {   # fetch URL DEST -- partial file never lands under the real name
    curl -fsSL --speed-limit 1024 --speed-time 60 -o "$2.part" "$1" \
        && mv "$2.part" "$2"
}

for f in "SHA256SUMS" "SHA256SUMS.asc"; do
    fetch "$BASE/downloads/$VERSION/$f" "dl/$f" \
        && ok "$f  ($(stat -c%s "dl/$f") bytes)" \
        || bad "$BASE/downloads/$VERSION/$f did not answer"
done
for f in "verify_release.sh" "SIGNING-KEY.asc"; do
    fetch "$BASE/$f" "dl/$f" && ok "$f" || bad "$BASE/$f did not answer"
done

# THE NAMES COME OUT OF THE SIGNED SUMS FILE, NOT OUT OF A GUESS.
#
# The first version of this built them: "wam-coin-${VERSION#v}-...". The
# published names keep the v -- wam-coin-v0.1.15-x86_64-linux-gnu.tar.gz --
# so both downloads 404'd and the whole container bootstrapped without a
# single binary in it. A stranger does not guess either: the sums file names
# every artifact, it is the file the signature covers, and reading it is the
# step that cannot drift when a naming convention changes.
NODE_TGZ="$(awk '{print $2}' dl/SHA256SUMS 2>/dev/null \
            | grep -E '^wam-coin-.*x86_64-linux-gnu\.tar\.gz$' | head -1)"
MINER_TGZ="$(awk '{print $2}' dl/SHA256SUMS 2>/dev/null \
             | grep -E '^wam-miner-.*x86_64-linux-gnu\.tar\.gz$' | head -1)"
if [ -z "$NODE_TGZ" ]; then
    bad "SHA256SUMS names no x86_64 linux node archive -- $(wc -l <dl/SHA256SUMS 2>/dev/null || echo 0) line(s) in it"
else
    note "the sums file names it [$NODE_TGZ]"
fi
for f in "$NODE_TGZ" "$MINER_TGZ"; do
    [ -n "$f" ] || continue
    fetch "$BASE/downloads/$VERSION/$f" "dl/$f" \
        && ok "$f  ($(stat -c%s "dl/$f") bytes)" \
        || bad "$BASE/downloads/$VERSION/$f did not answer"
done

# ---------------------------------------------------------------------------
# 3. VERIFY WITH THE PROJECT'S OWN VERIFIER, ON A MACHINE WITH NO KEYRING
#
# The developer's machine has the signing key in its keyring from the day it
# was made. A stranger imports it from the site, which is the step most
# likely to be wrong in the instructions and the one nobody here ever runs.
# ---------------------------------------------------------------------------
echo
echo "=== 3. verify, with nothing already trusted ==="
if [ -f dl/SIGNING-KEY.asc ]; then
    gpg --quiet --import dl/SIGNING-KEY.asc 2>/tmp/gpg.log \
        && ok "signing key imported into an empty keyring" \
        || bad "gpg refused the signing key: $(head -1 /tmp/gpg.log)"
fi
if [ -f dl/verify_release.sh ]; then
    ( cd dl && bash verify_release.sh . >/tmp/verify.log 2>&1 ) \
        && ok "verify_release.sh accepted the download" \
        || bad "verify_release.sh refused: $(grep -m1 -iE 'fail|refus|bad|error' /tmp/verify.log || tail -1 /tmp/verify.log)"
fi

# ---------------------------------------------------------------------------
# 4. UNPACK AND SEE WHETHER THE BINARIES EVEN RUN HERE
#
# They were built on Ubuntu 22.04. This is 24.04. A stranger on the current
# LTS is the common case and nobody here has ever tried it.
# ---------------------------------------------------------------------------
echo
echo "=== 4. do the binaries run on a distro we did not build on? ==="
for t in "$NODE_TGZ" "$MINER_TGZ"; do
    [ -f "dl/$t" ] || continue
    tar xzf "dl/$t" -C bin --strip-components=1 2>/dev/null \
        || tar xzf "dl/$t" -C bin 2>/dev/null \
        || bad "$t would not unpack"
done
WAMD="$(find bin -name wamd -type f | head -1)"
MINER="$(find bin -name 'wam-miner*' -type f -perm -u+x | head -1)"
if [ -n "$WAMD" ]; then
    if "$WAMD" -version >/tmp/ver.log 2>&1; then
        ok "wamd runs here: $(head -1 /tmp/ver.log)"
    else
        bad "wamd will not run on this distro: $(head -2 /tmp/ver.log | tail -1)"
        note "ldd says: $(ldd "$WAMD" 2>&1 | grep -c 'not found') missing libraries"
        ldd "$WAMD" 2>&1 | grep 'not found' | head -5 | sed 's/^/        /'
    fi
else
    bad "no wamd in the downloaded archive"
fi
# --help, NOT --version. The first run of this reported "wam-miner will not
# run on this distro" as a release defect. It runs perfectly: ldd resolves
# every library and the binary started and answered. What it said was
# `error: unknown option '--version'`, because the miner has no such flag
# and this script invented one -- the second time in an hour that a harness
# here failed a working thing on a flag nobody checked.
#
# That the miner has no --version at all is a small real gap: an operator
# holding the binary cannot ask it which release it is from. Noted, not
# failed, because it is a missing convenience and not a broken download.
if [ -n "$MINER" ]; then
    if "$MINER" --help >/tmp/miner.log 2>&1; then
        ok "wam-miner runs here: $(head -1 /tmp/miner.log)"
    else
        bad "wam-miner will not run on this distro: $(head -1 /tmp/miner.log)"
        ldd "$MINER" 2>&1 | grep 'not found' | head -5 | sed 's/^/        /'
    fi
    "$MINER" --version >/dev/null 2>&1 \
        || note "the miner has no --version; an operator cannot ask the binary which release it is"
fi

# ---------------------------------------------------------------------------
# 5. THE POOL, THE WAY AN OPERATOR GETS IT
#
# The release ships binaries. The pool is JavaScript and a native addon, and
# docs/POOL_OPERATOR.md tells an operator to clone the tag and build it. So
# that is what happens here, at the tag, with no development tree in sight.
# ---------------------------------------------------------------------------
echo
echo "=== 5. the pool, cloned at the tag ==="
if [ ! -d repo/.git ]; then
    git clone --quiet --depth 1 --branch "$VERSION" "$REPO" repo 2>/tmp/git.log \
        && ok "cloned $VERSION" \
        || bad "git clone failed: $(head -2 /tmp/git.log | tail -1)"
fi
if [ ! -d repo/pool ]; then
    bad "the clone has no pool/ directory"
else
    # WHICH COMMAND, AND WHY IT MATTERS WHICH.
    #
    # The first run here ran `npm ci` and failed: the published v0.1.15 tag
    # carries no pool/package-lock.json. That is not a defect -- the
    # lockfile was added on 26 November, five days after the tag -- but it
    # IS the fact a stranger meets today, and what it means is worth saying
    # out loud: with no lockfile, `npm install` resolves whatever the
    # registry serves this afternoon, which is not the tree anybody tested.
    #
    # So: ci when there is a lockfile, install when there is not, and say
    # which one it had to use. The docs say `npm install`, which is correct
    # for the tag as published and will want changing when the next release
    # ships with the lockfile in it.
    #
    # NOT --silent either: the first run reported "npm ci failed:" with
    # nothing after the colon, because --silent suppresses the error along
    # with the progress and npm wrote the reason into ~/.npm/_logs where
    # nobody was looking.
    if [ -f repo/pool/package-lock.json ]; then
        NPM_CMD="ci"
    else
        NPM_CMD="install"
        note "this tag carries no pool/package-lock.json, so npm resolves versions today rather than installing the tested tree"
    fi
    # --omit=dev is dropped when the next step is `npm test`, which the
    # operator doc tells an operator to run and which needs the dev tree.
    if ( cd repo/pool && npm "$NPM_CMD" --no-audit --no-fund ) >/tmp/npm.log 2>&1; then
        ok "pool dependencies installed with npm $NPM_CMD"
    else
        bad "npm $NPM_CMD failed:"
        grep -iE 'npm (err|error|warn)|cannot|ENOENT|EACCES|not found' /tmp/npm.log \
            | head -6 | sed 's/^/          /'
        [ -s /tmp/npm.log ] || printf '          /tmp/npm.log is empty\n'
        for L in /root/.npm/_logs/*-debug-0.log; do
            [ -e "$L" ] && { printf '          from %s:\n' "$L"
                             grep -iE 'error|fail' "$L" | tail -4 | sed 's/^/            /'; break; }
        done
    fi
fi

# ---------------------------------------------------------------------------
# 6. THE REST OF THE DOCUMENTED SETUP, VERBATIM
#
# docs/POOL_OPERATOR.md, "Setup", says:
#
#     npm install
#     npm run build:native
#     npm test
#     node server.js
#
# The first version of this script ran the first line and stopped, then
# started the pool and reported "the pool would not start" with a Node
# module trace -- which reads like a broken release and is nothing of the
# kind. It is what happens when a harness skips a documented step.
#
# So the steps are run as written, in order, and each one is named. That is
# also the only way this answers the question it exists to answer: does the
# documented setup work on a machine that has never built anything.
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 6. RUN THE DOCUMENT, NOT A COPY OF IT
#
# docs/POOL_OPERATOR.md has a Setup section with a fenced block of commands.
# The first version of this script contained a hand-copied version of those
# commands, and promptly disagreed with them: it skipped `npm run
# build:native` and then reported "the pool would not start" with a Node
# module trace, which reads like a broken release and is nothing of the
# kind.
#
# A copy of a document drifts from the document. So this reads the block out
# of the file and runs the lines, in order, in one shell so that `cd`
# carries. If a line fails, the line is the finding -- quoted exactly as a
# reader would have typed it.
#
# This is the general form of a defect that was found by running it once:
# `npm run build:native` was `node-gyp rebuild`, which on a machine with no
# RandomX says `fatal error: randomx.h: No such file or directory`. An
# operator reading that has no idea they are missing a step, and the step
# was not in the document either. Both are fixed; what stops it coming back
# somewhere else is that the document is now executed rather than admired.
#
# Add a Setup block to another document and point DOC_BLOCKS at it, and that
# one is executed too.
# ---------------------------------------------------------------------------
echo
echo "=== 6. the documented setup, read out of the document and run ==="
DOC_BLOCKS="${DOC_BLOCKS:-repo/docs/POOL_OPERATOR.md}"
for DOC in $DOC_BLOCKS; do
    [ -f "$DOC" ] || { bad "$DOC is not in this checkout"; continue; }
    BLOCK="$(awk '/^## Setup/{s=1} s && /^```bash/{f=1; next} f && /^```/{exit} f' "$DOC")"
    if [ -z "$BLOCK" ]; then
        bad "$DOC has no Setup block to run"
        continue
    fi
    note "$DOC: $(printf '%s\n' "$BLOCK" | grep -cvE '^\s*(#|$)') command(s)"

    # One shell for the whole block, so `cd pool` carries to the next line.
    # THE DOCUMENT'S OWN COMMENTS MUST NOT EAT THE ERROR HANDLER.
    #
    # The first version wrote `<line> || { echo FAILED; exit 9; }`. The
    # document's first line ends in `# builds librandomx; the addon needs
    # it`, so the comment swallowed the handler, the failure was not caught,
    # and the run carried on to blame the NEXT line -- it reported `cd pool`
    # as the broken command when the broken command was the one above it.
    # The status goes on its own line instead, where no comment reaches it.
    #
    # And the block runs from the root of the checkout, which is the
    # document's directory's parent -- not its grandparent, which is where
    # the first version started and why `cd pool` could not find pool.
    {
        printf 'set -u\ncd "%s"\n' "$(cd "$(dirname "$DOC")/.." && pwd)"
        printf '%s\n' "$BLOCK" | while IFS= read -r line; do
            case "$line" in
                ''|'#'*)        continue ;;
                # SINGLE QUOTES. The line being echoed is a command line, and
                # a command line contains `$`. Printed inside a double-quoted
                # echo under `set -u`, `$EDITOR config.json` expanded to
                # "EDITOR: unbound variable" and killed the run three lines
                # into the document -- the harness tripping over the very
                # text it was quoting.
                *'$EDITOR'*)    printf "echo 'SKIP %s  (needs a person)'\n" "$line"; continue ;;
                'node server.js'*) printf "echo 'SKIP %s  (started by the soak, not here)'\n" "$line"; continue ;;
            esac
            printf "echo 'LINE %s'\n" "$line"
            printf '%s\n' "$line"
            printf "if [ \$? -ne 0 ]; then echo 'FAILED-LINE %s'; exit 9; fi\n" "$line"
        done
        printf 'echo ALL-LINES-OK\n'
    } > /tmp/doc_setup.sh
    bash /tmp/doc_setup.sh >/tmp/doc_setup.log 2>&1
    if grep -q ALL-LINES-OK /tmp/doc_setup.log; then
        ok "every command in $DOC's Setup block worked on a machine that had only read it"
        grep '^LINE ' /tmp/doc_setup.log | sed 's/^LINE /          ran: /'
        grep '^SKIP ' /tmp/doc_setup.log | sed 's/^SKIP /          skipped: /'
    else
        FAILING="$(grep -m1 '^FAILED-LINE ' /tmp/doc_setup.log | sed 's/^FAILED-LINE //')"
        bad "$DOC tells an operator to run a command that does not work:"
        printf '          %s\n' "${FAILING:-(no line reported; see /tmp/doc_setup.log)}"
        grep -iE 'error|cannot|not found|No such|fatal' /tmp/doc_setup.log \
            | grep -v '^LINE ' | head -5 | sed 's/^/            /'
    fi
done

echo
if [ "$FAILED" -gt 0 ]; then
    printf '  %s%d step(s) failed. Each one is something a stranger meets.%s\n\n' \
           "$RED" "$FAILED" "$OFF"
    exit 1
fi
printf '  %s%sthe container is a stranger holding a verified release%s\n' "$GRN" "$BLD" "$OFF"
printf '  next: bash %s/repo/scripts/test/soak.sh\n\n' "$HOME_DIR"
