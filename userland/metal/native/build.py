#!/usr/bin/env python3
"""Build the FoXLinne A725 driver for the 20H392 flat plugin installer."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
METAL = HERE.parent
ROOT = METAL.parents[1]
DRIVER = ROOT / 'vendor/foxlinne-nativemetal'
WORK = ROOT / 'out/nativemetal'
MESA_REV = json.loads((DRIVER / 'manifests/mesa_pin.json').read_text())['mesa_commit']
MESA = WORK / ('mesa-mirror-' + MESA_REV)
BUILD = WORK / 'mesa-ios'
IOS = ['xcrun', '--sdk', 'iphoneos']
TARGET = ['-target', 'arm64-apple-ios16.7']
WARN = ['-Wall', '-Wextra', '-Wformat=2', '-Werror']
PM4 = DRIVER / 'cpp/pm4-a740'
AIR = DRIVER / 'cpp/air-to-nir'
FRONT = DRIVER / 'objc/NativeAdrenoMetalV2'
LIBS = '''freedreno/ir3/libfreedreno_ir3.a freedreno/isa/libir3encode.a
freedreno/isa/libir3decode.a freedreno/common/libfreedreno_common.a compiler/nir/libnir.a
compiler/isaspec/libisaspec.a compiler/libcompiler.a util/libmesa_util.a
c11/impl/libmesa_util_c11.a util/libmesa_util_simd.a util/blake3/libblake3.a'''.split()


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def compile_driver(folder, *, host_air=False):
    build = WORK / 'mesa-host' if host_air else BUILD
    includes = ['-I' + str(p) for p in (DRIVER / 'schema/include', PM4 / 'include',
                PM4 / 'third_party/mesa-registers/generated', AIR / 'include')]
    mesa = ['-DNM_AIR_HAS_MESA=1', '-DHAVE_FUNC_ATTRIBUTE_PACKED=1']
    for root, dirs in [(MESA, ('include', 'src', 'src/compiler', 'src/compiler/nir',
                               'src/freedreno', 'src/freedreno/common', 'src/freedreno/ir3')),
                       (build, ('src', 'src/compiler', 'src/compiler/nir', 'src/freedreno/ir3',
                                'src/freedreno/isa'))]:
        for sub in dirs:
            mesa.extend(['-isystem', str(root / sub)])
    sources = [(PM4 / 'src' / (name + '.cpp'), []) for name in
               'ib_writer emitter sysmem_3d gmem_a740 ubwc_a740 descriptors_a740'.split()]
    sources += [(AIR / 'src' / (name + '.cpp'), mesa) for name in
                'mtlb_parser bitcode_reader air_metadata air_to_nir ir3_pipeline air_to_nir_cabi air_cache'.split()]
    sources += [(FRONT / 'NativeAdrenoMetalV2.mm', ['-fobjc-arc', '-Wno-deprecated-declarations',
                                                    '-include', HERE / 'MarbleSDK.h']),
                (HERE / 'MarbleIOKit.c', [])]
    if host_air:
        sources = [s for s in sources if s[0].parent == AIR / 'src']

    def compile_one(item):
        source, flags = item
        obj = folder / (source.stem + '.o')
        compiler = ['clang', '-std=c11'] if source.suffix == '.c' else [
            'clang++', '-std=c++20', '-Wno-missing-field-initializers', *includes]
        command = ['xcrun', '--sdk', 'macosx', *compiler] if host_air else [*IOS, *compiler, *TARGET]
        run(*command, *WARN, '-O2', '-DNDEBUG', '-fstack-protector-strong',
            *flags, '-c', source, '-o', obj)
        return obj

    with ThreadPoolExecutor(max_workers=int(os.getenv('NM_JOBS', '6'))) as pool:
        return list(pool.map(compile_one, sources))


def build_bundle(folder):
    env = dict(os.environ, IPHONEOS_DEPLOYMENT_TARGET='16.7', CARGO_TARGET_DIR=str(WORK / 'cargo'))
    env['PATH'] = str(WORK / 'rust/bin') + os.pathsep + env['PATH']
    run('cargo', 'build', '--release', '--offline', '--locked', '--target', 'aarch64-apple-ios',
        '-p', 'native-metal-v2-ffi', '--features', 'marble-ios16', cwd=DRIVER, env=env)
    rust = WORK / 'cargo/aarch64-apple-ios/release/libnative_metal_v2_ffi.a'
    objects = compile_driver(folder)
    bundle = folder / 'NativeAdrenoMetal.bundle'
    bundle.mkdir()
    binary = bundle / 'NativeAdrenoMetal'
    shutil.copyfile(METAL / 'Info.plist', bundle / 'Info.plist')
    run(*IOS, 'clang++', *TARGET, '-bundle', '-Wl,-dead_strip', *objects, rust,
        *(BUILD / 'src' / name for name in LIBS), '-lz', '-framework', 'Foundation',
        '-framework', 'Metal', '-framework', 'IOKit', '-framework', 'IOSurface',
        '-framework', 'CoreFoundation', '-o', binary)
    run('codesign', '--force', '--sign', '-', bundle)
    run('codesign', '--verify', '--strict', bundle)
    run('otool', '-L', binary)
    return bundle


def stage_payload(folder, bundle):
    # A separate directory keeps old bridge caches and optional dylibs out of the RAMDisk.
    stage = folder / 'payload'
    stage.mkdir()
    plugin = stage / 'metal.bin'
    probe = stage / 'metalprobe.bin'
    shim = stage / 'shim.bin'
    shutil.copy2(bundle / 'NativeAdrenoMetal', plugin)
    shutil.copy2(bundle / 'Info.plist', stage / 'metal.plist')
    # 0370 installs just the Mach-O and plist, without _CodeSignature/CodeResources.
    # Sign this flat executable independently from the complete development bundle.
    run('codesign', '--force', '--sign', '-', '--identifier', 'com.marble.NativeAdrenoMetal', plugin)
    cc = [*IOS, 'clang', *TARGET, '-O2', *WARN]
    run(*cc, '-fobjc-arc', METAL / 'metalprobe.m', '-framework', 'Metal',
        '-framework', 'Foundation', '-framework', 'IOKit', '-o', probe)
    run('codesign', '--force', '--sign', '-', '--identifier', 'marblemetalprobe', probe)
    run(*cc, '-DMARBLE_METAL_PROBE_ONLY=1',
        ROOT / 'vendor/foxlinne-wifi/Ath12kWifi/userspace/nw_station_shim.c', '-o', shim)
    run('codesign', '--force', '--sign', '-', '--identifier', 'com.apple.launchd_cache_loader', shim)
    for binary in (plugin, probe, shim):
        run('codesign', '--verify', '--strict', binary)
        run('file', binary)
    symbols = subprocess.check_output(['nm', '-gU', plugin], text=True)
    required = ('_OBJC_CLASS_$_NativeAdrenoMetalDevice', '_OBJC_CLASS_$_NMV2CommandQueue',
                '_nm_air_compile', '_nm_v2_device_create', '_nm_v2_batch_blit_fill_buffer',
                '_nm_ios_IOConnectCallStructMethod')
    exports = {s.split()[-1] for s in symbols.splitlines() if s.strip()}
    if not exports.issuperset(required) or any(s.startswith('_nmb_') for s in exports):
        raise SystemExit('invalid NativeMetal exports')
    for binary in (plugin, probe):
        data = binary.read_bytes()
        if any(s in data for s in (b'libvulkan', b'MarbleMetalPluginLoader', b'marble-bridge.txt')):
            raise SystemExit(f'legacy driver in {binary.name}')
    payload = WORK / 'payload'
    payload.mkdir(exist_ok=True)
    files = sorted(stage.iterdir())
    manifest = ''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in files)
    for path in files:
        path.replace(payload / path.name)
    (stage / 'SHA256SUMS').write_text(manifest)
    (stage / 'SHA256SUMS').replace(payload / 'SHA256SUMS')
    print(f'NativeMetal payload: {payload}\n{manifest}')


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    run('bash', HERE / 'build_mesa.sh')
    with tempfile.TemporaryDirectory(prefix='link-', dir=WORK) as tmp:
        bundle = build_bundle(Path(tmp))
        stage_payload(Path(tmp), bundle)
        shutil.copytree(bundle, WORK / bundle.name, dirs_exist_ok=True)


if __name__ == '__main__':
    main()
