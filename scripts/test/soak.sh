#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  soak.sh -- break a published release for a day and see what is still true
# ===========================================================================
#
#      bash scripts/test/soak.sh                # 24 hours
#      HOURS=0.1 bash scripts/test/soak.sh      # six minutes, to prove it runs
#      FAULTS="blip-oom reorg" bash scripts/test/soak.sh
#
#  WHY THIS EXISTS, SAID PLAINLY
#
#  Every harness this project had asks "does it work?". stranger.sh installs
#  a release the way a stranger does and checks that everything starts.
#  isolated_network.sh builds a network and watches it agree. Both pass.
#  Both passed on 27 November 2026, the same week three outside reporters
#  sent nineteen findings, and not one of those findings was reachable by
#  either harness -- because every one of them lives on the other side of a
#  failure:
#
#    Redis refuses one write for three seconds while a block is found
#    a credit throws once and the block strands, and then the chain reorgs
#    a timestamp is pushed two hours forward
#
#  Nothing here had ever made a dependency fail. That is the whole gap, and
#  it is not a tool we were missing. It is a question nobody asked.
#
#  So this asks it. It brings up the released binaries, mines real blocks
#  through the real pool into a real Redis, and then spends a day breaking
#  things on purpose -- and after every single break it re-reads the
#  sentences in soak_invariants.py that must never be false. A fault the
#  system survives is a line in the log. A fault that makes one of those
#  sentences false is a defect, named, with the block and the numbers.
#
#  WHERE IT RUNS, AND WHERE IT MUST NOT
#
#  In the soak container and nowhere else: a separate Linux instance on the
#  laptop with its own disk image, built by scripts/test/container/
#  bootstrap.sh from a rootfs that has never seen this project. It does not
#  touch the development tree, the live network, the live pool, or the
#  signing key.
#
#  It seals its own network before it starts. Everything below runs inside a
#  namespace that has loopback and nothing else: no route to a seed node, no
#  DNS, no way to reach anything at all. A soak that could accidentally
#  speak to the live chain is not isolation, it is a near miss waiting for
#  the one run where it matters.
#
#  AND IT MINES, SO IT NEVER RUNS ON A HOSTED RUNNER
#
#  A miner on hosted CI suspended this project's GitHub account on
#  2026-09-24, on release day, and took the website and every download link
#  down with it. The refusal below is not a formality.
# ===========================================================================
set -uo pipefail

HOURS="${HOURS:-24}"
HOME_DIR="${HOME_DIR:-/opt/soak}"
WORK="${WORK:-$HOME_DIR/work}"
PREFIX="${PREFIX:-soak}"
REDIS_PORT="${REDIS_PORT:-16399}"
POOL_API="${POOL_API:-18080}"
STRATUM="${STRATUM:-13333}"
N1_P=29444; N1_R=29445; N2_P=29446; N2_R=29447

RED=$'\033[31m'; GRN=$'\033[32m'; YEL=$'\033[33m'; DIM=$'\033[2m'
BLD=$'\033[1m'; OFF=$'\033[0m'

# ---------------------------------------------------------------------------
#  0. REFUSALS
# ---------------------------------------------------------------------------
if [ -z "${WAM_ALLOW_CI_MINING:-}" ] \
   && { [ -n "${CI:-}" ] || [ -n "${GITHUB_ACTIONS:-}" ] \
        || [ -n "${GITLAB_CI:-}" ] || [ -n "${BUILDKITE:-}" ]; }; then
    printf '\n  %sRefused.%s This harness MINES and is on a CI runner.\n' "$RED" "$OFF"
    printf '  A miner on a hosted runner suspended this project'"'"'s GitHub\n'
    printf '  account on 2026-09-24, on release day.\n\n'
    exit 2
fi
if [ ! -f /etc/wam-soak-container ] && [ "${WAM_SOAK_ANYWHERE:-0}" != "1" ]; then
    printf '\n  %sRefused.%s This fills disks, kills processes and mines for\n' "$RED" "$OFF"
    printf '  hours. It belongs in the soak container, which is the only\n'
    printf '  place /etc/wam-soak-container exists.\n\n'
    printf '    wsl -d wam-soak -- bash %s\n\n' "$HOME_DIR/repo/scripts/test/soak.sh"
    exit 2
