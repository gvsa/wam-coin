#!/bin/bash
# ===========================================================================
#  verify_release.sh -- one command, for someone who has no reason to trust us
# ===========================================================================
#
#      bash scripts/verify_release.sh                  # files in this directory
#      bash scripts/verify_release.sh ~/Downloads
#
#  WHY THIS EXISTS
#
#  Until 3 September 2026 the releases carried SHA256SUMS and nothing else.
#  A checksum file hosted beside the file it describes proves only that both
#  came from the same place: whoever can replace the binary can replace the
#  list, and the two will agree perfectly. It protects against a corrupted
#  download. It does not protect against anybody.
#
#  A signature is what cannot be produced without the key, and the key is not
#  on any machine this project exposes to the internet.
#
#  WHY IT IS A SCRIPT AND NOT THREE LINES IN A README
#
#  The three commands are easy to run and easy to run wrongly. `gpg --verify`
#  exits 0 on a good signature made by a key you have never seen; it also
#  prints a WARNING that reads alarming and is normal. `sha256sum -c` on a
#  file list that does not mention your download prints nothing and exits 0.
#  Someone checking a download for the first time should not have to know
#  either of those.
#
#  This refuses to print ok unless all three hold: the signature is good, it
#  was made by the fingerprint published in SECURITY.md, and the file in front
#  of you is the file that fingerprint signed for.
# ===========================================================================

set -uo pipefail

# The one in SECURITY.md, and nowhere else. Written here without spaces so it
# can be compared; printed with them so it can be read.
EXPECT="4BD4A8D3AFD43F5CBCB500E23798462FE00ADBA4"

GRN=$'\033[32m'; RED=$'\033[31m'; YLW=$'\033[33m'; BLD=$'\033[1m'; OFF=$'\033[0m'

# Where this script itself lives, resolved to an absolute path BEFORE the cd
# below. The order is the whole point.
#
# $0 is whatever the caller typed, and the caller is not standing in the repo:
# the command published in the announcement is
#
#     git clone https://gitlab.com/WAMCoin/wam-coin
#     bash wam-coin/scripts/verify_release.sh ~/Downloads
#
# so $0 is the relative path `wam-coin/scripts/verify_release.sh`. Resolving it
# after `cd "$DIR"` resolves it against ~/Downloads, where no such path exists,
# so SIGNING-KEY.asc beside it is never found, the fallback to the reader's own
# keyring is taken, and a reader who has imported nothing is told
#
#     FAIL  the signature over SHA256SUMS is NOT valid
#
# about a release that is perfectly good. That is the worst failure this script
# has: it accuses an honest release, at the exact moment someone is deciding
# whether to trust us, and it does it to every first-time reader.
#
# It was invisible because it only happens when the caller is OUTSIDE the repo.
# Every test run was `bash scripts/verify_release.sh <dir>` from the repo root,
# where dirname $0 is `scripts` and the fallback path happens to resolve. Found
# on 4 September 2026 by running the published command as a stranger would, on
# a clean directory, with an empty keyring.
SELF_DIR="$(cd -- "$(dirname -- "$0")" 2>/dev/null && pwd)"

DIR="${1:-.}"
cd "$DIR" 2>/dev/null || { echo "no such directory: $DIR" >&2; exit 2; }

say()  { printf '  %s\n' "$1"; }
# The name of a file somebody put here is text a terminal would obey: it could
# clear the screen, write our own verdict on it, and hide the real one.
shown() { printf '%s' "$1" | LC_ALL=C tr -c ' -~' '?'; }
HERE="$(pwd)"
case "$HERE" in *[![:print:]]*) HERE="(this folder, whose name cannot be shown)" ;; esac
ok()   { printf '  %sok%s    %s\n' "$GRN" "$OFF" "$1"; }
bad()  { printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$1"; }

echo
echo "${BLD}is this really the WAM release?${OFF}"
echo "  looking in: $HERE"
echo

# What this system calls the tool that hashes, and which package is for it.
case "$(uname -s)" in
    Darwin)       SHA=(shasum -a 256); PKG=arm64-apple-darwin.tar.gz ;;
    MINGW*|MSYS*) SHA=(sha256sum);     PKG=x86_64-w64-mingw32.zip ;;
    *)            SHA=(sha256sum);     PKG=x86_64-linux-gnu.tar.gz ;;
esac

command -v gpg >/dev/null 2>&1 || {
    bad "gpg is not installed. On Debian or Ubuntu: sudo apt install gnupg"
    say "      On macOS: brew install gnupg"
    echo; exit 2; }
command -v "${SHA[0]}" >/dev/null 2>&1 || {
    bad "${SHA[0]} is not installed, so nothing here can be hashed"
    echo; exit 2; }

