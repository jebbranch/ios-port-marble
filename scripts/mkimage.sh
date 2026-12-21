#!/bin/bash
# Build the RAM-only boot image:
#   patched XNU kernel + ADSP firmware blob -> XNU payload -> shim -> boot.img
#
#   ADSP_FW_DIR=/path/to/adsp2-segments ./scripts/mkimage.sh [--cmdline-only] [extra boot args ...]
#   marblecfg=m1 selects the 0380 board defaults. Individual flags override them.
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
BUILD_OUT="${BUILD_OUT_DIR:-$ROOT/out}"
K="${KERNEL:-$BUILD_OUT/kernel.adsp}"
FW_DIR="${ADSP_FW_DIR:-$HOME/Desktop/marble-ios/work/adsp-fw}"
SHIM_BUILD_OUT="${SHIM_BUILD_OUT_DIR:-$ROOT/shim/out-xnu}"
IMAGE_OUT="${IMAGE_OUT:-$ROOT/images/shim-iosroot-adsp.img}"

[ -f "$K" ] || { echo "missing $K; run scripts/fetch_kernel.sh first" >&2; exit 1; }
cmdline_only=0
if [ "${1:-}" = --cmdline-only ]; then
  cmdline_only=1
  shift
fi

# Legacy fixed values remain in the base so an older kernel can still be
# packaged.  When the kernel contains MARBLE FIXED1, marble_profile.py removes
# these same-value tokens; conflicting values are rejected and require rebuild.
# Two base args are deliberately NOT listed, both provable no-ops that were
# eating the 607-byte boot-args field:
#   cs_debug=0    - bsd/kern/kern_cs.c:87 initialises int cs_debug = 0
#   marblekeys=1   - xnu/patches/0060-marble-keys...:marble_keys_init() starts at
#                   int enabled = 1, so only marblekeys=0 changes anything
CMDLINE='debug=0xc serial=3 cpus=8 keepsyms=1 -noprogress rd=ufsroot0 ufsroot=userdata ufsroot_lba=0x3603600 ufsroot_blocks=5243387 ufsrw=1 rootrw=1 wdt=-1 marbleusb=2 ufslogsecs=1 marblesample=- cs_enforcement_disable=1 unentitled_ios_sim_launch=1 marbletouch=0 marble_touch=1 marblefb_noconsole=1 marbleiolog=- marbleadsp=1 gicrstride=0x40000 marblebatt=1 marbleglink=1 marblereboot=1'
# Compose before checking the byte budget. KEEPALIVE=1 removes the timed
# reset, CPUS=8 is accepted as a legacy no-op (other values require a kernel
# rebuild), QUIET=1 disables debug and the ring, and
# MARBLEIOLOG=name[,name] enables the 0049 userspace IOKit query trace.
CMDLINE=$(python3 -I "$ROOT/scripts/marble_profile.py" "$K" "$CMDLINE" "$@")
# Host wall clock at image build time; XNU sets its calendar from this.
CMDLINE="$CMDLINE marbletime=$(date +%s)"

# The boot-args field is 607 bytes: mkpayload.py puts CMDLINE at 0x48 and the
# segment table at 0x2a8, i.e. BOOT_LINE_LENGTH 608 (kernel + sysctl copy it
# with strlcpy(..., BOOT_LINE_LENGTH)).  Until now anything past byte 606 was
# sliced off in silence, which voided whole cells and corrupted one value:
# ring-ab lost marbleibatburst/marbleaudioprobe/marblebufs (so its tone ran
# uncapped at 1200 buffers instead of 30), and ring-i4's "marblebufs=30" was cut
# mid-value into "marblebufs=3" and then looked like a valid measurement.
# Budget 590 so a future append cannot land exactly on the edge.
cmdline_bytes=$(printf '%s' "$CMDLINE" | wc -c | tr -d ' ')
if [ "$cmdline_bytes" -gt 590 ]; then
  echo "::error::cmdline is $cmdline_bytes bytes; the field holds 607 and byte 590 is the budget." >&2
  echo "   tail that would be lost: ${CMDLINE:560}" >&2
  exit 1
