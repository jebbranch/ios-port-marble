#!/usr/bin/env bash
# Rebuild an embedded-payload MPSS shim offline. The optional third argument
# names a source tree when testing these two loader sources as an overlay.
# Output is local and includes the supplied payload. Do not commit or upload it.
set -euo pipefail
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    echo "Usage: $0 PAYLOAD NEW_OUTPUT_DIR [XNU_GH]" >&2
    exit 2
fi
overlay=$(cd "$(dirname "$0")/.." && pwd)
repo=$(cd "${3:-$overlay}" && pwd)
payload=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
test -f "$payload"
test ! -e "$2"
mkdir -p "$2"
out=$(cd "$2" && pwd)
stage=$out/source
mkdir "$stage"
cp "$repo"/shim/*.{S,c,h,ld,sh,py} "$stage/"
cp "$overlay"/shim/{loader.c,modem_low.h} "$stage/"
# Keep build_xnu.sh's generated files inside the private output tree.
cp -p "$repo"/shim/{pcm.raw,splash.png,splash.bgra,gmu_gen70000.bin} "$stage/"
test -s "$stage/pcm.raw" && test -s "$stage/splash.bgra"
ndk=${ANDROID_NDK_HOME:-/opt/homebrew/Caskroom/android-ndk/28/AndroidNDK13004108.app/Contents/NDK}
env -i HOME="$HOME" PATH="$PATH" LC_ALL=C ANDROID_NDK_HOME="$ndk" \
    SHIM_BUILD_OUT_DIR="$out" /bin/bash "$stage/build_xnu.sh" "$payload"
python3 -I - "$payload" "$out" <<'PY'
from hashlib import sha256
from pathlib import Path
import json, struct, sys
payload, dest = map(Path, sys.argv[1:])
image = (dest / 'Image').read_bytes()
p = payload.read_bytes()
off = len(image) - len(p)
def require(ok, reason):
    if not ok:
        raise SystemExit(reason)
require(off > 0 and off % 4096 == 0 and image[off:] == p, 'payload embedding mismatch')
require(image[56:60] == b'ARM\x64' and struct.unpack_from('<QQQ', image, 8) ==
        (0, len(image), 10), 'bad arm64 Image header')
require(len(image) <= 0xb6000000 - 0xa8000000, 'image too large for the low window')
require(p[:8] == b'MARBLEXN' and len(p) >= 0x2a8, 'bad payload')
version, count = struct.unpack_from('<II', p, 8)
require(version == 1 and 0 < count <= 64, 'unsupported payload layout')
vbase, _, adt, adt_size, _, phys, mem = struct.unpack_from('<7Q', p, 16)
require((phys, mem) == (0x840000000, 0x100000000), 'unexpected physical aperture')
require(adt_size and ((adt + adt_size + 15) & ~15) == len(p), 'bad ADT extent')
cmd = p[0x48:0x2a8].split(b'\0', 1)[0]
require(len(cmd) <= 590 and [v for v in cmd.split() if v.startswith(b'marblemodemlow=')]
        == [b'marblemodemlow=0x00000000'], 'expected a single zero placeholder')
cursor = 0x2a8 + count * 32
eligible = []
for i in range(count):
    va, vs, f, fs = struct.unpack_from('<4Q', p, 0x2a8 + 32*i)
    require(vbase <= va < vbase + mem and va + vs <= vbase + mem and fs <= vs and
            cursor == f and f + fs <= adt and va % 8 == 0, 'segment layout mismatch')
    cursor = (f + fs + 15) & ~15
    # A 64 KiB aligned slot must fit regardless of Image base alignment.
    if fs >= 0x290000 + 0xffff:
        eligible.append(i)
require(cursor == adt and eligible, 'no whole copied segment has enough room')
prefix = bytearray(image[:off])
prefix[16:24] = bytes(8)
allowed_prefixes = {
    '16e518fe40d5a4524d07f5f32881d6dec55038b4d11cf5fe8abab149e90d5dd6',
    # 0416 uses the committed startup-banner suppression change (840c3b4).
    'b11b622825629f4ee67520011f3e67027bd4b654a23add40672f840dc145cef9',
}
prefix_sha = sha256(prefix).hexdigest()
require(prefix_sha in allowed_prefixes, 'review rebuilt shim prefix before release')
report = dict(passed=True, ownership_proven=False, runtime_handoff_required=True,
              prefix_bytes=off, prefix_normalized_sha256=prefix_sha,
              image_bytes=len(image), image_sha256=sha256(image).hexdigest(),
              eligible_segments=eligible, record_offset='0x2000',
              low_window=['0xa8000000', '0xb6000000'], low_bytes=0x290000)
text = json.dumps(report, indent=2) + '\n'
(dest / 'low-static.json').write_text(text)
print(text, end='')
PY