# "Download it from the release page" is true, and it is not help.
#
# On 6 September 2026 an outside tester followed the two commands this project
# publishes -- clone, then verify -- and got exactly that line. He had done
# nothing wrong. The instruction never told him to fetch the release first,
# because whoever wrote it already had the files sitting in front of him. So a
# stranger was sent to a page to work out which of four files to take, at the
# moment he was still deciding whether this software could be trusted.
#
# The message carries the commands now. The version is read from the checkout
# he has just cloned, so they are commands and not a template.
if [ ! -f SHA256SUMS ]; then
    bad "SHA256SUMS is not in $HERE -- nothing has been downloaded yet"
    V="$(sed -n 's/^WAM_CLIENT_VERSION *= *"\([0-9.]*\)".*/\1/p' \
         "${SELF_DIR:-.}/patch_upstream.py" 2>/dev/null | head -1)"
    B="https://wamcoin.org/downloads"
    say ""
    say "Fetch the release into this directory first:"
    say ""
    if [ -n "$V" ]; then
        say "    cd $HERE"
        say "    curl -LO $B/v$V/SHA256SUMS"
        say "    curl -LO $B/v$V/SHA256SUMS.asc"
        say "    curl -LO $B/v$V/wam-coin-v$V-$PKG"
    else
        say "    $B/"
        say ""
        say "Take SHA256SUMS, SHA256SUMS.asc and the package you want."
    fi
    say ""
    say "Then run this again. SHA256SUMS.asc is the one that matters: it is the"
    say "signature, and without it nothing here can be proved."
    echo; exit 2
fi
[ -f SHA256SUMS.asc ] || {
    bad "SHA256SUMS.asc is not here -- that file IS the proof."
    say "A release without it cannot be checked. Do not run the binaries."
    echo; exit 1; }

# ---- 1. is the signature good, and whose is it? ---------------------------
#
# Verified in a throwaway keyring, not in yours.
#
# The first version ran `gpg --verify` against the caller's own keyring, which
# meant it failed for everybody who had not already imported the key -- that
# is, everybody running it for the first time, which is the entire audience.
# It printed "the signature is NOT valid" about a perfectly good release.
#
# Importing SIGNING-KEY.asc and verifying against THAT is not circular,
# because the key file is not the trust anchor: the fingerprint below is, and
# it is compared explicitly. A substituted key file changes the fingerprint,
# and the comparison is what catches it. Meanwhile nothing is added to the
# reader's keyring, which is not ours to modify.
KEYFILE=""
for c in SIGNING-KEY.asc \
         "${SELF_DIR:-.}/../SIGNING-KEY.asc" \
         "${SELF_DIR:-.}/SIGNING-KEY.asc"; do
    [ -f "$c" ] && { KEYFILE="$c"; break; }
done

TMPGPG="$(mktemp -d)" || { bad "no temporary folder could be made, so nothing was checked"; echo; exit 2; }
trap 'rm -rf "$TMPGPG"' EXIT
chmod 700 "$TMPGPG"

if [ -n "$KEYFILE" ]; then
    gpg --homedir "$TMPGPG" --batch --quiet --import "$KEYFILE" 2>/dev/null
    G=(gpg --homedir "$TMPGPG")
else
    # No key file beside the download. Fall back to the reader's keyring, and
    # say so, because then they must have imported it themselves.
    say "SIGNING-KEY.asc is not here; using the key already in your keyring"
    G=(gpg)
fi

out="$("${G[@]}" --status-fd 1 --verify SHA256SUMS.asc SHA256SUMS 2>/dev/null)"
if ! printf '%s' "$out" | grep -q "GOODSIG"; then
    bad "the signature over SHA256SUMS is NOT valid"
    if [ -n "$KEYFILE" ]; then
        say "SHA256SUMS was changed after it was signed, or the signature is not ours."
        say "Do not run the binaries."
    else
        say "Either the file was changed after signing, or you have not imported"
        say "the key:    gpg --import SIGNING-KEY.asc"
    fi
    echo; exit 1
fi

got="$(printf '%s' "$out" | grep -m1 "VALIDSIG" | awk '{print $3}')"
if [ "$got" != "$EXPECT" ]; then
    bad "signed by a key this project does not publish"
    say "  signed by : ${got:-unknown}"
    say "  expected  : $EXPECT"
    say ""
    say "This is what a substituted release looks like. Do not run the binaries."
    echo; exit 1
fi
ok "signed by the key published in SECURITY.md"

