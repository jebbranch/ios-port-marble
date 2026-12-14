#!/usr/bin/env python3
"""Check the actual boot image against a pinned kernel and its matching prelink."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import mkpayload
from mkfwblob import METAL_FILES, collect

KERNELS = {
    '0370': '8e2fca908c445b8ec49a7ea842143d870d5d6c7927d65fcd9d1ec84eac9a2820',
    '0371': '87f062ce36e3fd7d04eb2057f828a339770b10a799d10974e0f62ea2a032ecd9',
}
RAW_0371 = '46f4d67a81217c62be6a504950c23b0a2f2a19a741026b2cf2453df0cefd8ac7'
# Verified against E entry by entry. Only the rebased prelink.rel differs.
FB_DISK_0371 = '7637a96977b09b3c58b2eddb60df3e01b80abbe6b099ebd46acd6b96d60fc9ca'
FB_MARKERS = (
    b'MARBLE FB SYNC1: pid=%d id=%u div=%u held=%u f=%u/%u k=%u p=%u us=%u/%u/%u B=%u ok=%u defer=%u drop=%u bad=%u late=%u',
    b'MARBLE FB COST1: ok=%u avg_us=%u max_us=%u over16=%u gap50=%u retry=%u',
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def boot_header(image):
    assert image[:8] == b'ANDROID!' and struct.unpack_from('<I', image, 40)[0] == 4
    bases = [m.start() for m in re.finditer(b'MARBLEXN\x01\x00\x00\x00', image)]
    assert len(bases) == 1
    base = bases[0]
    line = image[base + 0x48:base + 0x2a8].split(b'\0', 1)[0].decode('ascii')
    return base, line


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('image', type=Path)
    ap.add_argument('marbletime')
    ap.add_argument('--keepalive', action='store_true',
                    help='require an interactive image without the timed reset argument')
    ap.add_argument('--fb-hz', type=int, choices=(10, 15, 20, 30, 60),
                    help='require this explicit marblefb_hz value (default requires no override)')
    ap.add_argument('--kernel', choices=KERNELS, default='0370')
    ap.add_argument('--base', type=Path, default=ROOT / 'out/audio2-s16-0370-20261213')
    args = ap.parse_args()
    if not __debug__:
        ap.error('requires assertions')
    image = args.image.read_bytes()
    base, line = boot_header(image)
    assert re.fullmatch(r'[1-9][0-9]{9}', args.marbletime)
    words = line.split()
    assert len(line) <= 590 and len({s.split('=')[0] for s in words}) == len(words)
    required = ('cpus=8 marbleprelink=1 marblegpu=2 marblegpudelay=2000 marblemetal=1 '
                'sweetwpa=0 marbleaudioinstall=0 marbleglink=0 marbleamp=0 marblei2c=0 '
                'marbleadsp=1 marbleadspdelay=90000 marblebufs=30 '
                'marblebringup=0 marblelisten=0 marblebatt=0 marbletime=' + args.marbletime)
    for word in required.split():
        assert word in words, word
    reset_args = [word for word in words if word.partition('=')[0] == 'marblereboot']
    assert reset_args == ([] if args.keepalive else ['marblereboot=1']), 'unexpected reset mode'
    fb_args = [word for word in words if word.partition('=')[0] == 'marblefb_hz']
    expected_fb = [] if args.fb_hz is None else [f'marblefb_hz={args.fb_hz}']
    assert fb_args == expected_fb, 'unexpected framebuffer cadence'
    assert not any(s.startswith(('marble-audio=', 'marblewifi=', 'marblegmuboot=')) for s in words)
    baseline = json.loads((args.base / 'verification.json').read_text())
    kernel = bytearray((args.base / 'kernel.adsp').read_bytes())
    assert sha(kernel) == baseline['kernel_sha256'] == KERNELS[args.kernel], 'wrong kernel'
    if args.kernel == '0371':
        assert baseline['raw_kernel_sha256'] == RAW_0371
        assert baseline['cmdline'] == line and baseline['image_sha256'] == sha(image)
        assert baseline['marbletime'] == args.marbletime
    for marker in FB_MARKERS:
        expected_count = int(args.kernel == '0371')
        assert kernel.count(marker + b'\n\0') == image.count(marker) == expected_count, marker
    assert b'marblefb_hz\0' in kernel
    assert bytes.fromhex('28e21bd5') not in kernel
    macho = mkpayload.parse_macho(kernel)
    mkpayload.apply_chained_fixups(kernel, macho)
    segs = [s for s in macho['segs'] if s['vmsize']]
    count, = struct.unpack_from('<I', image, base + 12)
    assert count == len(segs) + 1 == 11
    entries = [struct.unpack_from('<4Q', image, base + 0x2a8 + 32*i) for i in range(count)]
    for seg, (va, vs, off, size) in zip(segs, entries):
        assert (va, vs, size) == (seg['vmaddr'], seg['vmsize'], seg['filesize'])
        start = seg['fileoff']
        assert image[base+off:base+off+size] == kernel[start:start+size], seg['name']
    _, _, off, length = entries[-1]
    assert base + off + length <= len(image)
    disk = memoryview(image)[base+off:base+off+length]
    if args.kernel == '0371':
        assert sha(disk) == FB_DISK_0371, 'unexpected framebuffer test RAMDisk'
    magic, version, n, table, _ = struct.unpack_from('<8sIIII', disk)
    assert len(disk) == length and (magic, version, table, n) == (b'MARBLEFW', 1, 24, 37)
    files = {}
    for i in range(n):
        key, start, size = struct.unpack_from('<32sII', disk, table + i*40)
        name = key.rstrip(b'\0').decode('ascii')
        assert name not in files and start >= table + 40*n and start + size <= length and start % 4 == 0
        files[name] = disk[start:start+size]
    native = ROOT / 'out/nativemetal/payload'
    expected = [Path(p) for p in collect(ROOT.parent / 'adsp-fw', 'adsp2')]
    expected.extend(ROOT.parent / 'gpu-fw' / n for n in ('gmu_gen70000.bin', 'a730_sqe.fw', 'a730_zap.mbn'))
    expected.extend(native / n for n in METAL_FILES)
    expected.extend(args.base / 'prelink' / n for n in ('prelink.bin', 'prelink.rel', 'prelink.plist'))
    assert set(files) == {p.name for p in expected}, set(files) ^ {p.name for p in expected}
    for p in expected:
        assert sha(files[p.name]) == sha(p.read_bytes()), p.name
    assert set(baseline['prelink_sha256']) == {'prelink.bin', 'prelink.rel', 'prelink.plist'}
    for name, digest in baseline['prelink_sha256'].items():
        assert sha(files[name]) == digest, name
    for name in ('metal.bin', 'metalprobe.bin', 'shim.bin'):
        subprocess.run(['codesign', '--verify', '--strict', native / name], check=True)
    if args.keepalive:
        for marker in (b'MARBLE NMV2 XR: pid=%d attachment=%lu mtl=%lu storage=%u fs=%.72s',
                       b'MARBLE NMV2 AIR: pid=%d fn=%s chip=%#x ir3=%zu fc=%u samplers=%u/%u',
                       b'MARBLE NMV2 DRAW: pid=%d n=%u fence=%llu retired=%d wrc=%d completed=%d draws=%u rp=%ux%u presents=%lu'):
            assert bytes(files['metal.bin']).count(marker + b'\n\0') == 1, marker
    for marker in (b'MARBLE METAL: plugin staged binary=%d plist=%d probe=%d shim=%d bytes=%u/%u/%u/%u',
                   b'MARBLE GPU: hook marblegpu=%u delay=%u ms', b'MarbleGPU: native Metal initialization result=%d',
                   b'MARBLE ABI: method=%u in=%zu/%zu out=%zu/%zu', b'MARBLE GPU: PSCI SYSTEM_RESET',
                   b'MARBLE NMV2: pid=%d method=%u in=%zu rc=%#x out=%zu chip=%#x fence=%llu',
                   b'MARBLE SHIM: native Metal probe only', b'marblemetalprobe: native-v2 result=%d'):
        assert image.count(marker) == 1, marker
    assert b'marble_compute' not in bytes(files['metalprobe.bin'])
    assert b'libvulkan' not in bytes(files['metal.bin']) and b'sweetwpa' not in bytes(files['shim.bin'])
    print(json.dumps(dict(image=args.image.name, sha256=sha(image), keepalive=args.keepalive,
                          kernel=args.kernel, fb_flush_ticks=60 // (args.fb_hz or 10), ramdisk_sha256=sha(disk),
                          cmdline=line, cmdline_bytes=len(line),
                          segments=len(segs), entries=n, payload={k: sha(files[k]) for k in METAL_FILES}), indent=2))


if __name__ == '__main__':
    main()
