#!/usr/bin/env bash
# Repack the prepared local MPSS XNU build; never accesses a device.
set -euo pipefail
cd "$(dirname "$0")/../.."
build=${MODEM_0407_BUILD_DIR:-/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/modem-0407-local}
base=out/pas-init-0405-ci539
stamp=$(python3 -I -c 'import json; print(json.load(open("verify/sensor-modem-0415/candidate.json"))["marbletime"])')
dst="out/pas-0415-pd-${stamp}"
test -f "$build/kernel.development.marble"
test -d "$base"
test ! -e "$dst"
mkdir -p "$dst"
cp "$build/kernel.development.marble" "$dst/kernel.development.marble"

python3 -I - "$dst" <<'PY'
from pathlib import Path
from hashlib import sha256
import json, struct, sys

dst = Path(sys.argv[1])
candidate = json.loads(Path("verify/sensor-modem-0415/candidate.json").read_text())
base = Path("out/pas-init-0405-ci539")
raw = (dst / "kernel.development.marble").read_bytes()
cntp, nop = bytes.fromhex("28e21bd5"), bytes.fromhex("1f2003d5")
assert raw.count(cntp) == 1
offset = raw.index(cntp)
(dst / "kernel.adsp").write_bytes(raw[:offset] + nop + raw[offset + 4:])
cmdline = candidate["boot_line"]
assert len(cmdline.encode()) == candidate["boot_line_bytes"] <= 590
assert cmdline.count("marblemodempas=4") == 1
assert cmdline.count("marblemodemready=1") == 1
assert cmdline.count(f"marbletime={candidate['marbletime']}") == 1
(dst / "cmdline.txt").write_text(cmdline + "\n")
(dst / "cmdline.sha256").write_text(sha256(cmdline.encode()).hexdigest() + "\n")
PY

python3 -I scripts/mkpayload.py "$dst/kernel.adsp" "$base/marble.adt" \
    "$dst/modem.payload" --cmdline "$(cat "$dst/cmdline.txt")" \
    --ramdisk "$base/modem-init.fwblob" > "$dst/payload-build.txt"
bash tools/build_modem_low_shim.sh "$dst/modem.payload" "$dst/shim-build" > "$dst/loader-build.txt"
cp "$dst/shim-build/low-static.json" verify/sensor-modem-0415/low-static.json
python3 -I shim/mkbootimg_v4.py --kernel "$dst/shim-build/Image" \
    --ramdisk "$base/shim-build/ramdisk.bin" --cmdline console=null \
    -o "$dst/shim-build/shim-xnu.img" > "$dst/bootimg-build.txt"
python3 -I tools/verify_pas_init_candidate.py --lifecycle --worker-reset --ready-observation --active-smp2p --glink --glink-trace --modem-low \
    --raw-kernel "$dst/kernel.development.marble" --kernel "$dst/kernel.adsp" \
    --payload "$dst/modem.payload" --fwblob "$base/modem-init.fwblob" \
    --shim "$dst/shim-build/Image" --image "$dst/shim-build/shim-xnu.img" \
    --expected-cmdline "$(cat "$dst/cmdline.txt")" --local-commit 9f868b09d22519da7d6f9ea5153ebd52de00b0b3 \
    --out verify/sensor-modem-0415/static-preflight.json > "$dst/static-preflight.stdout.json"
