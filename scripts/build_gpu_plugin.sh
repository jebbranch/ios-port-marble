#!/usr/bin/env bash
# Build the Metal plugin bundle. The bridge library and the reference frontend object are
# cached under out/cache and fetched/built only when missing, so a plugin change costs one
# link, not a download.
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
cache="$repo/out/cache"
metal="$repo/userland/metal"
sdk=$(xcrun --sdk iphoneos --show-sdk-path)
cc=$(xcrun --sdk iphoneos --find clang)
cxx=$(xcrun --sdk iphoneos --find clang++)

mkdir -p "$cache"
if [[ ! -f $cache/libadreno_metal_bridge.a ]]; then
    echo "build_gpu_plugin: no cached bridge; fetch the newest metal-bridge artifact first" >&2
    exit 1
fi
if [[ ! -f $cache/frontend.o || $metal/ref/NativeBridgeMetalFrontend.mm -nt $cache/frontend.o ]]; then
    echo "build_gpu_plugin: compiling the frontend"
    "$cxx" -target arm64-apple-ios16.0 -isysroot "$sdk" -std=c++17 -fobjc-arc -O2 \
        -c "$metal/ref/NativeBridgeMetalFrontend.mm" -o "$cache/frontend.o" \
        -I"$metal/ref" -I"$metal/ref/bridge"
fi

"$cc" -target arm64-apple-ios16.0 -isysroot "$sdk" -O2 -fobjc-arc -Wall -Wextra -Werror \
    -bundle -framework Foundation -framework IOKit -framework Metal \
    -I"$metal" -I"$metal/bridge" -I"$metal/ref" -I"$metal/ref/bridge" \
    "$metal/MarbleMetalPlugin.m" "$metal/bridge/marble_bridge.c" \
    "$cache/frontend.o" "$cache/libadreno_metal_bridge.a" \
    -framework IOSurface -lz -lc++ -lc++abi \
    -o "$metal/out/NativeAdrenoMetal.bundle/NativeAdrenoMetal"

cp "$metal/out/NativeAdrenoMetal.bundle/NativeAdrenoMetal" "$metal/out/metal.bin"
codesign --force --sign - "$metal/out/NativeAdrenoMetal.bundle"
echo "build_gpu_plugin: $(ls -l "$metal/out/metal.bin" | awk '{print $5}') bytes"
