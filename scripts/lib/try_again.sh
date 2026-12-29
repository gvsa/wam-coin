# shellcheck shell=bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  try_again.sh -- a line that drops once does not end a build
# ===========================================================================
#
#      . "$HERE/scripts/lib/try_again.sh"
#      try_again git clone --depth 1 --branch v28.1 URL DIR
#
#  A build fetches some 300 MB from other people's servers before it compiles
#  a line, and a release is asked for once, on a machine that is not ours.
#  curl --retry is not the answer: it asks again when a server replies with an
#  error, and gives up when the connection is cut in the middle of a file.
#
#  Only for what is fetched. Everything these scripts fetch is held to a hash
#  or a commit written in this repository or in upstream's own recipes, so
#  asking again lets in nothing that asking once would have refused.
# ===========================================================================

# Runs a command until it works, ten times at most, half a minute apart at
# most. Answers what the last try answered. Ten, because upstream fetches the
# three files of Qt one after another: a server that cuts each of them twice
# is asked seven times.
try_again() {
    local _try _wait    # a function run through here sees these names too
    for _try in 1 2 3 4 5 6 7 8 9; do
        "$@" && return 0
        printf '  try %s of 10 did not work, asking again: %s\n' "$_try" "$*" >&2
        _wait=30
        if [ "$_try" -lt 3 ]; then _wait=$((_try * 10)); fi
        sleep "${TRY_AGAIN_PAUSE:-$_wait}"
    done
    "$@"
}