fi

# ---------------------------------------------------------------------------
#  1. SEAL THE NETWORK, THEN COME BACK IN
#
#  unshare -rn gives an unprivileged network namespace: no interfaces except
#  a loopback that starts down, no routes, no DNS. Everything this soak runs
#  speaks over 127.0.0.1, so loopback is all it needs and all it gets.
# ---------------------------------------------------------------------------
if [ -z "${WAM_SOAK_SEALED:-}" ]; then
    # -m as well as -rn: a mount namespace of its own, so that the tmpfs the
    # disk-full fault needs can be mounted without touching anything outside
    # this run, and so that it disappears with the process. Without it the
    # mount is refused and that fault silently never happens -- the first
    # container run printed "no tmpfs, so the disk-full fault will be
    # skipped" and nobody would have asked why.
    if command -v unshare >/dev/null 2>&1 && unshare -rnm --fork true >/dev/null 2>&1; then
        export WAM_SOAK_SEALED=1
        # `exec bash "$@"`, not `exec "$@"`. The re-exec hands back the path
        # this script was started from, and a file invoked as `bash soak.sh`
        # need not carry an executable bit -- the first run inside the
        # container died on "cannot execute: Permission denied" after doing
        # all its setup, which is a confusing way to say "chmod". Naming the
        # interpreter makes the seal work however the script was invoked.
        exec unshare -rnm --fork -- bash -c \
             'ip link set lo up 2>/dev/null; exec bash "$@"' _ "$0" "$@"
    fi
    printf '\n  %sRefused.%s unshare(1) could not make a network namespace, so\n' "$RED" "$OFF"
    printf '  this run could reach the live network. Not starting.\n\n'
    exit 2
fi

mkdir -p "$WORK"
LOG="$WORK/soak.log"
: > "$LOG"

say()  { printf '%s\n' "$*" | tee -a "$LOG"; }
ok()   { printf '  %sok%s     %s\n'  "$GRN" "$OFF" "$1" | tee -a "$LOG"; }
bad()  { printf '  %sBROKEN%s %s\n'  "$RED" "$OFF" "$1" | tee -a "$LOG"; }
note() { printf '  %s..%s     %s\n'  "$DIM" "$OFF" "$1" | tee -a "$LOG"; }

# -L, BECAUSE A SYMLINK IS HOW A REHEARSAL POINTS AT A BUILD TREE.
#
# `find -type f` does not match a symlink, so the first rehearsal of this
# harness resolved the node to the empty string, fell through to a fallback
# that produced `//wamd`, and reported a missing file at a path that has
# never existed. A harness whose error message names the wrong thing costs
# more than no harness.
WAMD_PATH="$(find -L "$HOME_DIR/bin" -name wamd -type f 2>/dev/null | head -1)"
if [ -z "$WAMD_PATH" ]; then
    printf '\n  %sno wamd under %s/bin -- run container/bootstrap.sh first%s\n\n' \
           "$RED" "$HOME_DIR" "$OFF"; exit 2
fi
BIN="$(dirname "$WAMD_PATH")"
MINER="$(find -L "$HOME_DIR/bin" -name 'wam-miner*' -type f -perm -u+x 2>/dev/null | head -1)"
REPO="$HOME_DIR/repo"
for need in "$BIN/wamd" "$BIN/wam-cli" "$REPO/pool/server.js"; do
    [ -e "$need" ] || { printf '\n  %smissing: %s -- run container/bootstrap.sh first%s\n\n' \
                        "$RED" "$need" "$OFF"; exit 2; }
done

N1="$WORK/n1"; N2="$WORK/n2"
P_N1=""; P_N2=""; P_REDIS=""; P_POOL=""; P_MINER=""
cleanup() {
    for p in "$P_MINER" "$P_POOL" "$P_N1" "$P_N2" "$P_REDIS"; do
        [ -n "$p" ] && kill -9 "$p" 2>/dev/null
    done
    umount "$N2/data" 2>/dev/null
}
trap cleanup EXIT INT TERM

# ---------------------------------------------------------------------------
#  2. THE WORLD
# ---------------------------------------------------------------------------
RPCUSER="soak"
RPCPASS="$(head -c 18 /dev/urandom | od -An -tx1 | tr -d ' \n')"
REDISPASS="$(head -c 18 /dev/urandom | od -An -tx1 | tr -d ' \n')"
export SOAK_REDIS_PASS="$REDISPASS" SOAK_RPC_PASS="$RPCPASS"

