#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_installed_helpers.sh -- does a repaired helper reach the hosts?
# ===========================================================================
#
#      bash scripts/test/test_installed_helpers.sh
#
#  A program of deploy/ that is started from /usr/local/bin is a copy, and a
#  repair to it is only a repair once the copy is replaced. deploy.sh does that
#  for the programs on one list. The three that handle certificates were on
#  none, so a fix to them would have been committed, deployed and running
#  nowhere, with nothing to say so.
#
#  Exit 0 the list is whole, 1 it is not.
# ===========================================================================

set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
GRN=$'\033[32m'; RED=$'\033[31m'; OFF=$'\033[0m'; bad=0
ok()  { printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; }
no()  { printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$1"; bad=1; }

. scripts/lib/installed_helpers.sh

for f in $INSTALLED_HELPERS; do
    [ -f "deploy/$f" ] || no "deploy/$f is on the list and does not exist"
done

seen=0
while IFS= read -r path; do
    name="${path##*/}"
    # no slash in front: Git Bash would take it for a path and rewrite it
    git grep -qF "usr/local/bin/$name" -- deploy integration scripts ops || continue
    seen=$((seen + 1))
    case " $INSTALLED_HELPERS " in
        *" ${path#deploy/} "*) ;;
        *) no "$path runs from /usr/local/bin and is not on the list: a repair to it would reach no host" ;;
    esac
done < <(git ls-files deploy | grep -v '/systemd/\|/nginx/\|/logrotate/')
[ "$seen" -gt 0 ] || no "nothing in deploy/ runs from /usr/local/bin: this looked in the wrong place"

for reader in scripts/deploy.sh scripts/check_installed_helpers.sh; do
    grep -q 'lib/installed_helpers.sh' "$reader" || no "$reader does not read the list"
done

[ "$bad" = 0 ] && ok "the list is whole: $(echo $INSTALLED_HELPERS | wc -w | tr -d ' ') programs are refreshed and watched"
exit "$bad"