# ---- 2. do the files in front of you match what was signed? ---------------
#
# --ignore-missing so a person who downloaded only the node package is not
# told the miner package is missing. But it also means a directory with none
# of the files passes silently, so count what was actually checked.
#
# And count proof, never the absence of a complaint. A name on the list that
# is here has to be a file, and has to come back as OK. About one that cannot
# be read, or a folder under a listed name, the tool says "FAILED open or
# read", which was counted as nothing at all, so one good file carried them to
# the banner at the end.
#
# Reported by Lukman Arif, 26 December 2026.
listed_names="$(sed -E 's/^[^ ]* +[*]?//' SHA256SUMS)"
unread=""; res=""; said=0
while IFS= read -r n; do
    [ -e "$n" ] || [ -L "$n" ] || continue
    { [ -f "$n" ] && [ -r "$n" ]; } || unread="$unread       $n
"
done <<< "$listed_names"
if [ -z "$unread" ]; then
    res="$("${SHA[@]}" --ignore-missing -c SHA256SUMS 2>/dev/null)"; said=$?
    while IFS= read -r n; do
        [ -e "$n" ] || continue
        printf '%s\n' "$res" | grep -qxF -e "$n: OK" -e "$n: FAILED" || unread="$unread       $n
"
    done <<< "$listed_names"
fi
checked="$(printf '%s\n' "$res" | grep -c ': OK$' || true)"
failed="$(printf '%s\n' "$res" | grep -c ': FAILED$' || true)"

if [ "${failed:-0}" -gt 0 ]; then
    bad "$failed file(s) do not match what was signed"
    printf '%s\n' "$res" | grep ': FAILED$' | sed 's/^/       /'
    echo; exit 1
fi
if [ -n "$unread" ]; then
    bad "these are on the signed list, they are here, and they could not be read:"
    printf '%s' "$unread"
    say "Nothing is known about a file that was not read. Give yourself the right"
    say "to read it, or delete it and download it again."
    echo; exit 1
fi
if [ "${checked:-0}" -eq 0 ]; then
    bad "the signature is good, but none of the signed files are here"
    say "SHA256SUMS lists:"
    awk '{print "       " $2}' SHA256SUMS
    say "Nothing was verified. Download the file you want into this directory."
    echo; exit 1
fi
if [ "$said" -ne 0 ]; then
    bad "${SHA[0]} ended with an error, so its answer is not one"
    echo; exit 1
fi
ok "$checked file(s) match the signed list, byte for byte"

