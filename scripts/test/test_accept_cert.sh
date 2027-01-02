#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_accept_cert.sh -- what a host that receives its certificate will take
# ===========================================================================
#
#      bash scripts/test/test_accept_cert.sh [script]
#
#  wam-accept-cert is all that a key stolen from the ACME host can reach. It
#  has to take a real renewal and refuse everything else, and say so in a way
#  the sending side cannot read as "accepted".
#
#  The script runs as it is, with four paths replaced: where the certificate
#  goes, the authorities it trusts, its temporary folder, and the clean-up at
#  the end, so that what it unpacked can be measured. nginx and systemctl are
#  stand-ins. Every certificate here is made on the spot.
#
#  Exit 0 everything held, 1 something did not, 2 it could not be tried.
# ===========================================================================

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCRIPT="${1:-$HERE/deploy/cert/wam-accept-cert}"
SENDER="$HERE/deploy/cert/wam-send-cert"

GRN=$'\033[32m'; RED=$'\033[31m'; BLD=$'\033[1m'; OFF=$'\033[0m'
command -v openssl >/dev/null || { echo "  no openssl here"; exit 2; }

W="$(mktemp -d)" || exit 2
trap 'cd /; rm -rf "$W"' EXIT
mkdir -p "$W/bin" "$W/tmp" "$W/ca" "$W/site"
cd "$W" || exit 2
# On Windows an openssl built for it knows no /tmp, and Git Bash would take
# "/CN=..." for a path.
command -v cygpath >/dev/null && W="$(cygpath -m "$W")"
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'

passed=0; failed=0
ok()   { passed=$((passed + 1)); printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; }
bad()  { failed=$((failed + 1)); printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$1"
         sed 's/^/          /' said 2>/dev/null; }

