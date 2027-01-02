# shellcheck shell=bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# machines.sh -- the machines this project runs, read from the one list of
# them, deploy/machines.txt.
#
#     . scripts/lib/machines.sh
#     HOSTS=($(wam_machines)) || exit 2      # addresses, one on a line
#
# It fails, and says why, on a line it cannot read and on a list that names no
# machine: half a list looks exactly like a whole one. scripts/lib/machines.py
# is the same for Python, and scripts/test/test_machines_list.py holds the two
# to the same answer.

WAM_MACHINES_FILE="${WAM_MACHINES_FILE:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)/deploy/machines.txt}"

wam_machines() {
    [ -r "$WAM_MACHINES_FILE" ] || {
        echo "machines.sh: $WAM_MACHINES_FILE is not there" >&2; return 1; }
    awk '
        { sub(/\r$/, ""); line = $0; sub(/#.*/, "") }
        NF == 0 { next }
        NF != 3 || ($3 != "runs" && $3 != "gone") || $1 !~ /^[0-9a-fA-F.:]+$/ {
            print "machines.sh: line " FNR ": " line " is not `address place runs|gone`" > "/dev/stderr"
            bad = 1; exit }
        seen[$1]++ {
            print "machines.sh: line " FNR ": " $1 " is there twice" > "/dev/stderr"
            bad = 1; exit }
        $3 == "runs" { out[++n] = $1 }
        END {
            if (bad) exit 1
            if (!n) { print "machines.sh: the list names no machine that runs" > "/dev/stderr"; exit 1 }
            for (i = 1; i <= n; i++) print out[i]
        }' "$WAM_MACHINES_FILE"
}
