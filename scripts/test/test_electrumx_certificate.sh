#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_electrumx_certificate.sh -- whose keys the Electrum server can read
# ===========================================================================
#
#      sudo bash scripts/test/test_electrumx_certificate.sh
#
#  ElectrumX answers strangers, as a user of its own. It has to read the key
#  of its own certificate and no other that lies on the same host. The
#  installer used to open all of them, and hosts where it ran still have them
#  open, so taking a key back is tried here as well as giving one.
#
#  wam-reload-electrumx runs as it is, with its paths and its two names
#  replaced: a tree in a temporary folder, and a group and a user every system
#  has. The keys are then read as that user. systemctl is a stand-in.
#
#  Exit 0 everything held, 1 something did not, 2 it could not be tried.
# ===========================================================================

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'

passed=0; failed=0
ok()  { passed=$((passed + 1)); printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; }
bad() { failed=$((failed + 1)); printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$1"
        [ -z "${W:-}" ] || sed 's/^/          /' "$W/said" 2>/dev/null; }
check() { if "${@:2}"; then ok "$1"; else bad "$1"; fi; }

# Nothing here opens the whole of that folder to anybody again. Asked of every
# script, on any system.
printf '\n%swhat the scripts say%s\n' "$BLD" "$OFF"
cd "$HERE" || exit 2
open="$(git grep -nE '^[^#]*ch(grp|mod|own) +(-[a-zA-Z]*R|.* -R).*/etc/letsencrypt' -- '*.sh' deploy integration)"
[ -z "$open" ] && ok "no script opens all of /etc/letsencrypt" \
    || { bad "a script opens all of /etc/letsencrypt"; echo "$open"; }

GROUP=mail; NOBODY=65534
if [ "$(uname -s)" != Linux ] || [ "$(id -u)" != 0 ] || ! command -v setpriv >/dev/null; then
    [ "$failed" = 0 ] || exit 1
    echo "  the rest needs root on Linux: it was not tried"; exit 2
fi
GID="$(getent group "$GROUP" | cut -d: -f3)"
[ -n "$GID" ] || { echo "  there is no group $GROUP here"; exit 2; }

W="$(mktemp -d /tmp/electrumx-cert.XXXXXX)" || exit 2
trap 'rm -rf "$W"' EXIT
# Root inside a namespace of its own is called root and may not do this.
: > "$W/said"
if ! chgrp "$GROUP" "$W/said" 2>/dev/null \
   || ! setpriv --reuid=$NOBODY --regid=$NOBODY --groups="$GID" true 2>/dev/null; then
    echo "  the rest needs a root that may hand a file to another group: it was not tried"; exit 2
fi
chmod 755 "$W"; mkdir -p "$W/bin" "$W/wam"
printf '#!/bin/sh\necho "$@" >> "%s/systemctl"\n' "$W" > "$W/bin/systemctl"
printf '#!/bin/sh\necho "%s:x:%s:$(cat "%s/members")"\n' "$GROUP" "$GID" "$W" > "$W/bin/getent"
printf '#!/bin/sh\n' > "$W/bin/groupadd"
chmod +x "$W/bin/"*; echo electrumx > "$W/members"

tr -d '\r' < deploy/cert/wam-reload-electrumx \
    | sed "s,^LE=.*,LE=$W/le,; s,^GROUP=.*,GROUP=$GROUP,; s,/etc/wam/,$W/wam/,g" > "$W/hook"
[ "$(grep -cE "^LE=$W/le\$|^GROUP=$GROUP\$" "$W/hook")" = 2 ] || { echo "  the hook no longer names its paths where this looks"; exit 2; }

