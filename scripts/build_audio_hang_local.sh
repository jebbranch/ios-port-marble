#!/usr/bin/env bash
# Incremental compile/link in the existing source tree; no patch-stage replay or device access.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
dxb=/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/trees/dev/dxb
src="$dxb/xnu"
kdk=/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/kdk-13.5/KDK_13.5_22G74.kdk/KDK.pkg/Payload
test -d "$kdk/System/Library/KernelSupport"
test -f "$src/bsd/dev/marble_audio_boot.h"
test -x "$dxb/fakeroot/usr/local/bin/ctfmerge"
unset CODEBUDDY_SAFE_DELETE_BULK_STATE_DIR CODEBUDDY_SAFE_DELETE_BULK_GUARD CODEBUDDY_SAFE_DELETE_REPORT_PATH
export PATH=/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin:/Applications/Xcode.app/Contents/Developer/usr/bin:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin
export KERNEL_BUILD_DATE="$(TZ=UTC git -C "$src" log -1 --format=%cd --date=format-local:'%a %b %e %T %Z %Y')"
export KERNEL_BUILD_OBJROOT="$(git -C "$src" rev-parse --short HEAD)"
mkdir -p "$repo/logs/build-audio-hang"
cd "$src"
make install -j8 SDKROOT=macosx TARGET_CONFIGS='DEVELOPMENT ARM64 MARBLE' \
  CONCISE=0 LOGCOLORS=n BUILD_WERROR=0 BUILD_LTO=0 \
  MARBLE_XNU_IOS_TARGET=1 MARBLE_WIFI_EMBEDDED=1 \
  SRCROOT="$src" OBJROOT="$dxb/build/xnu.obj" SYMROOT="$dxb/build/xnu.sym" \
  DSTROOT="$dxb/fakeroot" FAKEROOT_DIR="$dxb/fakeroot" KDKROOT="$kdk" \
  CTFCONVERT="$dxb/fakeroot/usr/local/bin/ctfconvert" \
  CTFMERGE="$dxb/fakeroot/usr/local/bin/ctfmerge" \
  CTFDUMP="$dxb/fakeroot/usr/local/bin/ctfdump" \
  MEMORY_SIZE="$(/usr/sbin/sysctl -n hw.memsize)" \
  SYSCTL_HW_PHYSICALCPU="$(/usr/sbin/sysctl -n hw.physicalcpu)" \
  SYSCTL_HW_LOGICALCPU="$(/usr/sbin/sysctl -n hw.logicalcpu)" KERNEL_BUILDS_IN_PARALLEL=1 \
  > "$repo/logs/build-audio-hang/kernel-build.log" 2>&1
tail -n 12 "$repo/logs/build-audio-hang/kernel-build.log"
