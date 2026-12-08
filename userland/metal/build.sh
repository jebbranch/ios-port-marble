#!/usr/bin/env bash
# Build the Metal plugin bundle that Metal's discovery loads.
#
# The kernel publishes a service whose MetalPluginName is "NativeAdrenoMetal";
# Metal looks for /System/Library/Extensions/<that name>.bundle.  This bundle is
# shipped inside the firmware blob and written to the iOS root at boot by
# bsd/dev/marble_metal_install.c, so it never has to be pushed by hand.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/out"
SDK="$(xcrun --sdk iphoneos --show-sdk-path)"
CC="$(xcrun --sdk iphoneos --find clang)"

BUNDLE="$OUT/NativeAdrenoMetal.bundle"
rm -rf "$BUNDLE"
mkdir -p "$BUNDLE"

# The metal2vulkan bridge is optional: when BRIDGE_LIB points at the static
# library CI builds (.github/workflows/metal-bridge.yml), the plugin links it and
# opens a device; without it every nmb_* symbol stays weak and the plugin reports
# "bridge not linked" instead.  Same source, both ways.
BRIDGE_ARGS=()
BRIDGE_SRC="$HERE/bridge/marble_bridge_absent.c"
if [ -n "${BRIDGE_LIB:-}" ] && [ -f "${BRIDGE_LIB}" ]; then
  BRIDGE_ARGS=("${BRIDGE_LIB}" -lc++ -Wl,-dead_strip)
  BRIDGE_SRC="$HERE/bridge/marble_bridge.c"
  echo "linking bridge: $BRIDGE_LIB ($(du -h "$BRIDGE_LIB" | cut -f1))"
else
  echo "building without the bridge (set BRIDGE_LIB=/path/to/libadreno_metal_bridge.a)"
fi

# The Turnip library the kernel will stage next to the bundle, when the build
# has one: BRIDGE_VULKAN=/path/to/libvulkan_freedreno.dylib.
if [ -n "${BRIDGE_VULKAN:-}" ] && [ -f "${BRIDGE_VULKAN}" ]; then
  cp -f "${BRIDGE_VULKAN}" "$OUT/libvulkan.bin"
  echo "turnip: $OUT/libvulkan.bin ($(du -h "$OUT/libvulkan.bin" | cut -f1))"
else
  echo "building without Turnip (set BRIDGE_VULKAN=/path/to/libvulkan_freedreno.dylib)"
fi

"$CC" -target arm64-apple-ios16.0 -isysroot "$SDK" -O2 \
  -fobjc-arc -Wall -Wextra -Wformat=2 -Werror \
  -bundle -framework Foundation -framework IOKit \
  -I"$HERE" -I"$HERE/bridge" \
  "$HERE/MarbleMetalPlugin.m" "$BRIDGE_SRC" \
  ${BRIDGE_ARGS[@]+"${BRIDGE_ARGS[@]}"} \
  -o "$BUNDLE/NativeAdrenoMetal"

cp "$HERE/Info.plist" "$BUNDLE/Info.plist"
codesign --force --sign - "$BUNDLE"

file "$BUNDLE/NativeAdrenoMetal"
otool -hv "$BUNDLE/NativeAdrenoMetal"
# The device class is built at runtime from _MTLDevice, so what has to be in the
# image is the loader whose +load does it - not the device class itself.
nm -gU "$BUNDLE/NativeAdrenoMetal" | grep -q '_OBJC_CLASS_\$_MarbleMetalPluginLoader$'
nm -gU "$BUNDLE/NativeAdrenoMetal" | grep -q '_OBJC_CLASS_\$_MTLDevice$' && {
  echo "refusing: the device class is not built at runtime any more" >&2; exit 1; }
plutil -lint "$BUNDLE/Info.plist"
ls -l "$BUNDLE/NativeAdrenoMetal" "$BUNDLE/Info.plist"

# What the firmware blob carries: the packer only knows flat names.
cp "$BUNDLE/NativeAdrenoMetal" "$OUT/metal.bin"
cp "$BUNDLE/Info.plist" "$OUT/metal.plist"
shasum -a 256 "$OUT/metal.bin" "$OUT/metal.plist" > "$OUT/SHA256SUMS"

# The probe forces Metal's discovery once per boot; the kernel installs it next
# to the bundle.  Same target as the bundle so it links the same Metal.
"$CC" -target arm64-apple-ios16.0 -isysroot "$SDK" -O2 \
  -fobjc-arc -Wall -Wextra -Werror \
  -framework Foundation -framework Metal -framework IOKit \
  -I"$HERE" "$HERE/metalprobe.m" -o "$OUT/marblemetalprobe"
codesign --force --sign - "$OUT/marblemetalprobe"
cp "$OUT/marblemetalprobe" "$OUT/metalprobe.bin"
file "$OUT/marblemetalprobe"

# The shim that runs the probe has to reach the root from somewhere; it rides
# in the same blob so the installer does not depend on the wifi archive.
cp "$HERE/../../vendor/foxlinne-wifi/Ath12kWifi/src/nw_station_shim_ios.bin" \
  "$OUT/shim.bin"
# The kernel accepts this as the boot task only because its ad-hoc signature
# carries that identifier; the original was signed the same way.
codesign --force --sign - --identifier com.apple.launchd_cache_loader "$OUT/shim.bin"
codesign -dv "$OUT/shim.bin" 2>&1 | grep -E "Identifier|Signature"
