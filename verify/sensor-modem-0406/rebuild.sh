#!/bin/bash
# Offline replay. Input is the unmodified xnu-kernel artifact from the pinned run.
set -euo pipefail
cd "$(dirname "$0")/../.."
base=out/pas-init-0405-ci539
dst=out/pas-0406-ci542
evidence=verify/sensor-modem-0406
commit=f0cabea8990bcb9301cf6c217309f38621ba6319
mkdir -p "$dst/shim-build"
unzip -jo "${1:?provide path to the CI 542 xnu-kernel zip}" \
    BUILD-IDENTITY.txt SHA256SUMS kernel.development.marble -d "$dst"
cmp "$dst/BUILD-IDENTITY.txt" verify/ci-0542/BUILD-IDENTITY.txt
cmp "$dst/SHA256SUMS" verify/ci-0542/SHA256SUMS
(cd "$dst" && LC_ALL=C shasum -a 256 -c SHA256SUMS)
python3 -I - "$base" "$dst" <<'PY'
from pathlib import Path
from hashlib import sha256
import json, sys
base, dst = map(Path, sys.argv[1:])
old = json.loads(Path("verify/sensor-modem-0405/static-preflight.json").read_text())
assert sha256((base / "modem-init.fwblob").read_bytes()).hexdigest() == old["ramdisk_sha256"]
assert sha256((base / "marble.adt").read_bytes()).hexdigest() == "86eef1d1a7ff3175ff0a19b72744124dd7e1530979d365c17e27bbb4f12b9022"
assert sha256((base / "shim-build/ramdisk.bin").read_bytes()).hexdigest() == "8b3c0c410977d31591acb40e7d7e19fba273b1744369a931d0925867032b981a"
raw = (dst / "kernel.development.marble").read_bytes()
cntp, nop = bytes.fromhex("28e21bd5"), bytes.fromhex("1f2003d5")
assert raw.count(cntp) == 1
(dst / "kernel.adsp").write_bytes(raw.replace(cntp, nop))
cmdline = old["boot_line"].replace("marbletime=1797981600", "marbletime=1798008600")
assert cmdline != old["boot_line"] and len(cmdline.encode()) <= 590
(dst / "cmdline.txt").write_text(cmdline + "\n")
PY
python3 -I scripts/mkpayload.py "$dst/kernel.adsp" "$base/marble.adt" "$dst/modem.payload" \
    --cmdline "$(cat "$dst/cmdline.txt")" --ramdisk "$base/modem-init.fwblob"
# Keep the validated 0405 shim through the 4 KiB-aligned payload boundary.
# Match the image_size update in shim/build_xnu.sh.
python3 -I - "$base" "$dst" <<'PY'
from pathlib import Path
from hashlib import sha256
import struct, sys
base, dst = map(Path, sys.argv[1:])
with (base / "shim-build/Image").open("rb") as f:
    image = bytearray(f.read(0xb18000))
assert sha256(image).hexdigest() == "8415df3f0bf4f6b96a20c7a43421b8e8c946d71b053fd2aeb66b856479e83ee7"
image.extend((dst / "modem.payload").read_bytes())
struct.pack_into("<Q", image, 16, len(image))
(dst / "shim-build/Image").write_bytes(image)
PY
python3 -I shim/mkbootimg_v4.py --kernel "$dst/shim-build/Image" \
    --ramdisk "$base/shim-build/ramdisk.bin" --cmdline console=null -o "$dst/shim-build/shim-xnu.img"
python3 -I tools/verify_pas_init_candidate.py --lifecycle --worker-reset \
    --raw-kernel "$dst/kernel.development.marble" --kernel "$dst/kernel.adsp" \
    --payload "$dst/modem.payload" --fwblob "$base/modem-init.fwblob" \
    --shim "$dst/shim-build/Image" --image "$dst/shim-build/shim-xnu.img" \
    --expected-cmdline "$(cat "$dst/cmdline.txt")" --ci-run 542 --ci-commit "$commit" \
    --out "$dst/static-preflight.json"
if [ -f "$evidence/static-preflight.json" ]; then
    cmp "$evidence/static-preflight.json" "$dst/static-preflight.json"
fi