fi
if [ "$cmdline_only" = 1 ]; then
  printf '%s\n' "$CMDLINE"
  exit 0
fi

[ -f "$FW_DIR/adsp2.mdt" ] || {
  echo "missing $FW_DIR/adsp2.mdt; run scripts/extract_adsp_fw.sh" >&2; exit 1; }

mkdir -p "$BUILD_OUT"

# The ADT needs Apple's D22AP device tree (product metadata).  It is not in
# this repo; extract it from YOUR iPhone X IPSW and point D22AP_ADT at it
# (default: research/ipsw-x/d22ap.adt).
BASE_ADT="${D22AP_ADT:-$ROOT/research/ipsw-x/d22ap.adt}"
[ -f "$BASE_ADT" ] || {
  echo "missing Apple base ADT: $BASE_ADT" >&2
  echo "set D22AP_ADT=/path/to/d22ap.adt (see scripts/mkadt.py header)" >&2
  exit 1; }
D22AP_ADT="$BASE_ADT" python3 -I "$ROOT/scripts/mkadt.py" "$BUILD_OUT/marble.adt" --highmem

FW_ARGS=()
WIFI_FW="${WIFI_FW_DIR:-}"
if [ -z "$WIFI_FW" ] && printf '%s' "$CMDLINE" | grep -q 'marblewifi=3'; then
  WIFI_FW="$BUILD_OUT/wifi-full/firmware"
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
PRELINK_DIR="${PRELINK_DIR:-$BUILD_OUT/prelink}"
if [[ " $CMDLINE " == *" marbleprelink=1 "* ]]; then
  [ -f "$PRELINK_DIR/prelink.bin" ] || {
    echo "missing $PRELINK_DIR/prelink.bin; run tools/prelink_build.py" >&2; exit 1; }
  PRE_ARGS=(--prelink "$PRELINK_DIR")
fi
# The speaker HAL rides in the blob when audio is enabled: the kernel rewrites
# the bundle in the HFS root before launchd starts, so the pairing of kernel and
# userspace plugin needs no host-side image edit.
AUDIO_ARGS=()
case "${AUDIO_PAYLOAD:-1}" in
  0|1) ;;
  *) echo "AUDIO_PAYLOAD must be 0 or 1" >&2; exit 1 ;;
esac
if [ "${AUDIO_PAYLOAD:-1}" = 1 ] &&
   printf '%s' "$CMDLINE" | grep -q 'marble-audio=' &&
   [ -f "${AUDIO_BUNDLE_DIR:-$ROOT/userland/audio/out/MarbleAudio.driver}/MarbleAudio" ]; then
  AUDIO_BUNDLE_DIR="${AUDIO_BUNDLE_DIR:-$ROOT/userland/audio/out/MarbleAudio.driver}"
  mkdir -p "$BUILD_OUT/audio-payload"
  cp -f "$AUDIO_BUNDLE_DIR/MarbleAudio" "$BUILD_OUT/audio-payload/audio.bin"
  cp -f "$AUDIO_BUNDLE_DIR/Info.plist" "$BUILD_OUT/audio-payload/audio.plist"
  # The bundle being replaced is Apple's AOP HAL; its executable is named
  # AppleAOPAudioPlugin, and the plist has to agree with the file on disk.
  plutil -replace CFBundleExecutable -string AppleAOPAudioPlugin \
    "$BUILD_OUT/audio-payload/audio.plist"
  AUDIO_ARGS=(--audio "$BUILD_OUT/audio-payload")
  if [ -n "${MUSIC_FILE:-}" ] && [ -f "$MUSIC_FILE" ]; then
    cp -f "$MUSIC_FILE" "$BUILD_OUT/audio-payload/music.bin"
  fi
elif [ "${AUDIO_PAYLOAD:-1}" = 0 ] &&
     printf '%s' "$CMDLINE" | grep -q 'marble-audio='; then
  echo "audio HAL payload omitted; relying on the installed volume copy"