mknode() {   # mknode DIR P2P RPC [PEER]
    mkdir -p "$1/data"
    # rpcauth, not rpcpassword: the node then still writes .cookie, and
    # nothing this harness starts carries a password in argv. One of the
    # invariants checks that on live processes, so a harness that cheated
    # here would fail its own run.
    local auth
    auth="$(RPCPASS="$RPCPASS" RPCUSER="$RPCUSER" python3 - <<'PY'
import hashlib, hmac, os
salt = os.urandom(16).hex()
h = hmac.new(salt.encode(), os.environ["RPCPASS"].encode(), hashlib.sha256)
print("%s:%s$%s" % (os.environ["RPCUSER"], salt, h.hexdigest()))
PY
)"
    ( umask 077; {
        echo "regtest=1"; echo "[regtest]"
        echo "port=$2"; echo "rpcport=$3"
        echo "bind=127.0.0.1"; echo "rpcbind=127.0.0.1"; echo "dnsseed=0"
        echo "rpcauth=$auth"
        [ -n "${4:-}" ] && echo "addnode=127.0.0.1:$4"
        echo "fallbackfee=0.0002"
    } > "$1/data/wam.conf" )
}

cli1() { "$BIN/wam-cli" -regtest -datadir="$N1/data" -rpcport=$N1_R "$@" 2>/dev/null; }
cli2() { "$BIN/wam-cli" -regtest -datadir="$N2/data" -rpcport=$N2_R "$@" 2>/dev/null; }
rcli() { REDISCLI_AUTH="$REDISPASS" redis-cli -p "$REDIS_PORT" --no-auth-warning --raw "$@" 2>/dev/null; }

# EVERY NUMBER OUT OF REDIS GOES THROUGH HERE.
#
# A redis that is down, paused, or refusing writes returns an empty string
# or an error, and `$(( $(rcli LLEN ...) + 1 ))` on an empty string is a
# FATAL expansion error in bash: it does not return non-zero, it ends the
# script. That is not theoretical -- a stray `${_:-}` in f_redis_down made
# one value "0after", bash said "value too great for base", and the
# twenty-four hour run stopped dead at fault four and printed a tidy
# summary as though it had finished. Three launches were spent looking for
# a signal that was never sent.
#
# And this harness exists to break redis on purpose, so empty is the normal
# case, not the edge one.
rnum() {
    local v; v="$(rcli "$@")"
    case "$v" in
        ''|*[!0-9]*) printf '0' ;;
        *)           printf '%s' "$v" ;;
    esac
}

start_node() {   # start_node 1|2
    if [ "$1" = 1 ]; then
        "$BIN/wamd" -datadir="$N1/data" -printtoconsole=0 >>"$WORK/n1.out" 2>&1 &
        P_N1=$!
    else
        "$BIN/wamd" -datadir="$N2/data" -printtoconsole=0 >>"$WORK/n2.out" 2>&1 &
        P_N2=$!
    fi
}
wait_node() {    # wait_node 1|2
    for _ in $(seq 1 90); do
        if [ "$1" = 1 ]; then cli1 getblockcount >/dev/null 2>&1 && return 0
        else cli2 getblockcount >/dev/null 2>&1 && return 0; fi
        sleep 1
    done
    return 1
}

# APPEND-ONLY, BECAUSE OTHERWISE "REDIS RESTARTS" IS A RESET BUTTON.
#
# The first real rehearsal ran redis with --save '' --appendonly no, which
# is right for a throwaway instance and wrong for this. The redis-down fault
# killed it at round 4 and it came back empty: every block record, every
# balance and every share gone, and the remaining ten faults ran against a
# pool with nothing in its books -- "survived" eleven times, proving
# nothing. A production pool's redis persists, so this one does too, and
# the fault then means what it is supposed to mean.
start_redis() {
    # No --appenddirname: that is Redis 7 and up, and Ubuntu 22.04 ships 6.x,
    # where it is an unknown option and the server exits. The soak container
    # is 24.04 and would have taken it; a harness that only runs on the
    # newest thing is a harness that cannot be rehearsed anywhere else.
    redis-server --port "$REDIS_PORT" --bind 127.0.0.1 \
                 --appendonly yes --appendfsync everysec \
                 --requirepass "$REDISPASS" \
                 --dir "$WORK" >>"$WORK/redis.log" 2>&1 &
    P_REDIS=$!
    for _ in $(seq 1 30); do [ "$(rcli PING)" = PONG ] && return 0; sleep 1; done
    return 1
}

