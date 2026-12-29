#!/usr/bin/env bash
# ===========================================================================
#  test_try_again.sh -- a line that drops twice does not end a build
# ===========================================================================
#
#      bash scripts/test/test_try_again.sh
#
#  The five scripts that fetch what a release is built from are run with every
#  tool replaced by one that does nothing, except that whatever is fetched
#  fails twice before it arrives. Nothing is reached and nothing is built: each
#  script is watched until it has its sources, and stops there by itself.
# ===========================================================================
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 2
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
export T TRY_AGAIN_PAUSE=0
export RANDOMX_PIN CORE_PIN
RANDOMX_PIN="$(sed -n 's/^RANDOMX_COMMIT_PINNED=//p' scripts/fetch-upstream.sh)"
CORE_PIN="$(sed -n 's/^UPSTREAM_COMMIT_PINNED=//p' scripts/fetch-upstream.sh)"
bad=0

mkdir "$T/bin"
cat > "$T/bin/tool" <<'TOOL'
#!/usr/bin/env bash
arrives() {     # what: written down, and refused the first two times
    echo "$1" >> "$T/asked"
    [ "$(grep -cxF -- "$1" "$T/asked")" -ge 3 ]
}
after() { local want="$1"; shift; while [ $# -gt 1 ]; do [ "$1" = "$want" ] && { echo "$2"; return; }; shift; done; }
case "${0##*/} $*" in
    "uname -m")      echo "$MACHINE" ;;
    "uname "*)       echo "$SYSTEM" ;;
    git\ *rev-parse*) case "$2" in *randomx) echo "$RANDOMX_PIN" ;; *) echo "$CORE_PIN" ;; esac ;;
    git\ clone\ *)   arrives "${*: -2:1}" && mkdir -p "${*: -1}/.git" ;;
    curl\ *)         arrives "${*: -1}" && : > "$(after -o "$@")" ;;
    make\ *download-one*) arrives "the sources of depends" && : > "$T/have-sources" ;;
    make\ *depends*) [ -f "$T/have-sources" ] || { echo "the sources of depends" >> "$T/asked"; exit 1; }
                     echo "depends built" >> "$T/asked"; exit 1 ;;
    cmake\ -S*)      d="$(after -B "$@")"; mkdir -p "$d"; : > "$d/librandomx.a"
                     printf '#!/bin/sh\n' > "$d/randomx-tests"; chmod +x "$d/randomx-tests" ;;
    *mingw32-g++\ -v) echo "Thread model: posix" ;;
    file\ *)         echo "current ar archive, COFF" ;;
esac
TOOL
chmod +x "$T/bin/tool"
for t in uname git curl make cmake autoconf automake libtool libtoolize pkg-config patch patchelf perl \
         file ar x86_64-w64-mingw32-gcc x86_64-w64-mingw32-g++ x86_64-w64-mingw32-windres; do
    cp "$T/bin/tool" "$T/bin/$t"
done

# name  system  machine  what it must have asked for, in order  script [arguments]
watch() {
    local name="$1" want="$4"
    rm -rf "$T/build" "$T/have-sources"; : > "$T/asked"
    if [ "$5" != scripts/fetch-upstream.sh ]; then
        mkdir -p "$T/build/randomx" "$T/build/wam-core/depends/hosts"
        echo "OSX_MIN_VERSION=11.0" > "$T/build/wam-core/depends/hosts/darwin.mk"
        printf '#!/bin/sh\n' > "$T/build/wam-core/configure"
        chmod +x "$T/build/wam-core/configure"; : > "$T/build/wam-core/configure.ac"
    fi
    SYSTEM="$2" MACHINE="$3" BUILD_DIR="$T/build" OUT_DIR="$T/out" PATH="$T/bin:$PATH" \
        bash "${@:5}" > "$T/said" 2>&1
    local got; got="$(uniq -c "$T/asked" | awk '{n=$1; $1=""; printf "%s x%s;", substr($0,2), n}')"
    if [ "$got" = "$want" ]; then printf '  ok    %s\n' "$name"
    else printf '  FAIL  %s\n          asked for  %s\n          wanted     %s\n' "$name" "$got" "$want"
         tail -4 "$T/said" | sed 's/^/          | /'; bad=1; fi
}

echo "  each source is asked for again until it arrives"
D="the sources of depends x3;depends built x1;"
watch "the two trees everything starts from" Linux x86_64 \
    "https://github.com/tevador/RandomX.git x3;https://github.com/bitcoin/bitcoin.git x3;" scripts/fetch-upstream.sh
watch "OpenSSL" Linux x86_64 \
    "$(sed -n 's/^OSSL_VERSION="\(.*\)"/https:\/\/github.com\/openssl\/openssl\/releases\/download\/openssl-\1\/openssl-\1.tar.gz x3;/p' scripts/build_openssl.sh)" \
    scripts/build_openssl.sh --target linux
watch "the libraries, for macOS"   Darwin arm64  "$D" scripts/build_macos.sh
watch "the libraries, for Linux"   Linux  x86_64 "$D" scripts/build_linux.sh
watch "the libraries, for Windows" Linux  x86_64 "$D" scripts/build_windows.sh

echo "  and not for ever"
. scripts/lib/try_again.sh
n=0; never()  { n=$((n + 1)); return 7; }
try_again never 2>/dev/null; rc=$?
[ "$n $rc" = "10 7" ] && echo "  ok    ten times, and the last answer is the answer" \
    || { echo "  FAIL  asked $n times and answered $rc"; bad=1; }
n=0; once() { n=$((n + 1)); }
try_again once
[ "$n" = 1 ] && echo "  ok    what works is asked for once" || { echo "  FAIL  asked $n times for what worked"; bad=1; }
exit "$bad"
