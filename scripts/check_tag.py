#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  check_tag.py -- a tag is pushed once, so it is read before that
# ===========================================================================
#
#      python scripts/check_tag.py v0.1.18 [the tag, or the object it is]
#      scripts/hooks/pre-push runs it for every v* tag that leaves
#
#  The message of a release's tag is the page a reader opens at GitLab and the
#  text the channels are sent, and nobody may move the tag to correct it. So:
#
#    * is it a tag with a message? A light one shows the commit's instead, and
#      v0.1.7 was announced with that.
#    * does its commit build the version it names? v0.1.1 did not.
#    * is the message the one that was read, posts/<version>/TAG_MESSAGE.txt?
#    * does it have a line `MANDATORY:` when a consensus value changed, and
#      only then? v0.1.5 changed one and had no line; v0.1.7 had a line and
#      changed none.
#
#  Exit 0 yes, 1 no, 2 it could not be asked.
# ===========================================================================

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import consensus_floor  # noqa: E402  -- needs the path above

FIRST = (0, 1, 18)              # the ones before it were cut before this rule
# As the bot reads it, and scripts/check_checkout_current.sh.
MANDATORY = re.compile(r"^[ \t>*_]*MANDATORY:", re.I | re.M)
SIGNATURE = re.compile(r"^-----BEGIN (?:SSH|PGP) SIGNATURE-----$.*", re.M | re.S)

GRN, RED, YLW, OFF = ("\033[32m", "\033[31m", "\033[33m", "\033[0m") \
    if sys.stdout.isatty() else ("",) * 4
for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding="utf-8", errors="replace")


def git(*args):
    """What git says, or None. In UTF-8 whatever this machine speaks."""
    import subprocess
    r = subprocess.run(["git", "-C", str(consensus_floor.REPO), *args], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def as_git_keeps_it(text):
    """`git tag -F` drops lines that begin with #, spaces at the end of a line,
    and blank lines after the first of several."""
    lines = [l.rstrip() for l in text.replace("\r\n", "\n").split("\n") if not l.startswith("#")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")


def wrong_with(version, ref):
    """Every reason this tag must not leave."""
    if (git("cat-file", "-t", ref) or "").strip() != "tag":
        yield "it is not an annotated tag, so its notes would be the commit's message"
        return
    head, _, message = git("cat-file", "tag", ref).partition("\n\n")
    message = SIGNATURE.sub("", message)
    named = re.search(r"^tag (\S+)$", head, re.M)
    if not named or named.group(1) != version:
        yield f"the tag inside is called {named.group(1) if named else 'nothing'}"

    at = f"{ref}^{{commit}}"
    m = re.search(r'^WAM_CLIENT_VERSION\s*=\s*"([^"]+)"',
                  git("show", f"{at}:scripts/patch_upstream.py") or "", re.M)
    if not m or f"v{m.group(1)}" != version:
        yield f"its commit builds {'v' + m.group(1) if m else 'no version'}"

    path = f"posts/{version}/TAG_MESSAGE.txt"
    read = git("show", f"{at}:{path}")
    if read is None:
        yield f"its commit has no {path}, so nobody read the message"
    elif as_git_keeps_it(read) != as_git_keeps_it(message):
        yield f"its message is not the one in {path}"

    before = [t for t in consensus_floor.tags() if consensus_floor.ver_tuple(t) < consensus_floor.ver_tuple(version)]
    old = consensus_floor.fingerprint(before[-1]) if before else None
    new = consensus_floor.fingerprint_text(git("show", f"{at}:{consensus_floor.CHAINPARAMS}"),
                                           git("show", f"{at}:{consensus_floor.PARAMS}"), version)
    if old is None or new is None:
        yield "the consensus values could not be compared with the release before it"
    elif old != new and not MANDATORY.search(message):
        yield (f"a consensus value changed since {before[-1]} and no line says MANDATORY: "
               "an older node would leave the chain and nothing would tell it")
    elif old == new and MANDATORY.search(message):
        yield f"it says MANDATORY and no consensus value changed since {before[-1]}"


def main(argv):
    if len(argv) not in (1, 2) or not re.fullmatch(r"v\d+\.\d+\.\d+", argv[0]):
        print("usage: check_tag.py vX.Y.Z [tag object]")
        return 2
    version, ref = argv[0], argv[1] if len(argv) == 2 else f"refs/tags/{argv[0]}"
    if consensus_floor.ver_tuple(version) < FIRST:
        print(f"  {GRN}ok{OFF}    {version} was cut before tags were read")
        return 0
    if git("cat-file", "-t", ref) is None:
        print(f"  {YLW}!!{OFF}    there is no tag {version} here to read")
        return 2
    wrong = list(wrong_with(version, ref))
    for why in wrong:
        print(f"  {RED}FAIL{OFF}  {version}: {why}")
    if not wrong:
        print(f"  {GRN}ok{OFF}    {version}: the tag says what was read, and builds what it names")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
