#!/usr/bin/env bash
# Compiler only. No Vulkan ICD, Gallium, libLLVM, or SDK from the host Mac.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
root=$(cd "$here/../../.." && pwd -P)
out="$root/out/nativemetal"
rev=85fda3b36405bcaea8bffc64aa4f2651dc90770d
sha=44457ab703f3141ca699095f2f4e0c6e4259f86b005d2ade0b41b14b8e751b0f
src="$out/mesa-mirror-$rev"
case "${1:-ios}" in
    ios) build="$out/mesa-ios"; cross=(--cross-file "$here/ios16.cross") ;;
    host) build="$out/mesa-host"; cross=() ;;
    *) echo 'expected ios or host' >&2; exit 1 ;;
esac
export LC_ALL=C
export PATH="$out/venv/bin:$PATH"
mkdir -p "$out"
if [[ ! -f "$out/mesa.tar.gz" ]]; then
    curl -fLSs --retry 2 "https://codeload.github.com/chaotic-cx/mesa-mirror/tar.gz/$rev" \
        -o "$out/mesa.tar.gz.part"
    printf '%s  %s\n' "$sha" "$out/mesa.tar.gz.part" | shasum -a 256 -c -
    mv "$out/mesa.tar.gz.part" "$out/mesa.tar.gz"
fi
printf '%s  %s\n' "$sha" "$out/mesa.tar.gz" | shasum -a 256 -c -
if [[ ! -d "$src" ]]; then
    tar -xzf "$out/mesa.tar.gz" -C "$out"
fi
if ! grep -q 'NativeMetal needs full NIR' "$src/meson.build"; then
    patch -d "$src" -p1 -i "$here/mesa-compiler.patch"
fi
if ! bison --version | grep -E 'GNU Bison.* (3\.[89]|[4-9]\.)'; then
    echo 'IR3 needs GNU Bison 3.8 or later on PATH (e.g. bison-bin in the venv).' >&2
    exit 1
fi
setup=()
if [[ -f "$build/build.ninja" ]]; then setup=(--reconfigure); fi
meson setup ${setup[@]+"${setup[@]}"} "$build" "$src" ${cross[@]+"${cross[@]}"} \
    --wrap-mode=nofallback -Dgallium-drivers= -Dvulkan-drivers= -Dtools=freedreno \
    -Dplatforms= -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dopengl=false \
    -Dgles1=disabled -Dgles2=disabled -Dllvm=disabled -Dshared-glapi=disabled \
    -Dxmlconfig=disabled -Dshader-cache=disabled -Dbuild-tests=false -Dvideo-codecs= \
    -Dvulkan-layers= -Dlibunwind=disabled -Dlmsensors=disabled -Dvalgrind=disabled \
    -Dexpat=disabled -Dzstd=disabled -Dbuildtype=release -Db_ndebug=true
if grep -q 'libnir.a.p/nir_stub.c.o' "$build/build.ninja"; then
    echo 'Mesa selected the header-only NIR stub' >&2
    exit 1
fi
ninja -C "$build" -j "${NM_JOBS:-6}" \
    src/freedreno/ir3/libfreedreno_ir3.a src/freedreno/isa/libir3encode.a \
    src/freedreno/isa/libir3decode.a src/freedreno/common/libfreedreno_common.a \
    src/compiler/nir/libnir.a src/compiler/isaspec/libisaspec.a src/compiler/libcompiler.a \
    src/util/libmesa_util.a src/c11/impl/libmesa_util_c11.a src/util/libmesa_util_simd.a \
    src/util/blake3/libblake3.a
