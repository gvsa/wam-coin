#!/usr/bin/env bash
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  Does stranger.sh know the difference between an unsigned candidate and a
#  verifier that failed?
# ===========================================================================
#
#  Section 2 of stranger.sh reads one bit from verify_release.sh: did it exit
#  non-zero. That is the right signal for a planted file and the wrong one
#  for a missing signature, because the verifier refuses both.
#
#  With SHA256SUMS.asc absent it refuses every time, so on 2026-11-29,
#  gating v0.1.16 from a staging directory before it had been signed, the
#  section reported:
#
#      FAIL  verify_release.sh refused an honest download
#      ok    it refuses unsigned files beside the release
#      ok    refused on its own: evil-setup.exe
#      ok    refused on its own: .hidden.tar.gz
#      ok    refused on its own: sub/wam-coin-...tar.gz
#      ok    refused on its own: a name carrying a newline
#
#  The failure was about the wrong thing -- it refused an UNSIGNED download,
#  correctly -- and the five greens were vacuous: not one of those files was
#  ever looked at. A check that passes for a reason unrelated to what it
#  tests is worse than a missing check.
#
#  So this asserts the shape of the verdict, not the verdict. It builds a
#  staging directory that is consistent and unsigned, which is exactly what
#  the directory looks like before step 4 of docs/RELEASING.md, and requires
#  that section 2 say so and claim nothing.
#
#  It guards the --from branch only. The published branch cannot be reached
#  without the network, and there a missing signature is still a hard
#  failure, which is the half this file does not prove.
#
#      exit 0  the section refuses to claim what it has not checked
#      exit 1  it claims it
#      exit 2  it could not be run
# ===========================================================================
set -uo pipefail

GRN=$'\033[32m'; RED=$'\033[31m'; OFF=$'\033[0m'
if [ ! -t 1 ]; then GRN=; RED=; OFF=; fi

ROOT="$(cd -- "$(dirname -- "$0")/../.." && pwd)"
HARNESS="$ROOT/scripts/test/stranger.sh"
[ -x "$HARNESS" ] || { printf '  !!    no %s\n' "$HARNESS"; exit 2; }

V=v0.1.16
STAGE="$(mktemp -d)" || exit 2
trap 'rm -rf -- "$STAGE"' EXIT

# A staging directory as it really is between packaging and signing:
# consistent, complete, and with no signature over the list.
A="wam-coin-$V-x86_64-linux-gnu.tar.gz"
printf 'this is not an archive, and nothing here unpacks it\n' > "$STAGE/$A"
( cd "$STAGE" && sha256sum "$A" > SHA256SUMS ) || exit 2
[ ! -e "$STAGE/SHA256SUMS.asc" ] || { printf '  !!    the fixture signed itself\n'; exit 2; }

OUT="$(cd "$ROOT" && bash "$HARNESS" "$V" --from "$STAGE" 2>&1)"

FAILED=0
ok()  { printf '  %sok%s    %s\n' "$GRN" "$OFF" "$*"; }
bad() { FAILED=1; printf '  %sFAIL%s  %s\n' "$RED" "$OFF" "$1"
        shift || true; for l in "$@"; do printf '        %s\n' "$l"; done; }

has() { printf '%s\n' "$OUT" | grep -qF -- "$1"; }

if has "NONE of section 2 ran"; then
    ok "it says the candidate is unsigned and that nothing in section 2 ran"
else
    bad "an unsigned candidate was not reported as unsigned" \
        "Section 2 of stranger.sh needs SHA256SUMS.asc, and it was not there."
fi

# THE PART THAT MATTERS MORE THAN THE FAILURE. Five greens that were really
# the verifier refusing a missing signature five times.
if has "refused on its own:"; then
    bad "it claims the verifier caught planted files it never looked at" \
        "SHA256SUMS.asc is absent, so verify_release.sh refuses whatever is" \
        "in the directory. Those lines are green for the wrong reason."
else
    ok "and claims nothing about the planted files it could not test"
fi

if has "refused an honest download"; then
    bad "it calls an unsigned release an honest download refused" \
        "The verifier was right. The sentence is about the wrong event."
else
    ok "and does not blame the verifier for a signature nobody made yet"
fi

# AND NOT SIGNING YET IS NOT A FAILURE.
#
# A skip is a gap in the evidence -- this project's own words for it -- and
# every candidate passes through the unsigned state on its way to a tag. If
# that state is red by construction, the colour stops meaning anything.
#
# The fixture here cannot reach zero failures: its archive is deliberately
# not an archive, so sections 3 onward fail honestly about THAT. What must
# hold is that nothing in the failure list is about the signature.
MISREPORTED="$(printf '%s\n' "$OUT" \
    | sed -n 's/^  FAIL  //p' \
    | grep -iE 'SHA256SUMS\.asc|verify_release|honest download|section 2|signature' || true)"
if [ -z "$MISREPORTED" ]; then
    ok "and does not fail a candidate for not being signed yet"
else
    bad "a failure was raised about the missing signature" \
        "$MISREPORTED" \
        "Every candidate is unsigned between packaging and step 4. If that" \
        "is a failure, the only way to a green run is to sign first, which" \
        "is the order this check exists to make unnecessary."
fi

printf '\n'
[ "$FAILED" -eq 0 ] \
    && printf '  section 2 claims only what the signature lets it claim\n\n' \
    || printf '  %ssection 2 is reporting on checks it did not run%s\n\n' "$RED" "$OFF"
exit "$FAILED"
