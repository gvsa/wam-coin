#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ==========================================================================
#  test_install_release_is_rerunnable.sh
# ==========================================================================
#
#      bash scripts/test/test_install_release_is_rerunnable.sh
#
#  WHY THIS EXISTS
#
#  install_release.sh downloaded into $WORK and extracted into $WORK, and it
#  calls verify_release.sh -- deliberately, rather than reimplementing it --
#  which checks that every file in the directory it is given is named in
#  SHA256SUMS.
#
#  So the first run worked and the second did not. By then $WORK also held
#  the two unpacked trees, several hundred files the signed list does not
#  name, and the verifier reported them and refused. Nothing was installed,
#  by a script whose own failure message says "Then run this script again".
#
#  An installer that works once fails on the day it matters: a re-run after
#  a missing library is installed, after a partial download, or on the next
#  release with a stale directory beside it.
#
#  Reported by mpit, 10 December 2026.
#
#  WHAT IS CHECKED
#
#  The predicate, against a directory shaped the way a run leaves one. This
#  does not download, does not need gpg, and does not install: it builds a
#  fake signed directory, asks verify_release.sh's unlisted-file question
#  about it, and then asks it again about the same directory with an
#  extracted tree in it -- the exact difference between run one and run two.
#
#  And the script itself, run twice with a curl that drops the connection
#  half way through a file the first time.
#
#  The end-to-end installer run needs a release, a key and a network, and is
#  scripts/test/stranger.sh.
# ==========================================================================
set -uo pipefail

BLD=$'\033[1m'; GRN=$'\033[32m'; RED=$'\033[31m'; YEL=$'\033[33m'; OFF=$'\033[0m'
pass=0; failed=0

ok()  { pass=$((pass + 1));   printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; }
no()  { failed=$((failed + 1)); printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$1"
        shift; for l in "$@"; do printf '        %s\n' "$l"; done; }
skip(){ printf '  %s!!%s    %s\n' "$YEL" "$OFF" "$1"
        shift; for l in "$@"; do printf '        %s\n' "$l"; done; }

printf '\n%s  an installer that works twice%s\n\n' "$BLD" "$OFF"

command -v sha256sum >/dev/null 2>&1 || {
    skip "no sha256sum here, so nothing was checked"; printf '\n'; exit 2; }

SCRIPT=scripts/install_release.sh
VERIFY=scripts/verify_release.sh
V=0.1.17

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# ---------------------------------------------------------------------------
# 1. The verifier's question, asked the way install_release.sh asks it.
# ---------------------------------------------------------------------------
# Only the unlisted-file half: the signature half needs a key and is checked
# end to end by stranger.sh.
unlisted_in() {
    ( cd "$1" || return 1
      local listed f
      listed="$(sed 's/^[^ ]*  *[*]\?//' SHA256SUMS)"
      while IFS= read -r -d '' f; do
          f="${f#./}"
          case "$f" in
              SHA256SUMS|SHA256SUMS.asc|SIGNING-KEY.asc) continue ;;
              verify_release.sh|verify_release.ps1) continue ;;
          esac
          printf '%s\n' "$listed" | grep -qxF -- "$f" || printf '%s\n' "$f"
      done < <(find . ! -type d -print0 2>/dev/null) )
}

# A signed directory: the two archives and the list, nothing else.
make_dist() {
    local d="$1"
    mkdir -p "$d"
    printf 'node\n'  > "$d/wam-coin-v${V}-x86_64-linux-gnu.tar.gz"
    printf 'miner\n' > "$d/wam-miner-v${V}-x86_64-linux-gnu.tar.gz"
    ( cd "$d" && sha256sum "wam-coin-v${V}-x86_64-linux-gnu.tar.gz" \
                           "wam-miner-v${V}-x86_64-linux-gnu.tar.gz" \
          > SHA256SUMS )
    printf 'not a real signature\n' > "$d/SHA256SUMS.asc"
}

dist="$work/clean"
make_dist "$dist"
if [ -z "$(unlisted_in "$dist")" ]; then
    ok "a directory holding only the signed files verifies"
else
    no "the fixture is wrong: a clean directory reported unlisted files" \
       "found: $(unlisted_in "$dist" | tr '\n' ' ')"
fi

# ---------------------------------------------------------------------------
# 2. The same directory after a run extracted into it -- which is run two.
# ---------------------------------------------------------------------------
mixed="$work/mixed"
make_dist "$mixed"
mkdir -p "$mixed/wam-coin-v${V}/bin" "$mixed/wam-miner-v${V}"
printf 'elf\n' > "$mixed/wam-coin-v${V}/bin/wamd"
printf 'elf\n' > "$mixed/wam-coin-v${V}/bin/wam-cli"
printf 'elf\n' > "$mixed/wam-miner-v${V}/wam-miner"
# Release tarballs carry library symlinks, so the directory a second run
# verifies has those in it too.
ln -s libssl.so.3.0 "$mixed/wam-coin-v${V}/bin/libssl.so.3" 2>/dev/null || true