name() {   # name <name>: a lineage the way certbot leaves a new one
    mkdir -p "$W/le/live/$1" "$W/le/archive/$1"
    echo "the key of $1" > "$W/le/archive/$1/privkey1.pem"; echo "cert" > "$W/le/archive/$1/fullchain1.pem"
    chmod 600 "$W/le/archive/$1/privkey1.pem"; chmod 644 "$W/le/archive/$1/fullchain1.pem"
    ln -sf "../../archive/$1/privkey1.pem" "$W/le/live/$1/privkey.pem"
    ln -sf "../../archive/$1/fullchain1.pem" "$W/le/live/$1/fullchain.pem"
}
fresh() {
    rm -rf "$W/le" "$W/wam"/* "$W/systemctl"; : > "$W/systemctl"; echo electrumx > "$W/members"
    name electrum2.example.org; name example.org; chown -R root:root "$W/le"
    chmod 700 "$W/le/live" "$W/le/archive"
}
old_installer() { chgrp -R "$GROUP" "$W/le/live" "$W/le/archive"; chmod -R g+rX "$W/le/live" "$W/le/archive"; }
instance() { echo "SSL_KEYFILE=/etc/letsencrypt/live/$2/privkey.pem" > "$W/wam/electrumx-$1.env"; }
hook() { PATH="$W/bin:$PATH" bash "$W/hook" "$@" > "$W/said" 2>&1; }
renewed() { RENEWED_LINEAGE="$W/le/live/$1" hook; }
reads()  { setpriv --reuid=$NOBODY --regid=$NOBODY --groups="$GID" cat "$W/le/live/$1/$2.pem" >/dev/null 2>&1; }
cannot() { ! reads "$@"; }

printf '\n%sa new installation, on a host that holds the website too%s\n' "$BLD" "$OFF"
fresh; hook --permissions electrum2.example.org
check "it reads its own key"                    reads  electrum2.example.org privkey
check "and its own certificate"                 reads  electrum2.example.org fullchain
check "it cannot read the website's key"        cannot example.org privkey
check "and nothing was restarted"               [ ! -s "$W/systemctl" ]

printf '\n%sa host where the old installer opened everything%s\n' "$BLD" "$OFF"
fresh; old_installer
check "the website's key is open, to begin with" reads example.org privkey
hook --permissions electrum2.example.org
check "running the installer again closes it"   cannot example.org privkey
check "and leaves its own open"                 reads  electrum2.example.org privkey
fresh; old_installer; instance mainnet electrum2.example.org; renewed example.org
check "so does the website's next renewal"      cannot example.org privkey
check "which restarts no ElectrumX"             [ -z "$(grep restart "$W/systemctl")" ]
fresh; old_installer; instance mainnet electrum2.example.org; hook --permissions
check "and so does asking for it by hand"       cannot example.org privkey
check "without closing what an ElectrumX reads" reads electrum2.example.org privkey

printf '\n%sits own renewal%s\n' "$BLD" "$OFF"
fresh; instance mainnet electrum2.example.org; instance testnet electrum2.example.org; renewed electrum2.example.org
check "a key certbot wrote for root alone is readable" reads electrum2.example.org privkey
check "both instances are restarted"            [ "$(grep -c '^restart' "$W/systemctl")" = 2 ]
check "and the website's key stays closed"      cannot example.org privkey

printf '\n%swhat it leaves alone%s\n' "$BLD" "$OFF"
fresh; old_installer; echo electrumx,somebody > "$W/members"; hook --permissions electrum2.example.org
check "a key somebody else in the group may need, and it says so" \
    eval 'reads example.org privkey && grep -q "somebody is in it too -- left alone" "$W/said"'
fresh; chgrp adm "$W/le/archive/example.org/privkey1.pem"; hook --permissions electrum2.example.org
check "a key that belongs to another group"     [ "$(stat -c %G "$W/le/archive/example.org/privkey1.pem")" = adm ]
fresh; hook
check "everything, when typed by hand with nothing after it" cannot electrum2.example.org privkey

echo
[ "$failed" = 0 ] && { printf '  %s%s passed%s\n\n' "$GRN" "$passed" "$OFF"; exit 0; }
printf '  %s%s passed, %s FAILED%s\n\n' "$RED" "$passed" "$failed" "$OFF"; exit 1
