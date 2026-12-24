#!/usr/bin/env bash
# Build only the new prepared source. No device access and no publishing.
set -euo pipefail
build_dir=${1:?usage: build_local.sh /absolute/0407-local-build-directory}
[[ $build_dir = /* && -d $build_dir/dxb/xnu/.git ]]
dxb=$build_dir/dxb
src=$dxb/xnu
kdk=/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/kdk-13.5/KDK_13.5_22G74.kdk/KDK.pkg/Payload
test -d "$kdk/System/Library/KernelSupport"
test -x "$dxb/fakeroot/usr/local/bin/ctfmerge"
unset CODEBUDDY_SAFE_DELETE_BULK_STATE_DIR CODEBUDDY_SAFE_DELETE_BULK_GUARD CODEBUDDY_SAFE_DELETE_REPORT_PATH
unset MARBLE_WIFI_EMBEDDED
python3_bin=$(command -v python3)
[[ -n $python3_bin ]]
python_compat_dir=$build_dir/tool-bin
mkdir -p "$python_compat_dir"
ln -sf "$python3_bin" "$python_compat_dir/python"
export PATH="$python_compat_dir:/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin:/Applications/Xcode.app/Contents/Developer/usr/bin:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"
export KERNEL_BUILD_DATE="$(TZ=UTC git -C "$src" log -1 --format=%cd --date=format-local:'%a %b %e %T %Z %Y')"
export KERNEL_BUILD_OBJROOT="$(git -C "$src" rev-parse --short HEAD)"
cd "$src"
make install -j8 SDKROOT=macosx TARGET_CONFIGS='DEVELOPMENT ARM64 MARBLE' \
  CONCISE=0 LOGCOLORS=n BUILD_WERROR=0 BUILD_LTO=0 MARBLE_XNU_IOS_TARGET=1 \
  SRCROOT="$src" OBJROOT="$dxb/build/xnu.obj" SYMROOT="$dxb/build/xnu.sym" \
  DSTROOT="$dxb/fakeroot" FAKEROOT_DIR="$dxb/fakeroot" KDKROOT="$kdk" \
  CTFCONVERT="$dxb/fakeroot/usr/local/bin/ctfconvert" \
  CTFMERGE="$dxb/fakeroot/usr/local/bin/ctfmerge" \
  CTFDUMP="$dxb/fakeroot/usr/local/bin/ctfdump" \
  MEMORY_SIZE="$(/usr/sbin/sysctl -n hw.memsize)" \
  SYSCTL_HW_PHYSICALCPU="$(/usr/sbin/sysctl -n hw.physicalcpu)" \
  SYSCTL_HW_LOGICALCPU="$(/usr/sbin/sysctl -n hw.logicalcpu)" KERNEL_BUILDS_IN_PARALLEL=1 \
  > "$build_dir/build.log" 2>&1
cp "$dxb/fakeroot/System/Library/Kernels/kernel.development.marble" "$build_dir/kernel.development.marble"
shasum -a 256 "$build_dir/kernel.development.marble"