start_pool() {
    node "$REPO/pool/server.js" --config "$WORK/pool.json" \
        >>"$WORK/pool.out" 2>&1 &
    P_POOL=$!
    for _ in $(seq 1 90); do
        curl -fs --max-time 4 -o /dev/null "http://127.0.0.1:$POOL_API/api/health" \
            && return 0
        kill -0 "$P_POOL" 2>/dev/null || return 1
        sleep 1
    done
    return 1
}

start_miner() {
    # -o, NOT --pool. The first rehearsal of this harness ran for fourteen
    # faults reporting "survived" on every one of them, while the miner was
    # exiting instantly on `unknown option '--pool'` and the pool's books
    # stayed empty. Every invariant was true because there was nothing for
    # them to be true about. That is the exact shape of a harness that
    # proves nothing and says it passed, so the loop below now refuses to
    # call a run valid until the pool has actually found a block.
    [ -n "$MINER" ] || return 1
    "$MINER" -o "127.0.0.1:$STRATUM" -u "$POOL_ADDR.soakrig" \
             -t 1 --light --no-colour >>"$WORK/miner.out" 2>&1 &
    P_MINER=$!
    sleep 3
    if ! kill -0 "$P_MINER" 2>/dev/null; then
        bad "the miner exited at once: $(tail -1 "$WORK/miner.out")"
        P_MINER=""
        return 1
    fi
    return 0
}

say ""
say "${BLD}a day of trying to kill ${HOURS}h${OFF}"
say "  node      : $("$BIN/wamd" -version 2>/dev/null | head -1)"
say "  sealed    : $(ip -o link show 2>/dev/null | wc -l) interface(s), loopback only"
say "  memory    : $(( $(grep -m1 MemTotal /proc/meminfo | tr -dc 0-9) / 1024 )) MB"
say ""
say "=== bringing up a world out of the released binaries ==="

# A CLEAN WORLD EVERY RUN.
#
# The second container run died on "no pool wallet address", and the reason
# was the first run: its datadir was still there, wallets/pool with it, so
# createwallet refused with "Database already exists" and nothing was
# loaded. A soak whose result depends on whether it has been run before is
# not a measurement. The log is kept; the world is not.
rm -rf "$N1" "$N2" "$WORK/appendonlydir" "$WORK/appendonly.aof" "$WORK/dump.rdb"

mknode "$N1" $N1_P $N1_R
mknode "$N2" $N2_P $N2_R $N1_P

# NODE 2's DATADIR IS A SMALL TMPFS, SO "THE DISK IS FULL" IS A FAULT WE CAN
# ACTUALLY CAUSE AND UNDO. Filling the container's real filesystem would
# grow a virtual disk on the laptop that never shrinks again.
mount -t tmpfs -o size=320m tmpfs "$N2/data" 2>/dev/null \
    && { mknode "$N2" $N2_P $N2_R $N1_P; note "node 2 is on a 320 MB tmpfs, so it can be filled"; } \
    || note "no tmpfs, so the disk-full fault will be skipped"

start_node 1 && wait_node 1 && ok "node 1 up" || { bad "node 1 would not start"; exit 1; }
start_node 2 && wait_node 2 && ok "node 2 up" || bad "node 2 would not start"
# THE ERROR IS THE POINT, SO IT IS NOT SENT TO /dev/null.
#
# The first container run said "no pool wallet address" and stopped, which
# names the symptom and hides the cause -- the same mistake as `npm ci
# --silent`, made twice in one evening by the person who had just written
# that comment. These two calls keep their stderr.
WCREATE="$("$BIN/wam-cli" -regtest -datadir="$N1/data" -rpcport=$N1_R \
           -named createwallet wallet_name=pool 2>&1)"
POOL_ADDR="$("$BIN/wam-cli" -regtest -datadir="$N1/data" -rpcport=$N1_R \
             -rpcwallet=pool getnewaddress 2>"$WORK/getaddr.err")"
