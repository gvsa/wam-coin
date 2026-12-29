#!/usr/bin/env bash
# ===========================================================================
#  test_host_limits.sh -- a server is given limits its own node can live in
# ===========================================================================
#
#      bash scripts/test/test_host_limits.sh
#
#  scripts/apply_host_limits.sh writes the memory ceiling and the number of
#  connections of every server we run. Here ssh is a script that answers as a
#  server would and writes down what it is told, so nothing is reached.
# ===========================================================================
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 2
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
export LOG="$T/told"
bad=0

cat > "$T/ssh" <<'SSH'
#!/usr/bin/env bash
told="${*: -1}"
case "$told" in
    *"write()"*)          printf '%s\n' "$told" >> "$LOG"; echo wrote ;;
    *MemTotal*)           echo "$MEM" ;;
    *VmHWM*wamd-mainnet*) [ -z "$MAINNET" ] || echo $((MAINNET * 135 / 100)) ;;
    *VmHWM*)              [ -z "$TESTNET" ] || echo $((TESTNET * 135 / 100)) ;;
    "bash -s --"*)        printf 'conn %s\n' "$told" >> "$LOG"; echo "maxconnections=" ;;
    *)                    echo "ActiveState=active" ;;
esac
SSH
chmod +x "$T/ssh"

case_() {   # name  memory  held-by-mainnet  held-by-testnet  ->  mainnet  testnet  connections
    : > "$LOG"
    MEM="$2" MAINNET="$3" TESTNET="$4" PATH="$T:$PATH" \
        bash scripts/apply_host_limits.sh server.example > "$T/said" 2>&1
    got="$(grep -oE 'write wamd-mainnet.service +[0-9]+' "$LOG" | grep -oE '[0-9]+$')"
    got="$got $(grep -oE 'write wamd.service +[0-9]+' "$LOG" | grep -oE '[0-9]+$')"
    got="$got $(sed -n 's/^conn bash -s -- \([0-9]*\) .*/\1/p' "$LOG")"
    if [ "$got" = "$5 $6 $7" ]; then printf '  ok    %s\n' "$1"
    else printf '  FAIL  %s: got %s, wanted %s\n' "$1" "$got" "$5 $6 $7"; bad=1; fi
}

echo "  mainnet's ceiling, testnet's, and the connections of each"
case_ "the small server, after a quiet hour"        1914  371   7   900  650 125
case_ "the same one, when its node has held more"   1914  800   7  1080  650 125
case_ "and when it is testnet that has"             1914  371 580   900  783 125
case_ "a server on which neither is running"        1914   ''  ''   900  650 125
case_ "a roomy server is given more of everything" 12000 1200   7  4200 3000 250
[ "$bad" = 0 ] && echo "  every case holds"
exit "$bad"