n="$(unlisted_in "$mixed" | wc -l | tr -d ' ')"
if [ "$n" -gt 0 ]; then
    ok "and the same directory with an unpacked tree in it does NOT ($n unlisted)"
else
    no "the fixture is wrong: an unpacked tree read as fully listed" \
       "this test cannot tell run one from run two, so it proves nothing"
fi

# ---------------------------------------------------------------------------
# 3. So the script must not hand the verifier a directory it extracts into.
# ---------------------------------------------------------------------------
if grep -q 'bash "\$VERIFY" "\$DIST"' "$SCRIPT"; then
    ok "$SCRIPT verifies dist/, which holds only what was signed"
else
    no "$SCRIPT verifies a directory that is not the download-only one" \
       "the verifier refuses a directory carrying files the list does not" \
       "name, and extraction puts several hundred of them there"
fi

if grep -qE '^tar -xzf .* -C "\$UNPACK"' "$SCRIPT"; then
    ok "and extracts somewhere else with tar -C"
else
    no "$SCRIPT extracts into the directory it verifies" \
       "which is the whole finding: the first run works and the second" \
       "refuses, after downloading and verifying"
fi

# Comment lines excluded: the script carries a record of the shape this line
# used to have, and a mention of old code is not old code. That is the same
# rule scripts/lib/quoted.py exists for, asked here in the one way a shell
# test can ask it.
if grep -v '^[[:space:]]*#' "$SCRIPT" \
        | grep -q 'bash "\$VERIFY" "\$WORK"'; then
    no "$SCRIPT is back to verifying \$WORK" \
       "\$WORK is where the unpacked trees live"
else
    ok "and \$WORK itself is never the verified directory"
fi

# A directory from before the split must still install, or an operator who
# ran the old script is stuck with a refusal and no instruction.
if grep -q 'moved     %s into dist/' "$SCRIPT"; then
    ok "and a directory from before the split is migrated, not refused"
else
    no "$SCRIPT does not move an old directory's signed files into dist/" \
       "an operator who ran the previous version has those four files in" \
       "\$WORK, so this run re-downloads them or verifies the wrong place"
fi

# ---------------------------------------------------------------------------
# 4. A download that was cut short is fetched again, not taken for the file.
# ---------------------------------------------------------------------------
served="$work/served"
make_dist "$served"
mkdir -p "$work/bin"
cat > "$work/bin/curl" <<EOF
#!/usr/bin/env bash
# curl -fsSL -o OUT URL
out="\$3"; name="\${4##*/}"
if [ -e "$work/drop" ]; then
    rm -f "$work/drop"
    head -c 2 "$served/\$name" > "\$out"
    exit 18
fi
cp "$served/\$name" "\$out"
EOF
chmod +x "$work/bin/curl"

: > "$work/drop"
install_once() {
    PATH="$work/bin:$PATH" bash "$SCRIPT" "$V" --root "$work/opt" 2>&1
}
install_once > "$work/first.txt"
if [ -e "$work/drop" ]; then
    no "the first run never reached the download" "$(tail -3 "$work/first.txt")"
fi
# The second run ends at the signature, which this fixture does not have. What
# is asked is whether the bytes it hands the verifier are the whole file.
install_once > "$work/second.txt"
got="$work/opt/wam-v${V}/dist"
if ( cd "$got" 2>/dev/null && sha256sum -c SHA256SUMS >/dev/null 2>&1 ); then
    ok "a download cut half way through is fetched again on the next run"
else
    no "half a file from a dropped connection is kept as the release" \
       "every later run says \"have\", hands it to the verifier and refuses" \
       "$(grep -E 'have|fetching' "$work/second.txt" | head -4 | tr '\n' ';')"
fi
if [ -z "$(unlisted_in "$got")" ]; then
    ok "and what was left of it is not in the directory being verified"
else
    no "dist/ holds something the signed list does not name" \
       "found: $(unlisted_in "$got" | tr '\n' ' ')"
fi

printf '\n'
if [ "$failed" -eq 0 ]; then
    printf '%s%s  %s checks: the signed directory stays signed%s\n\n' \
           "$GRN" "$BLD" "$pass" "$OFF"
    exit 0
fi
printf '%s%s  %s of %s checks failed%s\n\n' \
       "$RED" "$BLD" "$failed" "$((pass + failed))" "$OFF"
exit 1