# AND THE OTHER DIRECTION, WHICH NOTHING CHECKED.
#
# `sha256sum -c` walks the LIST. A file sitting in this directory that
# SHA256SUMS does not name is never looked at -- and the banner below said
# "this is the WAM release, unmodified since it was signed" anyway.
#
# That is the whole verification for everyone who runs the command this
# project prints in every announcement. Anyone who can serve HTTP to a
# downloader -- a hostile mirror, a machine on the path, a compromised
# downloads page -- serves the genuine SHA256SUMS, the genuine signature and
# the genuine node tarball, all untouched, PLUS one extra release-shaped
# archive. The reader runs this, is told the release is unmodified, and
# extracts a binary nobody signed.
#
# It is reachable with no attacker at all: sign_release.sh records that the
# Windows and macOS archives have to be added to SHA256SUMS by hand, and
# package_release.sh deliberately leaves the wallet out of the list when Qt
# did not build. A missed step produces exactly this directory.
#
# Found in the pre-release review of v0.1.15.
# THREE PREFIXES IS NOT "EVERY FILE", AND THAT IS WHAT THE BANNER CLAIMS.
#
# This looped over `wam-coin-* wam-miner-* wam-qt-*` in the top directory.
# A shell glob matches none of: a file called anything else, a bare
# executable, a dotfile, or anything in a subdirectory. Measured by
# Radenlingga on 2026-11-26 against the real script with a throwaway key:
# evil.tar.gz, a bare `wamd`, a dotfile and sub/wam-coin-... all sat beside
# a genuine signed release and the script printed "unmodified since it was
# signed", exit 0, naming none of them.
#
# And the listed test was `grep -qxF`, which treats a newline inside the
# pattern as SEVERAL patterns -- so a file whose name contains a newline
# whose second line is a genuine listed name read as listed.
#
# Every file in the directory is examined now, at any depth, dotfiles
# included, except the two this verification is made of. `find -print0` and
# a NUL-separated read, because a file name may contain anything at all --
# which is the second half of the same finding.
#
# AND -type f IS NOT "EVERY FILE" EITHER. IT IS NOT TRUE OF A SYMBOLIC LINK.
#
# The third hole in this one check. `find . -type f` skips symbolic links
# entirely, so a link sitting in a release directory under a name SHA256SUMS
# does not list was never looked at, and the banner said every file is
# accounted for. A link named wamd, or libssl.so.3, pointing at anything the
# reader's machine already has, sat beside a genuine signed release and this
# script printed "unmodified since it was signed" and exited 0.
#
# A listed name is safe either way, because `sha256sum -c` follows the link
# and hashes what it resolves to. The hole is the unlisted one, which is the
# half this check exists to be.
#
# `! -type d` instead: everything that is not a directory. Symbolic links,
# and also FIFOs, sockets and device nodes, which are the same claim and the
# same answer -- this project ships regular files and nothing else, so
# anything else here is unlisted by construction.
#
# Reported by mpit, 10 December 2026.
#
# A folder find may not enter hides what is in it. find says so and ends with
# an error, and both were thrown away. They are kept now, and refused below.
# Reported by Lukman Arif, 26 December 2026.
LC_ALL=C find . ! -type d -print0 > "$TMPGPG/entries" 2> "$TMPGPG/unseen"; walked=$?
NL=$'\n'
unlisted_count=0
unlisted_show=""
while IFS= read -r -d '' f; do
    f="${f#./}"
    case "$f" in
        SHA256SUMS|SHA256SUMS.asc|SIGNING-KEY.asc) continue ;;
        verify_release.sh|verify_release.ps1) continue ;;
    esac
    # A NAME WITH A NEWLINE IN IT IS NOT A NAME, AND grep CANNOT BE ASKED
    # ABOUT ONE.
    #
    # The line above used to read "a name carrying a newline cannot match a
    # single listed line", and that was false. grep -F splits its PATTERN on
    # newlines, so `grep -qxF -- "$f"` with a two-line name asks whether any
    # listed line equals line one OR line two. A file called
    #
    #     evil-payload.exe<newline>wam-coin-v0.1.15-x86_64-linux-gnu.tar.gz
    #
    # matched on its second line and was treated as listed, so an unsigned
    # file sat in the release directory and this script printed "unmodified
    # since it was signed" and exited 0.
    #
    # Measured by mpit on 26 November 2026 against this script and the real
    # published release. It was the SECOND hole in this one check: the first
    # was three globs in the top directory, reported the same day.
    #
    # The fix is not a better grep. This project has never written a file
    # name containing a newline and never will, SHA256SUMS cannot express
    # one unambiguously, and a download carrying one is hostile by
    # construction. So it is unlisted by definition, before grep is asked
    # anything -- and grep is then only ever handed a single line.
    # Said about the entry, not guessed from its name. "Not in the signed
    # list" understates a symbolic link: the project ships none, so one here
    # was put here.
    tag=""
    if [ -L "$f" ]; then
        tag="   <- a symbolic link. This project ships none."
    elif [ ! -f "$f" ]; then
        tag="   <- not a regular file."
    fi
    if [ "${f#*"$NL"}" != "$f" ]; then
        unlisted_count=$((unlisted_count + 1))
        if [ "$unlisted_count" -le 20 ]; then
            unlisted_show="$unlisted_show$(shown "$f")$tag
"
        fi
    elif ! printf '%s\n' "$listed_names" | grep -qxF -- "$f"; then
        unlisted_count=$((unlisted_count + 1))
        if [ "$unlisted_count" -le 20 ]; then
            unlisted_show="$unlisted_show$(shown "$f")$tag
"
        fi
    fi
done < "$TMPGPG/entries"

if [ "$unlisted_count" -gt 0 ]; then
    bad "$unlisted_count file(s) are here and are NOT in the signed list:"
    printf '%s' "$unlisted_show" | while IFS= read -r n; do
        [ -n "$n" ] && printf '       %s\n' "$n"
    done
    [ "$unlisted_count" -gt 20 ] && say "       ... and $((unlisted_count - 20)) more"
    say "SHA256SUMS.asc signs SHA256SUMS and nothing else. A file the list"
    say "does not name is covered by nothing, whoever gave it to you."
    say "A '?' above is a character that cannot be printed -- a name holding"
    say "one is not a name this project ever wrote."
    echo; exit 1
fi
if [ "$walked" -ne 0 ]; then
    bad "part of this folder could not be read, so what is in it is not known:"
    head -20 "$TMPGPG/unseen" | while IFS= read -r n; do
        printf '       %s\n' "$(shown "$n")"
    done
    say "Give yourself the right to read it, or put the release files in a new"
    say "folder by themselves, and run this again there."
    echo; exit 1
fi

echo
echo "  ${GRN}${BLD}this is the WAM release, unmodified since it was signed${OFF}"
echo
echo "  What that does and does not tell you:"
echo "    it does    -- these bytes are the bytes the holder of that key signed"
echo "    it does not -- say the key belongs to anyone you should trust."
echo "                   Check the fingerprint in two places that are not the"
echo "                   same host: wamcoin.org/security/ and SECURITY.md in"
echo "                   the repository. Do not take it from an email or a"
echo "                   forum post."
echo
