#!/bin/bash
# Build the RAM-only boot image:
#   patched XNU kernel + ADSP firmware blob -> XNU payload -> shim -> boot.img
#
#   ADSP_FW_DIR=/path/to/adsp2-segments ./scripts/mkimage.sh [extra boot args ...]
#
# Inputs:
#   out/kernel.adsp          from scripts/fetch_kernel.sh
#   $ADSP_FW_DIR/adsp2.*     split firmware pulled from YOUR phone
#                            (scripts/extract_adsp_fw.sh), default
#                            $HOME/Desktop/marble-ios/work/adsp-fw
# Output:
#   images/shim-iosroot-adsp.img
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
OUT="$ROOT/out"
K="${KERNEL:-$OUT/kernel.adsp}"
FW_DIR="${ADSP_FW_DIR:-$HOME/Desktop/marble-ios/work/adsp-fw}"

[ -f "$K" ] || { echo "missing $K; run scripts/fetch_kernel.sh first" >&2; exit 1; }
[ -f "$FW_DIR/adsp2.mdt" ] || {
  echo "missing $FW_DIR/adsp2.mdt; run scripts/extract_adsp_fw.sh" >&2; exit 1; }

python3 -I - "$K" <<'PY'
import sys
d = open(sys.argv[1], 'rb').read()
n = d.count(bytes.fromhex('28e21bd5'))
if n:
    sys.exit('refusing: kernel still has %d unpatched MSR CNTP_CTL' % n)
PY

# ufsroot_* describe the HFS+ root image that lives in this phone's userdata
# partition.  Change them if your partition layout differs.
# Two base args are deliberately NOT listed, both provable no-ops that were
# eating the 607-byte boot-args field:
#   cs_debug=0    - bsd/kern/kern_cs.c:87 initialises int cs_debug = 0
#   marblekeys=1   - xnu/patches/0060-marble-keys...:marble_keys_init() starts at
#                   int enabled = 1, so only marblekeys=0 changes anything
CMDLINE='debug=0xc serial=3 cpus=1 keepsyms=1 -noprogress rd=ufsroot0 ufsroot=userdata ufsroot_lba=0x3603600 ufsroot_blocks=5243387 ufsrw=1 rootrw=1 wdt=-1 marbleusb=2 ufslogsecs=1 marblesample=- cs_enforcement_disable=1 unentitled_ios_sim_launch=1 marbletouch=0 marble_touch=1 marblefb_noconsole=1 marbleiolog=- marbleadsp=1 gicrstride=0x40000 marblebatt=1 marbleglink=1 marblereboot=1'
for a in "$@"; do
  if [[ "$a" == *=* ]]; then
    key="${a%%=*}"
    if [[ " $CMDLINE " == *" $key="* ]]; then
      CMDLINE=$(python3 -c 'import re, sys; s, k, a = sys.argv[1], sys.argv[2], sys.argv[3]; print(re.sub(r"(?:(?<=^)|(?<= ))" + re.escape(k) + r"=[^ ]*", lambda _: a, s, count=1))' "$CMDLINE" "$key" "$a")
      continue
    fi
  fi
  CMDLINE="$CMDLINE $a"
done
# KEEPALIVE=1 builds an image that stays in iOS instead of resetting itself
# after boot.  Use it when a human needs to touch the GUI (e.g. to feel the
# haptics); log collection needs the default reset behaviour.
if [ "${KEEPALIVE:-0}" = 1 ]; then
  CMDLINE=$(printf '%s' "$CMDLINE" | sed 's/ *marblereboot=1//')
fi
# CPUS=n replaces the single-core default; interactive testing needs the
# other cores available or every GPIO-bitbang or I2C scan stalls the UI.
if [ -n "${CPUS:-}" ]; then
  CMDLINE=$(printf '%s' "$CMDLINE" | sed "s/cpus=[0-9]*/cpus=$CPUS/")
fi
# QUIET=1 turns kernel debug output and the persistent MARBLELOG ring off
# (debug=0 + marblelog=0).  The ring costs disk I/O; skip it on keepalive
# images where no log collection is planned.
if [ "${QUIET:-0}" = 1 ]; then
  CMDLINE=$(printf '%s' "$CMDLINE" | sed 's/debug=0xc/debug=0/')
  CMDLINE="$CMDLINE marblelog=0"
fi
# Host wall clock at image build time; XNU sets its calendar from this.
CMDLINE="$CMDLINE marbletime=$(date +%s)"

