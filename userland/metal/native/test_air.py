#!/usr/bin/env python3
"""Compile iOS 16.7 Metal shaders to FD725 instructions without a device."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import AIR, HERE, IOS, LIBS, WARN, WORK, compile_driver, run


def main():
    run('bash', HERE / 'build_mesa.sh', 'host')
    with TemporaryDirectory(dir=WORK, prefix='smoke-') as tmp:
        folder = Path(tmp)
        obj = folder / 'smoke.air'
        lib = folder / 'smoke.metallib'
        run(*IOS, 'metal', '-std=metal3.0', '-mios-version-min=16.7', '-c', HERE / 'smoke.metal', '-o', obj)
        run(*IOS, 'metallib', obj, '-o', lib)
        flags = ['xcrun', '--sdk', 'macosx', 'clang++', '-std=c++20', *WARN, '-I', AIR / 'include']
        run(*flags, '-fsyntax-only', HERE / 'air_smoke.cpp')
        objects = compile_driver(folder, host_air=True)
        run(*flags, HERE / 'air_smoke.cpp', *objects, *(WORK / 'mesa-host/src' / n for n in LIBS),
            '-lz', '-o', folder / 'smoke')
        run(folder / 'smoke', lib)


if __name__ == '__main__':
    main()