if [ -z "$POOL_ADDR" ]; then
    bad "no pool wallet address"
    printf '         createwallet said : %s\n' "$(printf '%s' "$WCREATE" | tr '\n' ' ' | head -c 160)"
    printf '         getnewaddress said: %s\n' "$(tr '\n' ' ' <"$WORK/getaddr.err" | head -c 160)"
    exit 1
fi
cli1 generatetoaddress 110 "$POOL_ADDR" >/dev/null 2>&1
ok "a chain of $(cli1 getblockcount) blocks and a wallet with a spendable coinbase"

start_redis && ok "redis up" || { bad "redis would not start"; exit 1; }

cat > "$WORK/pool.json" <<JSON
{ "network": "regtest", "poolAddress": "$POOL_ADDR",
  "coinbaseSignature": "/soak/", "rewardMode": "pplns",
  "poolFeePercent": 1.0, "minimumPayoutWam": 1.0, "txFeeReserveWam": 0.01,
  "maxPaymentRecipients": 200, "maxWamPerPaymentBatch": 100000,
  "paymentJournal": "$WORK/payments.journal",
  "paymentIntervalSec": 86400, "blockCheckIntervalSec": 20,
  "coinbaseMaturity": 100, "startDifficulty": 0.00001,
  "varDiff": { "targetTime": 15, "retargetTime": 90, "variancePercent": 30,
               "minDiff": 0.000001, "maxDiff": 1000, "maxJump": 4 },
  "ports": [ { "port": $STRATUM, "difficulty": 0.000005, "description": "soak" } ],
  "bindAddress": "127.0.0.1", "publicHost": "127.0.0.1",
  "maxConnections": 50, "maxMessagesPer10s": 240, "banDurationMs": 1000,
  "exposeMinerIps": false, "blockRefreshInterval": 1000,
  "jobRebroadcastTimeout": 55, "maxJobHistory": 4,
  "randomxFullMemory": false, "randomxVmCount": 1,
  "apiPort": $POOL_API, "apiBind": "127.0.0.1", "apiCacheMs": 0,
  "apiCorsOrigin": "", "apiRequestsPerMinute": 600, "apiLookupsPerMinute": 600,
  "apiRateCallers": 4096, "apiTrustProxy": false,
  "apiUntrustedProxyFactor": 1, "hashrateWindowSec": 600,
  "redis": { "host": "127.0.0.1", "port": $REDIS_PORT, "db": 0,
             "password": "$REDISPASS" },
  "redisPrefix": "$PREFIX", "logLevel": "warn",
  "logFile": "$WORK/pool-run.log",
  "daemons": [ { "host": "127.0.0.1", "port": $N1_R, "user": "$RPCUSER",
                 "password": "$RPCPASS", "wallet": "pool",
                 "timeout": 15000 } ] }
JSON
chmod 600 "$WORK/pool.json"

start_pool && ok "the pool answers on $POOL_API" || { bad "the pool would not start: $(tail -3 "$WORK/pool.out" | head -1)"; exit 1; }
start_miner && ok "the miner is hashing against the pool" || note "no miner binary; blocks will be generated instead"

export SOAK_REDIS_PORT="$REDIS_PORT" SOAK_PREFIX="$PREFIX" \
       SOAK_CLI="$BIN/wam-cli" SOAK_DATADIRS="$N1/data:$N2/data" \
       SOAK_RPCPORTS="$N1_R:$N2_R"

invariants() { python3 "$REPO/scripts/test/soak_invariants.py" "$@"; }

say ""
say "=== the invariants, before anything is broken ==="
invariants 2>&1 | tee -a "$LOG"
BASELINE=${PIPESTATUS[0]}
[ "$BASELINE" = 0 ] || bad "the invariants are already false before any fault -- that is the finding"

# ---------------------------------------------------------------------------
#  3. THE FAULTS
#
#  Each one is a real thing that happens to a pool at three in the morning.
#  Each returns when the fault is over; the loop settles and re-reads the
#  invariants afterwards.
# ---------------------------------------------------------------------------

