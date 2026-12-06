#!/bin/bash
# Download the GitHub Actions `xnu-kernel-wifi` artifact for a given run ID,
# verify its SHA256SUMS + Wi-Fi symbols/markers, and locally patch CNTP_CTL_EL0 -> NOP.
#
#   ./scripts/fetch_wifi_kernel.sh <run-id>
#
# Output: out/kernel.wifi.adsp (ready for `KERNEL=out/kernel.wifi.adsp ./scripts/mkimage.sh ...`)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
RUN_ID="${1:?usage: fetch_wifi_kernel.sh <run-id>}"
OUT_DIR="${OUT_DIR:-$ROOT/out}"
ZIP="$OUT_DIR/github-$RUN_ID-xnu-kernel-wifi.zip"
UNPACK="$OUT_DIR/wifi-artifact-$RUN_ID"

mkdir -p "$OUT_DIR"
if [ ! -s "$ZIP" ]; then
  if ! "$HERE/fetch_github_artifact.sh" "$RUN_ID" xnu-kernel-wifi "$ZIP"; then
    python3 "$HERE/download_actions_artifact.py" "$RUN_ID" xnu-kernel-wifi "$ZIP"
  fi
fi

rm -rf "$UNPACK"
mkdir -p "$UNPACK"
unzip -q -o "$ZIP" -d "$UNPACK"
(cd "$UNPACK" && shasum -a 256 -c SHA256SUMS)

RAW="$UNPACK/kernel.wifi"
[ -s "$RAW" ] || { echo "missing kernel.wifi in $ZIP" >&2; exit 1; }

xcrun nm -gU "$RAW" > "$UNPACK/wifi-symbols.txt"
for sym in _marble_wifi_runtime_start _nw_wifi_start _marble_wifi_smmu_commit _marble_wifi_init; do
  LC_ALL=C grep -Eq "[[:space:]][A-Za-z][[:space:]]${sym}\$" "$UNPACK/wifi-symbols.txt" || {
    echo "error: kernel.wifi missing symbol $sym" >&2; exit 1
  }
done

DEST="$OUT_DIR/kernel.wifi.adsp"
cp "$RAW" "$DEST"
python3 -I - "$DEST" <<'PY'
import sys
p = sys.argv[1]
d = bytearray(open(p, 'rb').read())
pat = bytes.fromhex('28e21bd5')          # msr CNTP_CTL_EL0, x8
repl = bytes.fromhex('1f2003d5')         # nop
offs = []
i = 0
while True:
    j = d.find(pat, i)
    if j < 0:
        break
    offs.append(j)
    i = j + 1
print('CNTP_CTL occurrences:', [hex(o) for o in offs])
assert len(offs) == 1, 'expected exactly one CNTP_CTL site'
d[offs[0]:offs[0] + 4] = repl
open(p, 'wb').write(d)
print('patched CNTP_CTL at', hex(offs[0]))
PY
shasum -a 256 "$DEST"
echo "ready: $DEST"