# MARBLEIOLOG=<procname[,procname]> turns on the userspace IOKit query trace
# that 0049-marble-iokit-trace.patch already compiles into every kernel:
# every io_service_get_matching_services / _service / add_notification /
# registry-path lookup made by a named process is printed as
#   IOK <name>: matching <dict> -> <N found | class | none>
# capped at 400 lines per boot.  The base string carries marbleiolog=- (off), so
# the flag has to be substituted rather than appended - PE_parse_boot_argn
# returns the FIRST match, and the base copy comes earlier in the line.  This
# has never been enabled in any archived ring (no "IOK " line in logs/ring-*.txt
# at all), which makes it the cheapest answer we can get to "does anything in
# userspace even look for an audio class".
if [ -n "${MARBLEIOLOG:-}" ]; then
  CMDLINE=$(printf '%s' "$CMDLINE" | sed "s/marbleiolog=-/marbleiolog=${MARBLEIOLOG}/")
fi

# The boot-args field is 607 bytes: mkpayload.py puts CMDLINE at 0x48 and the
# segment table at 0x2a8, i.e. BOOT_LINE_LENGTH 608 (kernel + sysctl copy it
# with strlcpy(..., BOOT_LINE_LENGTH)).  Until now anything past byte 606 was
# sliced off in silence, which voided whole cells and corrupted one value:
# ring-ab lost marbleibatburst/marbleaudioprobe/marblebufs (so its tone ran
# uncapped at 1200 buffers instead of 30), and ring-i4's "marblebufs=30" was cut
# mid-value into "marblebufs=3" and then looked like a valid measurement.
# Budget 590 so a future append cannot land exactly on the edge.
if [ "${#CMDLINE}" -gt 590 ]; then
  echo "::error::cmdline is ${#CMDLINE} bytes; the field holds 607 and byte 590 is the budget." >&2
  echo "   tail that would be lost: ${CMDLINE:560}" >&2
  exit 1
fi

mkdir -p "$OUT"

# The ADT needs Apple's D22AP device tree (product metadata).  It is not in
# this repo; extract it from YOUR iPhone X IPSW and point D22AP_ADT at it
# (default: research/ipsw-x/d22ap.adt).
BASE_ADT="${D22AP_ADT:-$ROOT/research/ipsw-x/d22ap.adt}"
[ -f "$BASE_ADT" ] || {
  echo "missing Apple base ADT: $BASE_ADT" >&2
  echo "set D22AP_ADT=/path/to/d22ap.adt (see scripts/mkadt.py header)" >&2
  exit 1; }
D22AP_ADT="$BASE_ADT" python3 -I "$ROOT/scripts/mkadt.py" "$OUT/marble.adt" --highmem

FW_ARGS=()
WIFI_FW="${WIFI_FW_DIR:-}"
if [ -z "$WIFI_FW" ] && printf '%s' "$CMDLINE" | grep -q 'marblewifi=3'; then
  WIFI_FW="$OUT/wifi-full/firmware"
fi
if [ -n "$WIFI_FW" ]; then
  [ -f "$WIFI_FW/amss.bin" ] || {
    echo "missing WCN6855 firmware in $WIFI_FW; run python3 tools/fetch_wifi_firmware.py" >&2; exit 1; }
  FW_ARGS=(--wifi-fw "$WIFI_FW")
fi
# GPU microcode is local Qualcomm binary data and lives outside the repo.
# Only an opt-in marblegpu=2 image carries it; the default boot stays untouched.
GPU_ARGS=()
GPU_FW="${GPU_FW:-$HOME/Desktop/marble-ios/work/gpu-fw/gmu_gen70000.bin}"
GPU_FW_DIR="$(dirname "$GPU_FW")"
if [[ " $CMDLINE " == *" marblegpu=2 "* ]]; then
  [ -f "$GPU_FW" ] || {
    echo "missing GMU firmware: $GPU_FW (set GPU_FW=/path/to/gmu_gen70000.bin)" >&2
    exit 1; }
  GPU_ARGS=(--gpu-fw "$GPU_FW")
  # CP microcode travels in the same RAMDisk blob; both are vendor data and
  # stay outside the repository.
  for extra in a730_sqe.fw a730_zap.mbn; do
    [ -f "$GPU_FW_DIR/$extra" ] && GPU_ARGS+=(--gpu-extra "$GPU_FW_DIR/$extra")
  done