elif [ -n "${AUDIO_BUNDLE_DIR:-}" ] &&
     printf '%s' "$CMDLINE" | grep -q 'marble-audio='; then
  echo "error: AUDIO_BUNDLE_DIR has no MarbleAudio executable" >&2
  exit 1
fi
RING_ARGS=()
if [ -n "${RINGTONE_FILE:-}" ] && [ -f "$RINGTONE_FILE" ]; then
  mkdir -p "$BUILD_OUT/audio-payload"
  cp -f "$RINGTONE_FILE" "$BUILD_OUT/audio-payload/ringtone.bin"
  RING_ARGS=(--ringtone "$BUILD_OUT/audio-payload/ringtone.bin")
fi
MUSIC_ARGS=()
if [[ " $CMDLINE " != *" marbleaudioinstall=0 "* ]] && [ -f "$BUILD_OUT/audio-payload/music.bin" ]; then
  MUSIC_ARGS=(--music "$BUILD_OUT/audio-payload/music.bin")
fi
METAL_ARGS=()
case "${METAL_PAYLOAD:-1}" in
  0|1) ;;
  *) echo "METAL_PAYLOAD must be 0 or 1" >&2; exit 1 ;;
esac
# Select the native driver for GPU + prelink boots. Keep CPU-only boots and
# marblemetal=0 independent of cached GPU files, including the old M2V output.
if [[ "${METAL_PAYLOAD:-1}" = 1 && " $CMDLINE " != *" marblemetal=0 "* && ( " $CMDLINE " == *" marblemetal=1 "* ||
      ( " $CMDLINE " == *" marblegpu=2 "* && " $CMDLINE " == *" marbleprelink=1 "* ) ) ]]; then
  [[ " $CMDLINE " == *" marbleprelink=1 "* ]] || { echo 'Metal requires marbleprelink=1' >&2; exit 1; }
  METAL_ARGS=(--metal "$BUILD_OUT/nativemetal/payload")
elif [[ "${METAL_PAYLOAD:-1}" = 0 && " $CMDLINE " != *" marblemetal=0 "* &&
        ( " $CMDLINE " == *" marblemetal=1 "* ||
          ( " $CMDLINE " == *" marblegpu=2 "* && " $CMDLINE " == *" marbleprelink=1 "* ) ) ]]; then
  echo "Metal installer payload omitted; relying on the installed volume copy"
fi
python3 -I "$ROOT/scripts/mkfwblob.py" "$FW_DIR" "$BUILD_OUT/adsp2.fwblob" \
  ${FW_ARGS[@]+"${FW_ARGS[@]}"} ${GPU_ARGS[@]+"${GPU_ARGS[@]}"} ${PRE_ARGS[@]+"${PRE_ARGS[@]}"} ${METAL_ARGS[@]+"${METAL_ARGS[@]}"} ${AUDIO_ARGS[@]+"${AUDIO_ARGS[@]}"} ${MUSIC_ARGS[@]+"${MUSIC_ARGS[@]}"} ${RING_ARGS[@]+"${RING_ARGS[@]}"}
python3 -I "$ROOT/scripts/mkpayload.py" "$K" "$BUILD_OUT/marble.adt" \
  "$BUILD_OUT/marble-adsp.payload" --cmdline "$CMDLINE" \
  --ramdisk "$BUILD_OUT/adsp2.fwblob" | tail -2

( cd "$ROOT/shim" && SHIM_BUILD_OUT_DIR="$SHIM_BUILD_OUT" \
  ./build_xnu.sh "$BUILD_OUT/marble-adsp.payload" 2>&1 | tail -2 )

mkdir -p "$(dirname "$IMAGE_OUT")"
cp -f "$SHIM_BUILD_OUT/shim-xnu.img" "$IMAGE_OUT"
echo "cmdline: $CMDLINE"
ls -lh "$IMAGE_OUT"