# Redis refuses writes for three seconds. THE EXACT FAULT THAT WAS REPORTED:
# maxmemory 1 makes every write return OOM while reads keep working, which
# is what a Redis under memory pressure does and what wamCreditShare meets.
f_blip_oom() {
    local was; was="$(rcli CONFIG GET maxmemory | tail -1)"
    rcli CONFIG SET maxmemory 1 >/dev/null
    sleep 3
    rcli CONFIG SET maxmemory "${was:-0}" >/dev/null
}

# The same three seconds, from the other direction: every client connection
# is dropped. ioredis reconnects, and whatever was in flight threw.
f_blip_kill() { rcli CLIENT KILL TYPE normal >/dev/null; sleep 3; }

# And from a third: the server itself stops answering for three seconds
# while staying up, which is what a slow fsync or a big BGSAVE looks like.
#
# DEBUG SLEEP is refused by default on Redis 7 unless the server was started
# with enable-debug-command, and the refusal is silent through `rcli`, so on
# the container this fault would have done nothing at all and still printed
# "survived". CLIENT PAUSE is in both 6 and 7, needs no special start-up
# flag, and freezes the server for the same three seconds.
f_blip_sleep() {
    if [ "$(rcli DEBUG SLEEP 0 2>&1)" = "OK" ]; then
        rcli DEBUG SLEEP 3 >/dev/null 2>&1 &
    else
        rcli CLIENT PAUSE 3000 ALL >/dev/null 2>&1 \
            || rcli CLIENT PAUSE 3000 >/dev/null 2>&1
    fi
    sleep 4
}

# Redis gone entirely, long enough for the pool to notice. SIGKILL, not
# SIGTERM: a clean shutdown flushes, and the question here is what survives
# when nothing was flushed.
f_redis_down() {
    local before after
    before=$(( $(rnum LLEN "$PREFIX:blocks:confirmed") \
             + $(rnum HLEN "$PREFIX:blocks:pending") ))
    kill -9 "$P_REDIS" 2>/dev/null
    sleep 20
    start_redis
    after=$(( $(rnum LLEN "$PREFIX:blocks:confirmed") \
            + $(rnum HLEN "$PREFIX:blocks:pending") ))
    if [ "$before" -gt 0 ] && [ "$after" -eq 0 ]; then
        bad "redis came back empty: $before block record(s) before the kill, none after -- every balance and every pending block is gone"
    fi
}

# The pool is killed without warning, in the middle of whatever it was doing.
f_pool_kill9() {
    kill -9 "$P_POOL" 2>/dev/null; sleep 2; start_pool
}

# Eight restarts in a row, which is what an operator does when something is
# wrong and they do not yet know what.
f_restart_storm() {
    local i
    for i in $(seq 1 8); do
        kill -9 "$P_POOL" 2>/dev/null; sleep 1; start_pool || break
    done
}

# A node is killed while it is writing. Then it comes back and has to agree
# with the one that stayed up.
f_node_kill9() {
    kill -9 "$P_N2" 2>/dev/null; sleep 2; start_node 2; wait_node 2
}

# The chain reorganises under the pool's feet.
f_reorg() {
    local tip h
    tip="$(cli1 getblockcount)"
    [ -z "$tip" ] && return 0
    h="$(cli1 getblockhash $((tip - 2)))"
    [ -n "$h" ] && cli1 invalidateblock "$h" >/dev/null
    sleep 2
    cli1 generatetoaddress 4 "$POOL_ADDR" >/dev/null 2>&1
    [ -n "$h" ] && cli1 reconsiderblock "$h" >/dev/null 2>&1
    sleep 3
}

# The disk under a node fills completely.
f_disk_full() {
    mountpoint -q "$N2/data" 2>/dev/null || return 0
    dd if=/dev/zero of="$N2/data/BALLOON" bs=1M count=512 >/dev/null 2>&1
    sleep 10
    rm -f "$N2/data/BALLOON"
    sleep 2
}

# Hostile lines on the stratum port: not a crash attempt, a "does it stay
# sane" attempt. The miner keeps mining through all of it.
f_stratum_garbage() {
    local line
    for line in '{"id":1,"method":"mining.submit","params":[]}' \
                '{"id":1,"method":"mining.authorize","params":["'"$(head -c 400 /dev/urandom | od -An -tx1 | tr -d ' \n')"'","x"]}' \
                '{"id":1,"method":"mining.subscribe"' \
                'not json at all' \
                "$(head -c 2000 /dev/urandom | tr -dc 'a-z{}":,' )" ; do
        ( exec 3<>"/dev/tcp/127.0.0.1/$STRATUM" 2>/dev/null \
          && printf '%s\n' "$line" >&3 && sleep 1 && exec 3>&- ) 2>/dev/null
    done
    sleep 2
}