# ---------------------------------------------------------------- stand-ins
# nginx refuses when the file nginx-says-no exists; systemctl only counts.
printf '#!/bin/sh\n[ ! -e "%s/nginx-says-no" ]\n' "$W" > bin/nginx
printf '#!/bin/sh\necho reload >> "%s/reloads"\n' "$W" > bin/systemctl
# The sender's ssh is the receiver itself.
printf '#!/bin/sh\nexec bash "%s/accept"\n' "$W" > bin/ssh
chmod +x bin/*
export PATH="$PWD/bin:$PATH"

swap() {   # swap <from> <to>: exactly one line has to change, or this tests nothing
    [ "$(grep -cF -- "$1" accept)" = 1 ] || { echo "  $SCRIPT no longer has: $1"; exit 2; }
    F="$1" T="$2" perl -0pi -e 's/\Q$ENV{F}\E/$ENV{T}/' accept
}
command -v perl >/dev/null || { echo "  no perl here"; exit 2; }
tr -d '\r' < "$SCRIPT" > accept
swap 'DEST=/etc/ssl/wamcoin.org' "DEST=$W/site"
swap '/tmp/wamcert.XXXXXX' "$W/tmp/wamcert.XXXXXX"
swap "trap 'rm -rf \"\$STAGE\"' EXIT" "trap 'rm -rf $W/stage; mv \"\$STAGE\" $W/stage' EXIT"
grep -q '^TRUSTED=' accept && swap 'TRUSTED=/etc/ssl/certs/ca-certificates.crt' "TRUSTED=$W/ca/ca.pem"

# ------------------------------------------------------------- certificates
cat > ca/ca.cnf <<CONF
[ca]
default_ca = d
[d]
dir = ca
database = ca/index.txt
new_certs_dir = ca
serial = ca/serial
default_md = sha256
policy = p
unique_subject = no
copy_extensions = copy
[p]
commonName = supplied
[req]
distinguished_name = n
[n]
CONF
: > ca/index.txt; echo 1000 > ca/serial
{ openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
      -config ca/ca.cnf -subj "/CN=an authority" -keyout ca/ca.key -out ca/ca.pem \
      -addext basicConstraints=critical,CA:TRUE; } >/dev/null 2>&1 || { echo "  openssl would not make an authority"; exit 2; }

at() { date -u -d "$1" +%Y%m%d%H%M%SZ; }
# pair <folder> <names, comma separated> <from> <until>: signed by the authority above
pair() {
    mkdir -p "$1"
    openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -config ca/ca.cnf \
        -subj "/CN=${2%%,*}" -addext "subjectAltName=DNS:${2//,/,DNS:}" \
        -keyout "$1/privkey.pem" -out "$1/req.pem" >/dev/null 2>&1 &&
    openssl ca -batch -config ca/ca.cnf -cert ca/ca.pem -keyfile ca/ca.key -notext \
        -startdate "$(at "$3")" -enddate "$(at "$4")" \
        -in "$1/req.pem" -out "$1/fullchain.pem" >/dev/null 2>&1 &&
    cat ca/ca.pem >> "$1/fullchain.pem" || { echo "  openssl would not make a certificate for $1"; exit 2; }
}
B="wamcoin.org,www.wamcoin.org"
pair good     "$B" "-1 day" "+89 days"
pair newer    "$B" "-1 hour" "+64 days"            # issued later, and it ends sooner
pair older    "$B" "-30 days" "+120 days"          # issued earlier, and it ends later
pair expired  "$B" "-90 days" "-1 day"
pair tomorrow "$B" "+1 day" "+91 days"
pair nowww    "wamcoin.org" "-1 day" "+89 days"
pair other    "wamcoin.org.example.net,www.wamcoin.org.example.net" "-1 day" "+89 days"
mkdir -p itself mixed
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 -config ca/ca.cnf \
    -subj "/CN=wamcoin.org" -addext "subjectAltName=DNS:wamcoin.org,DNS:www.wamcoin.org" \
    -keyout itself/privkey.pem -out itself/fullchain.pem >/dev/null 2>&1
cp good/fullchain.pem mixed/; cp newer/privkey.pem mixed/

# --------------------------------------------------------------- the asking
give()   { tar -czf - -C "$1" fullchain.pem privkey.pem | bash accept > said 2>&1; }
serves() { cmp -s "$1/fullchain.pem" site/fullchain.pem && cmp -s "$1/privkey.pem" site/privkey.pem; }
start()  { rm -rf site reloads nginx-says-no; mkdir site; [ -z "${1:-}" ] || cp "$1/fullchain.pem" "$1/privkey.pem" site/; }
clean()  { [ -z "$(find site -name '*.new')" ]; }
takes()  { give "$1"; [ $? = 0 ] && serves "$1" && clean && [ -s reloads ] && ok "$2" || bad "$2"; }
# refuses <what is offered> <what is installed, or -> <sentence>
refuses() {
    start "${2#-}"; give "$1"
    if [ $? != 0 ] && clean && [ ! -e reloads ] \
       && { [ "$2" = - ] && [ ! -e site/fullchain.pem ] || { [ "$2" != - ] && serves "$2"; }; }
    then ok "$3"; else bad "$3"; fi
}

printf '\n%swhat a visitor would accept is installed%s\n' "$BLD" "$OFF"
start;        takes good  "a certificate on a host that has none"
start good;   takes newer "a renewal, though it ends sooner than the one in use"
start expired; takes good "a certificate in place of one that ran out"
start good;   give good; [ $? = 0 ] && serves good && [ ! -e reloads ] \
    && ok "the same one twice is not an error, and nothing is reloaded" || bad "the same one twice"

printf '\n%swhat a visitor would not accept is refused, and the refusal is heard%s\n' "$BLD" "$OFF"
refuses itself -      "one that nobody but its maker signed, good for ten years"
refuses itself good   "the same, where a good one is in use"
refuses other good    "one for another name that has ours inside it"
refuses nowww good    "one that leaves out a name served here"
refuses expired good  "one that ran out"
refuses tomorrow good "one that is not valid yet"
refuses mixed good    "one with somebody else's key"
refuses older good    "one issued before the one in use, though it ends later"

printf '\n%sone that should never have been installed keeps nothing out%s\n' "$BLD" "$OFF"
start itself; takes good "a real renewal replaces a ten-year one signed by nobody"

printf '\n%swhat is sent is not trusted to be what it says%s\n' "$BLD" "$OFF"
start good
mkdir -p bomb; head -c 41943040 /dev/zero > bomb/fullchain.pem; echo x > bomb/privkey.pem
rm -rf stage; give bomb; rc=$?
on_disk="$(cat stage/* 2>/dev/null | wc -c | tr -d ' ')"
[ $rc != 0 ] && [ "$on_disk" -le 262144 ] && serves good \
    && ok "40 MB packed into $(tar -czf - -C bomb fullchain.pem privkey.pem | wc -c | tr -d ' ') bytes: $on_disk reached the disk" \
    || bad "40 MB packed small: exit $rc, $on_disk bytes reached the disk"
start good; echo "not a tar" | bash accept > said 2>&1; [ $? != 0 ] && serves good \
    && ok "something that is not an archive" || bad "something that is not an archive"
start good; mkdir -p linked; ln -sf "$W/newer/fullchain.pem" linked/fullchain.pem; cp newer/privkey.pem linked/
if [ -L linked/fullchain.pem ]; then
    give linked; [ $? != 0 ] && serves good && ok "a link in place of a file" || bad "a link in place of a file"
fi
start good; touch nginx-says-no; give newer; [ $? != 0 ] && serves good && clean \
    && ok "one that nginx cannot use" || bad "one that nginx cannot use"

printf '\n%sthe sending side%s\n' "$BLD" "$OFF"
tr -d '\r' < "$SENDER" | sed "s,^LIVE=.*,LIVE=\$SEND," > send
start good; SEND="$W/newer" WAM_CERT_PEERS=" " bash send > said 2>&1 && grep -q "nobody to send it to" said && serves good \
    && ok "with no other host to send it to, it says so" || bad "with no other host to send it to, it says so"
export WAM_CERT_PEERS=another.host.test
start good; SEND="$W/older" bash send > said 2>&1; [ $? != 0 ] && grep -q "DID NOT take it" said \
    && ok "a refusal is reported as one" || bad "a refusal is reported as one"
start good; SEND="$W/newer" bash send > said 2>&1 && grep -q "accepted it" said && serves newer \
    && ok "a delivery is reported as one" || bad "a delivery is reported as one"

echo
[ "$failed" = 0 ] && { printf '  %s%s passed%s\n\n' "$GRN" "$passed" "$OFF"; exit 0; }
printf '  %s%s passed, %s FAILED%s\n\n' "$RED" "$passed" "$failed" "$OFF"; exit 1