fi
# Route A: the prelink blob and its rebind table ride along only when the boot
# asks for them, so a normal image stays byte-identical.
PRE_ARGS=()
PRELINK_DIR="${PRELINK_DIR:-$OUT/prelink}"
if [[ " $CMDLINE " == *" marbleprelink=1 "* ]]; then
  [ -f "$PRELINK_DIR/prelink.bin" ] || {
    echo "missing $PRELINK_DIR/prelink.bin; run tools/prelink_build.py" >&2; exit 1; }
  PRE_ARGS=(--prelink "$PRELINK_DIR")
fi
# The speaker HAL rides in the blob when audio is enabled: the kernel rewrites
# the bundle in the HFS root before launchd starts, so the pairing of kernel and
# userspace plugin needs no host-side image edit.
AUDIO_ARGS=()
if printf '%s' "$CMDLINE" | grep -q 'marble-audio=' &&
   [ -f "$ROOT/userland/audio/out/MarbleAudio.driver/MarbleAudio" ]; then
  mkdir -p "$OUT/audio-payload"
  cp -f "$ROOT/userland/audio/out/MarbleAudio.driver/MarbleAudio" "$OUT/audio-payload/audio.bin"
  cp -f "$ROOT/userland/audio/Info.plist" "$OUT/audio-payload/audio.plist"
  # The bundle being replaced is Apple's AOP HAL; its executable is named
  # AppleAOPAudioPlugin, and the plist has to agree with the file on disk.
  plutil -replace CFBundleExecutable -string AppleAOPAudioPlugin \
    "$OUT/audio-payload/audio.plist"
  AUDIO_ARGS=(--audio "$OUT/audio-payload")
  if [ -n "${MUSIC_FILE:-}" ] && [ -f "$MUSIC_FILE" ]; then
    cp -f "$MUSIC_FILE" "$OUT/audio-payload/music.bin"
  fi
fi
RING_ARGS=()
if [ -n "${RINGTONE_FILE:-}" ] && [ -f "$RINGTONE_FILE" ]; then
  mkdir -p "$OUT/audio-payload"
  cp -f "$RINGTONE_FILE" "$OUT/audio-payload/ringtone.bin"
  RING_ARGS=(--ringtone "$OUT/audio-payload/ringtone.bin")
fi
MUSIC_ARGS=()
if [[ " $CMDLINE " != *" marbleaudioinstall=0 "* ]] && [ -f "$OUT/audio-payload/music.bin" ]; then
  MUSIC_ARGS=(--music "$OUT/audio-payload/music.bin")
fi
METAL_ARGS=()
# Select the native driver for GPU + prelink boots. Keep CPU-only boots and
# marblemetal=0 independent of cached GPU files, including the old M2V output.
if [[ " $CMDLINE " != *" marblemetal=0 "* && ( " $CMDLINE " == *" marblemetal=1 "* ||
      ( " $CMDLINE " == *" marblegpu=2 "* && " $CMDLINE " == *" marbleprelink=1 "* ) ) ]]; then
  [[ " $CMDLINE " == *" marbleprelink=1 "* ]] || { echo 'Metal requires marbleprelink=1' >&2; exit 1; }
  METAL_ARGS=(--metal "$OUT/nativemetal/payload")
fi
python3 -I "$ROOT/scripts/mkfwblob.py" "$FW_DIR" "$OUT/adsp2.fwblob" \
  ${FW_ARGS[@]+"${FW_ARGS[@]}"} ${GPU_ARGS[@]+"${GPU_ARGS[@]}"} ${PRE_ARGS[@]+"${PRE_ARGS[@]}"} ${METAL_ARGS[@]+"${METAL_ARGS[@]}"} ${AUDIO_ARGS[@]+"${AUDIO_ARGS[@]}"} ${MUSIC_ARGS[@]+"${MUSIC_ARGS[@]}"} ${RING_ARGS[@]+"${RING_ARGS[@]}"}
python3 -I "$ROOT/scripts/mkpayload.py" "$K" "$OUT/marble.adt" \
  "$OUT/marble-adsp.payload" --cmdline "$CMDLINE" \
  --ramdisk "$OUT/adsp2.fwblob" | tail -2

( cd "$ROOT/shim" && ./build_xnu.sh "$OUT/marble-adsp.payload" 2>&1 | tail -2 )

mkdir -p "$ROOT/images"
cp -f "$ROOT/shim/out-xnu/shim-xnu.img" "$ROOT/images/shim-iosroot-adsp.img"
echo "cmdline: $CMDLINE"
ls -lh "$ROOT/images/shim-iosroot-adsp.img"