# A node's clock jumps two hours forward, which is the edge of what the
# consensus rules allow a block timestamp to be.
f_clock_jump() {
    cli2 setmocktime $(( $(date +%s) + 7200 )) >/dev/null 2>&1
    sleep 5
    cli2 setmocktime 0 >/dev/null 2>&1
}

ALL_FAULTS="blip-oom blip-kill blip-sleep redis-down pool-kill9 restart-storm
            node-kill9 reorg disk-full stratum-garbage clock-jump"
FAULTS="${FAULTS:-$ALL_FAULTS}"

run_fault() {
    case "$1" in
        blip-oom)        f_blip_oom ;;
        blip-kill)       f_blip_kill ;;
        blip-sleep)      f_blip_sleep ;;
        redis-down)      f_redis_down ;;
        pool-kill9)      f_pool_kill9 ;;
        restart-storm)   f_restart_storm ;;
        node-kill9)      f_node_kill9 ;;
        reorg)           f_reorg ;;
        disk-full)       f_disk_full ;;
        stratum-garbage) f_stratum_garbage ;;
        clock-jump)      f_clock_jump ;;
        *)               return 1 ;;
    esac
}

# ---------------------------------------------------------------------------
#  4. THE LOOP
# ---------------------------------------------------------------------------
DEADLINE=$(python3 -c "import sys;print(int(float(sys.argv[1])*3600))" "$HOURS")
DEADLINE=$(( $(date +%s) + DEADLINE ))
ROUND=0; BROKE=0
declare -A SURVIVED=() FAILED_AT=()

say ""
say "=== breaking it until $(date -d "@$DEADLINE" '+%Y-%m-%d %H:%M' 2>/dev/null || echo "+${HOURS}h") ==="
say ""

while [ "$(date +%s)" -lt "$DEADLINE" ]; do
    for fault in $FAULTS; do
        [ "$(date +%s)" -lt "$DEADLINE" ] || break
        ROUND=$((ROUND + 1))

        # The rest of the network, mining blocks the pool did not find. This
        # is what advances maturity, so the pool's own blocks confirm and
        # the ledger invariant has something to check.
        cli1 generatetoaddress 1 "$POOL_ADDR" >/dev/null 2>&1

        t0=$(date +%s)
        run_fault "$fault" || { note "unknown fault [$fault]"; continue; }
        sleep 6                                     # settle
        out="$(invariants --quiet 2>&1)"; rc=$?
        dt=$(( $(date +%s) - t0 ))

        height="$(cli1 getblockcount 2>/dev/null || echo '?')"
        blocks=$(( $(rnum HLEN "$PREFIX:blocks:pending") + $(rnum LLEN "$PREFIX:blocks:confirmed") ))
        if [ "$rc" = 0 ]; then
            SURVIVED[$fault]=$(( ${SURVIVED[$fault]:-0} + 1 ))
            printf '  %s%4d%s  %-16s %ss   height %-6s pool blocks %-4s %ssurvived%s\n' \
                   "$DIM" "$ROUND" "$OFF" "$fault" "$dt" "$height" "$blocks" \
                   "$GRN" "$OFF" | tee -a "$LOG"
        else
            BROKE=$((BROKE + 1))
            FAILED_AT[$fault]="${FAILED_AT[$fault]:-}round $ROUND; "
            printf '  %s%4d  %-16s %ss   height %-6s  BROKE IT%s\n' \
                   "$RED" "$ROUND" "$fault" "$dt" "$height" "$OFF" | tee -a "$LOG"
            printf '%s\n' "$out" | tee -a "$LOG"
            # Keep going. A harness that stops at the first finding reports
            # one finding per run, and the second one is always the
            # interesting one.
        fi

        # The pool or a node may have died for real rather than by our hand.
        kill -0 "$P_POOL" 2>/dev/null || { bad "the pool is dead and we did not kill it"; start_pool || true; }
        kill -0 "$P_N1"  2>/dev/null || { bad "node 1 is dead and we did not kill it"; start_node 1; wait_node 1 || true; }
        [ -n "$P_MINER" ] && { kill -0 "$P_MINER" 2>/dev/null || { note "the miner died; restarting"; start_miner; }; }
    done
