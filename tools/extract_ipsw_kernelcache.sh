#!/usr/bin/env bash
# Extract the raw kernelcache Mach-O from an iOS IPSW.
#
#   extract_ipsw_kernelcache.sh <ipsw> [output.macho]
#
# The IPSW is a zip whose root carries kernelcache.release.<board> wrapped in
# IM4P.  pyimg4 strips the container; the result is the prelinked Mach-O that
# tools/prelink_info.py reads.
set -euo pipefail

IPSW=${1:?usage: extract_ipsw_kernelcache.sh <ipsw> [output.macho]}
OUT=${2:-}

PYIMG4=$(command -v pyimg4 || true)
if [ -z "$PYIMG4" ]; then
  for cand in "$HOME/Library/Python"/*/bin/pyimg4 /usr/local/bin/pyimg4; do
    [ -x "$cand" ] && PYIMG4=$cand && break
  done
fi
[ -n "$PYIMG4" ] || { echo "pyimg4 not found: pip3 install --user pyimg4" >&2; exit 1; }

NAME=$(unzip -l "$IPSW" | awk '$4 ~ /^kernelcache\.release/ {print $4; exit}')
[ -n "$NAME" ] || { echo "no kernelcache.release* in $IPSW" >&2; exit 1; }
echo "kernelcache entry: $NAME"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
unzip -o -q "$IPSW" "$NAME" -d "$TMP"

if [ -z "$OUT" ]; then
  OUT="$(dirname "$IPSW")/${NAME%.release*}.macho"
  # keeps board suffix: kernelcache.release.d22 -> kernelcache.d22.macho
  OUT="$(dirname "$IPSW")/$(basename "${NAME%.release*}").macho"
fi

"$PYIMG4" im4p extract -i "$TMP/$NAME" -o "$OUT" >/dev/null

# pyimg4 leaves a cafebabe fat wrapper with a single arm64 slice; thin it so
# every section offset in later analysis is relative to the Mach-O itself.
if [ "$(dd if="$OUT" bs=1 count=4 2>/dev/null | xxd -p)" = "cafebabe" ]; then
  lipo -thin arm64 "$OUT" -output "$OUT.thin"
  mv "$OUT.thin" "$OUT"
fi

echo "wrote $OUT ($(stat -f '%z' "$OUT" 2>/dev/null || stat -c '%s' "$OUT") bytes)"
/usr/bin/file "$OUT" 2>/dev/null || true
