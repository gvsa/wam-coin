# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  releases.py -- which versions a stranger can actually download, and which
#                 of them is the newest
# ===========================================================================
#
#  Imported by every check that asks about a release: whether the versions our
#  documents name still exist, whether our own machines run the newest, whether
#  a clone is behind it, whether the bot announced it, which files it carries.
#
#  WHY IT IS A LIBRARY AND NOT A FUNCTION IN EACH
#
#  Those questions share one answer -- "what is the newest release" -- and
#  this repository has been bitten three times by the same shape: two copies
#  of one rule, written to agree and then maintained separately, which is not
#  agreement, it is coincidence with a deadline. docversion.py exists for
#  exactly that reason and says so in its own header.
#
#  So there is one definition of "newest". If it is ever wrong, it is wrong
#  in one place and every check says the same wrong thing, which is a bug
#  somebody finds. Two definitions drifting apart is a bug nobody finds.
#
#  WHY THE DOWNLOAD DIRECTORY AND NOT A TAG, OR AN API
#
#  A git tag is what we decided. The download directory is what a stranger
#  receives. Those came apart on 2026-09-24, when a code-hosting account was
#  suspended and every install instruction this project had ever printed
#  became a 404 while every tag was still perfectly in place.
#
#  check_docs_version.py asked api.github.com until that day, and then
#  reported "the documented version still exists FAIL -- HTTP 404" about
#  documentation that was correct. It was asking the wrong question: what
#  matters is not whether a release exists on somebody's platform, but whether
#  the URL the instructions give a reader answers when he fetches it.
#
#  AND WHAT A RELEASE SAYS OF ITSELF, FROM TWO HOMES
#
#  The message of a tag is the release note, and the files behind the tag are
#  what it was built from. Both are read from GitLab, and from Gitea when
#  GitLab does not answer.
# ===========================================================================

import json
import re
import urllib.request

DOWNLOADS = "https://wamcoin.org/downloads/"

HOMES = (
    {"tags": "https://gitlab.com/api/v4/projects/WAMCoin%2Fwam-coin"
             "/repository/tags?per_page=100",
     "file": "https://gitlab.com/WAMCoin/wam-coin/-/raw/{tag}/{path}"},
    {"tags": "https://gitea.com/api/v1/repos/WAMCoin/wam-coin/tags?limit=50",
     "file": "https://gitea.com/WAMCoin/wam-coin/raw/tag/{tag}/{path}"},
)

_UA = {"User-Agent": "wam-release-index"}


def _get(url, timeout):
    """The text at a URL. A redirect is a failure: a home that wants a sign-in
    answers 200 with its sign-in page, and that page is not the file."""
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.geturl() != url:
            raise OSError(f"{url} was redirected to {r.geturl()}")
        return r.read().decode("utf-8", "replace")


def published(timeout=25, base=DOWNLOADS):
    """({version: {"title", "has_binaries"}}, newest or None).

    The directory is served with autoindex, so its HTML lists one link per
    version. Parsing that is cruder than an API and has one large advantage:
    it sees exactly what a reader's browser would see.

    A version directory counts as real only if it holds a signed list. A
    folder with archives and no SHA256SUMS.asc is a download nobody can
    check, which this project says it will not publish -- so it is not
    something we may call the newest release either.
    """
    req = urllib.request.Request(base, headers=_UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        html = r.read().decode("utf-8", "replace")

    out = {}
    for tag in sorted(set(re.findall(r'href="v([0-9.]+)/"', html))):
        try:
            req2 = urllib.request.Request(base + "v" + tag + "/SHA256SUMS.asc",
                                          headers=_UA)
            with urllib.request.urlopen(req2, timeout=timeout) as r2:
                signed = bool(r2.read(1))
        except Exception:
            signed = False
        out[tag] = {"title": "v" + tag, "has_binaries": signed}

    newest = max(out, key=key) if out else None
    return out, newest


def archives(version, timeout=25, base=DOWNLOADS):
    """The names in the published SHA256SUMS of a version, or None."""
    try:
        text = _get(f"{base}v{version.lstrip('v')}/SHA256SUMS", timeout)
    except Exception:
        return None
    return {line.split(None, 1)[1].lstrip("*").strip()
            for line in text.splitlines() if len(line.split(None, 1)) == 2}


def tag_messages(timeout=25):
    """{"v0.1.13": what its tag says}, or None if neither home answered."""
    for home in HOMES:
        try:
            tags = json.loads(_get(home["tags"], timeout))
            found = {t["name"]: t.get("message") or "" for t in tags}
        except Exception:
            continue
        if found:
            return found
    return None


def file_at(tag, path, timeout=25):
    """The text of a file as it was at a tag, or None."""
    for home in HOMES:
        try:
            return _get(home["file"].format(tag=tag, path=path), timeout)
        except Exception:
            continue
    return None


def key(version):
    """Sortable form of "0.1.13".

    As integers, so v0.1.13 is newer than v0.1.9. Sorted as text it is not,
    and that is not a theoretical ordering problem on this project: the two
    versions that differ this way are the two that were live on our own seeds
    on 2026-11-01.
    """
    return [int(x) for x in version.strip().lstrip("v").split(".")]