done

# ---------------------------------------------------------------------------
#  5. WHAT IT SURVIVED, AND WHAT IT DID NOT
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
#  A RUN THAT PROVED NOTHING SAYS SO, LOUDLY
#
#  The first rehearsal of this file reported "survived" fourteen times while
#  the pool had never recorded a single block -- the miner was dying on a
#  bad flag and every invariant was vacuously true. A harness that cannot
#  tell "nothing broke" from "nothing happened" is worse than none, because
#  it is the one you believe.
# ---------------------------------------------------------------------------
POOL_BLOCKS=$(( $(rnum LLEN "$PREFIX:blocks:confirmed") + $(rnum LLEN "$PREFIX:blocks:orphaned") + $(rnum HLEN "$PREFIX:blocks:pending") + $(rnum HLEN "$PREFIX:blocks:maturing") ))
SHARES=$(rnum HLEN "$PREFIX:round")

say ""
say "${BLD}after $ROUND faults over $HOURS hour(s)${OFF}"
say ""
if [ "$POOL_BLOCKS" -eq 0 ]; then
    say "  ${RED}${BLD}INVALID RUN.${OFF}"
    say "  The pool recorded no block at all, so every invariant above was"
    say "  true about nothing. $SHARES worker(s) ever submitted a share."
    say "  ${DIM}miner: $(tail -1 "$WORK/miner.out" 2>/dev/null | head -c 100)${OFF}"
    say "  ${DIM}pool : $(grep -m1 -iE 'error|refus' "$WORK/pool-run.log" 2>/dev/null | head -c 100)${OFF}"
    say ""
    exit 3
fi
# A FAULT THAT NEVER RAN IS NOT A FAULT THAT WAS SURVIVED.
#
# The first full run printed "ok  disk-full  survived 0 time(s)" for eight
# faults the deadline never reached. Eight green lines about things that
# did not happen. scripts/sweep.sh exists because of exactly this -- its
# most important column is the one that says SKIPPED -- and this file had
# to be told twice.
NOT_RUN=0
for fault in $FAULTS; do
    n="${SURVIVED[$fault]:-0}"
    if [ -n "${FAILED_AT[$fault]:-}" ]; then
        printf '  %sBROKE%s  %-16s survived %-4s broke at %s\n' \
               "$RED" "$OFF" "$fault" "$n" "${FAILED_AT[$fault]}" | tee -a "$LOG"
    elif [ "$n" -eq 0 ]; then
        NOT_RUN=$((NOT_RUN + 1))
        printf '  %sNOT RUN%s %-16s the run ended before this one came round\n' \
               "$YEL" "$OFF" "$fault" | tee -a "$LOG"
    else
        printf '  %sok%s     %-16s survived %s time(s)\n' \
               "$GRN" "$OFF" "$fault" "$n" | tee -a "$LOG"
    fi
done
[ "$NOT_RUN" -gt 0 ] && say "  ${YEL}$NOT_RUN of $(echo $FAULTS | wc -w) faults never ran. This run does not speak for them.${OFF}"
say ""
say "  chain height     : $(cli1 getblockcount 2>/dev/null)"
say "  pool blocks      : $(rcli LLEN "$PREFIX:blocks:confirmed") confirmed, $(rcli HLEN "$PREFIX:blocks:pending") pending, $(rcli LLEN "$PREFIX:blocks:orphaned") orphaned"
say "  log              : $LOG"
say ""
if [ "$BROKE" -gt 0 ]; then
    say "  ${RED}${BLD}$BROKE fault(s) made an invariant false. Each one is a defect.${OFF}"
    say "  ${DIM}docs/FIXING.md: name the class, sweep the repository, write the"
    say "  guard against the relationship, and watch it fail.${OFF}"
    say ""
    exit 1
fi
if [ "$NOT_RUN" -gt 0 ]; then
    say "  ${GRN}every invariant held through every fault that ran${OFF}"
else
    say "  ${GRN}${BLD}every invariant held through every fault${OFF}"
fi
say ""
