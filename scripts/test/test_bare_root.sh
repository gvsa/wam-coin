#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  test_bare_root.sh -- the Linux files, where nothing else is installed
# ===========================================================================
#
#      bash scripts/test/test_bare_root.sh DIR        DIR holds the archives
#
#  A machine that built these programs has every library they could want, so
#  they start there whatever they lack. v0.1.12 started on ours and asked an
#  ordinary Ubuntu for a libevent it does not have.
#
#  Here each program is started in a root that holds the archives, the C
#  library, the C++ one, and nothing else: no shell, no Qt, no libevent. The
#  wallet is given the screen it is started on, because a desktop has one. It
#  needs Linux, a display for the wallet, and no privilege. Exit 0 all start,
#  1 one does not, 2 it could not be tried.
# ===========================================================================

set -uo pipefail

GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'
DIR="$(cd "${1:?usage: test_bare_root.sh DIR}" 2>/dev/null && pwd)" || { echo "no such directory: $1" >&2; exit 2; }
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT

mkdir -p "$T/lib64" "$T/usr/lib/x86_64-linux-gnu" "$T/proc" "$T/tmp/.X11-unix"
ln -s usr/lib "$T/lib"
cp -L /lib64/ld-linux-x86-64.so.2 "$T/lib64/" || exit 2
for l in libc.so.6 libm.so.6 libpthread.so.0 libdl.so.2 librt.so.1 libstdc++.so.6 libgcc_s.so.1; do
    cp -L "/lib/x86_64-linux-gnu/$l" "$T/usr/lib/x86_64-linux-gnu/" || exit 2
done
found=0; bad=0; untried=0
for a in "$DIR"/*-x86_64-linux-gnu.tar.gz; do
    [ -e "$a" ] || { printf '  %s!!%s    no Linux archive in %s\n' "$YLW" "$OFF" "$DIR"; exit 2; }
    mkdir -p "$T/$(basename "$a" .tar.gz)"
    tar -xzf "$a" -C "$T/$(basename "$a" .tar.gz)" || exit 1
done

printf '\n%sdo they start where nothing else is installed?%s\n' "$BLD" "$OFF"
printf '  glibc %s\n\n' "$(ldd --version | head -1 | grep -oE '[0-9]+\.[0-9]+$')"
while IFS= read -r f; do
    found=$((found + 1)); in="${f#"$T"}"; ask=-version
    case "$f" in */wam-miner) ask=--help ;; esac
    if [ "$(basename "$f")" = wam-qt ] && { [ -z "${DISPLAY:-}" ] || [ ! -d /tmp/.X11-unix ]; }; then
        printf '  %s!!%s    wam-qt      there is no display here, so it was not started\n' "$YLW" "$OFF"
        untried=1; continue
    fi
    out="$(timeout 60 unshare -rmpf sh -c 'mount -t proc proc "$1/proc" \
           && { [ ! -d /tmp/.X11-unix ] || mount --bind /tmp/.X11-unix "$1/tmp/.X11-unix"; } \
           && exec chroot "$1" "$2" "$3"' sh "$T" "$in" "$ask" 2>&1)"; rc=$?
    if [ "$rc" = 0 ] && [ -n "$out" ]; then
        printf '  %sok%s    %-11s %s\n' "$GRN" "$OFF" "$(basename "$f")" "$(printf '%s\n' "$out" | grep -v '^QStandardPaths' | head -1 | cut -c1-60)"
    else
        printf '  %sFAIL%s  %-11s exit %s: %s\n' "$RED" "$OFF" "$(basename "$f")" "$rc" "$(printf '%s' "$out" | head -2)"
        bad=$((bad + 1))
    fi
done < <(find "$T" -type f -perm -u+x \( -name wamd -o -name 'wam-*' \) ! -name '*.*' | sort)

[ "$found" -gt 0 ] || { printf '  %sFAIL%s  no program in those archives\n\n' "$RED" "$OFF"; exit 1; }
[ "$bad" = 0 ] || { printf '\n  %s%d of %d do not start%s\n\n' "$RED" "$bad" "$found" "$OFF"; exit 1; }
[ "$untried" = 0 ] || { printf '\n  %s%d start, and one was not tried%s\n\n' "$YLW" "$((found - 1))" "$OFF"; exit 2; }
printf '\n  %s%d programs start with nothing installed%s\n\n' "$GRN" "$found" "$OFF"
