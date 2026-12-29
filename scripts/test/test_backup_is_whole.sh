#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_backup_is_whole.sh -- a backup that is missing something is not written
# ===========================================================================
#
#      bash scripts/test/test_backup_is_whole.sh
#
#  deploy/wam-backup.sh opens every wallet it finds in the archive it wrote.
#  What never reached the archive, that check cannot miss. Each case here takes
#  one thing away at the moment it is copied, and the question is whether an
#  archive is left behind that somebody would trust.
#
#  The node, the wallet tool and redis are doubles made for this. No service of
#  the machine is asked anything, and gpg is the only real program among them.
#
#      exit 0  every case passed    exit 1  at least one did not
#      exit 2  something this needs is missing
# ===========================================================================
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'
[ -t 1 ] || { GRN=""; RED=""; YLW=""; BLD=""; OFF=""; }
for tool in gpg tar; do
    command -v "$tool" >/dev/null 2>&1 || {
        printf '  %s!!%s    no %s here, so nothing was checked\n' "$YLW" "$OFF" "$tool"; exit 2; }
done
T="$(mktemp -d)"; trap 'chmod -R u+rwx "$T"; rm -rf "$T"' EXIT
mkdir "$T/bin"
double() { { printf '#!/usr/bin/env bash\n'; cat; } > "$T/bin/$1"; chmod +x "$T/bin/$1"; }

double wam-cli <<'DOUBLE'
case "$*" in
    *getblockcount*) echo 7 ;;
    *backupwallet*)  for to; do :; done; echo "a wallet" > "$to" ;;
    *listwallets*)   case "$NODE" in
        fine)     printf '[\n  "pool",\n  ""\n]\n' ;;
        off)      printf 'error code: -32601\nerror message:\nMethod not found\n' >&2; exit 89 ;;
        *)        echo 'error: timeout on transient error: Could not connect to the server' >&2; exit 1 ;;
    esac ;;
esac
DOUBLE
double redis-cli <<'DOUBLE'
case "$*" in
    *lastsave*) cat "$AT/saved" ;;
    *time*)     date +%s; echo 0 ;;
    *bgsave*)   [ "$REDIS" = fine ] && { printf 'REDIS today' > "$AT/redis/dump.rdb"; date +%s > "$AT/saved"; }
                echo "Background saving started" ;;
    *config*)   printf 'dir\n%s/redis\n' "$AT" ;;
    *dbsize*)   echo 3 ;;
esac
DOUBLE
double cp         <<< '[ -n "$BROKEN" ] && case "$*" in *"$BROKEN"*) echo "cp: Input/output error" >&2; exit 1 ;; esac; exec /bin/cp "$@"'
double wam-wallet <<< 'echo "Format: sqlite"'
double wamd       <<< 'echo "WAM Coin version, a double"'
double systemctl  <<< 'exit 0'
double fuser      <<< 'exit 1'
double sleep      <<< 'exit 0'

fresh() {
    chmod -R u+rwx "$T/at" 2>/dev/null; rm -rf "$T/at"
    mkdir -p "$T/at/data/other/wallets/old" "$T/at/redis"
    echo "a wallet nobody runs" > "$T/at/data/other/wallets/old/wallet.dat"
    echo "rpcuser=x" > "$T/at/data/wam.conf"
    printf 'REDIS yesterday' > "$T/at/redis/dump.rdb"; echo 1000 > "$T/at/saved"
    printf 'a passphrase' > "$T/pass"; chmod 600 "$T/pass"
}
pass=0; fail=0
case_() {   # <what> <expected: written|refused> <in the archive, or in the answer> [VAR=value ...]
    local what="$1" want="$2" seen="$3" out rc got=refused held=""
    shift 3; [ -n "${KEEP_AT:-}" ] || fresh
    out="$(env NODE=fine REDIS=fine BROKEN= AT="$T/at" "$@" PATH="$T/bin:$PATH" WAM_NETWORK=regtest \
               WAM_DATADIR="$T/at/data" WAM_BACKUP_DIR="$T/at/backups" WAM_BACKUP_PASSFILE="$T/pass" \
               bash "$ROOT/deploy/wam-backup.sh" 2>&1)"; rc=$?
    for f in "$T"/at/backups/*.gpg; do
        [ -f "$f" ] || continue
        got=written; mkdir -p "$T/at/open"
        gpg --quiet --batch --passphrase-file "$T/pass" --decrypt "$f" 2>/dev/null | tar xz -C "$T/at/open"
        held="$(cd "$T/at/open" && find . -type f | sort | tr '\n' ' ') $(cat "$T/at/open/redis/dump.rdb" 2>/dev/null)"
    done
    [ "$want" = written ] && out="$held"
    if [ "$got" = "$want" ] && { [ "$rc" = 0 ] || [ "$want" = refused ]; } && { [ "$rc" != 0 ] || [ "$want" = written ]; } \
       && [ "$(for s in $seen; do case "$out" in *"$s"*) ;; *) echo missing ;; esac; done)" = "" ]; then
        printf '  %sok%s    %s\n' "$GRN" "$OFF" "$what"; pass=$((pass + 1))
    else
        printf '  %sFAIL%s  %s (exit %s, the archive was %s)\n' "$RED" "$OFF" "$what" "$rc" "$got"; fail=$((fail + 1))
        printf '%s\n' "$out" | tail -4 | cut -c1-150 | sed 's/^/            /'
    fi
}

printf '\n%sa backup missing something is not written%s\n\n' "$BLD" "$OFF"
case_ "everything there, and a wallet without a name too" written \
      "wallets/pool/wallet.dat wallets/unnamed/wallet.dat wallets-at-rest/other-wallets-old/wallet.dat wam.conf today"
case_ "a node with its wallet switched off"        written "NO-WALLET-ON-THIS-HOST" NODE=off
case_ "a node that will not name its wallets"      refused "wallets"   NODE=silent
case_ "a wallet at rest that cannot be copied"     refused "old"       BROKEN=wallets/old/wallet.dat
case_ "a configuration that cannot be copied"      refused "wam.conf"  BROKEN=wam.conf
case_ "a share ledger that cannot be copied"       refused "dump.rdb"  BROKEN=dump.rdb
case_ "a redis that does not save when it is asked" refused "redis"    REDIS=full

fresh; mkdir "$T/at/data/closed"; chmod 000 "$T/at/data/closed"
if ls "$T/at/data/closed" >/dev/null 2>&1; then
    printf '  %s..%s    a folder that cannot be read: not asked, this account reads everything\n' "$YLW" "$OFF"
else
    KEEP_AT=1 case_ "a folder that cannot be read, where a wallet may be" refused "closed"
fi

printf '\n'
[ "$fail" -eq 0 ] || { printf '  %s%d of %d failed%s\n\n' "$RED" "$fail" "$((pass + fail))" "$OFF"; exit 1; }
printf '  %s%d passed%s\n\n' "$GRN" "$pass" "$OFF"
