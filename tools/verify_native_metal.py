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
sys.path.insert(0, str(ROOT / 'tools'))
import mkpayload
from mkfwblob import METAL_FILES, collect
from marble_profile import CFG1, M1, check_m1, key
from read_lockdown_diag import LD1_MARKERS

KERNELS = {
    '0370': '8e2fca908c445b8ec49a7ea842143d870d5d6c7927d65fcd9d1ec84eac9a2820',
    '0371': '87f062ce36e3fd7d04eb2057f828a339770b10a799d10974e0f62ea2a032ecd9',
    '0372': 'ef097e123b14873c30c57bfa0454c651f4c199584303cc7a183b9116c0ac1b34',
    '0373': 'fd111fc58904fc911b511ecca46483f09133a1abd998b353603cdbad8b36bab9',
    '0374': '99e44df4e86d786461d49cc621d14563a2fb5b49fadb8e0833027f4f9a967c1d',
    '0377': 'a759b5762f782d1889ed5f3356e62afcfa6b2611467948c13a2553e36209c9d5',
    '0378': '59292a42cc66b190cc0f151f64aff28042fcd8fae9be932d0e8be15132609d19',
    '0379': 'd26d0dca9a83bbd1d700ac4b7fae0e39fed964e18ebd40805d84e9ef3e8c4da2',
    '0380': 'b8a430cb7485b7b1cab92b809e7fbf50b672f8223f7c306d55dfd4cca7fa4af7',
    '0381': '0d6b01fc4ad3bed4b3c6940f09a6ab95ac9e22953a34a1bdfa052be6fbadfc32',
    '0382': 'fecb03884a74502df281a7b0cf493df2f443558ed25646b62b4dd0000ec869b1',
}
RAW_KERNELS = {
    '0371': '46f4d67a81217c62be6a504950c23b0a2f2a19a741026b2cf2453df0cefd8ac7',
    '0372': 'aa9403a140f91921d1146f51b98d3f27e78874c9956e94922677656fea05300d',
    '0373': 'bb001dcd84ecbecfcfe348eccc78aaef99100816fc8b71b84a3e8ee1881060ce',
    '0374': '588fa0914b5e729079bdb8d47baec3fc2b4d4d51254c905bbc3ec00ed2cc5ca8',
    '0377': '69827c1728df4651aa2d03489221e31be42fb57364666f1f3c83f6a9686aaa42',
    '0378': 'fd1549f3e11d1b66e3d8d7354a76b07b5fc72bab45238f969e8dc04d88798ccd',
    '0379': '7e21cad7762437171475f92cfd243b50c55f90380d6a68e4e20fd591df8bd34e',
    '0380': '5ffe2ebfb72a0d252e90929000ee953fb46df46cc793315bfae221edef4f47b9',
    '0381': '8f9ecda63f94b19c778d48674a77a14f3eada65c68949a23e3de37af0d41c5ed',
    '0382': '5f4decfdad8edf1fb1b59d338bf306a67696b68cbd35c96c7ea71f42a91e26cc',
}
# Keep E's payload. Only prelink.rel is rebased for each kernel.
FB_DISKS = {
    '0371': '7637a96977b09b3c58b2eddb60df3e01b80abbe6b099ebd46acd6b96d60fc9ca',
    '0372': '5aca4be053a81cc152b1d93821696d7a5cabb2265abffdaa39fd109b6a5b1246',
    '0373': '527245f1032a5e7af9eb7eec49670e4bee5a001312b7abc36941e3996b66a195',
    '0374': '313b3b53f56143640f307d479d8eec780d4b8246816589a2c28a1561502ff309',
    '0377': '5d25036b9be0a9e9902ece4288e412f7e7c6dd0b317f7998d1406433028c6dc1',
    '0378': '85bd63634787d488143ff941670a77c37a5fb74195b6ea008be3c272bcc5b2e5',
    '0379': '174a5d30618ba825f72696c21f2298067faafe89379b4b373dd6509bb3219908',
    '0380': 'c227a20882808a5d5173431fd1aadaba2cfc83d1886c3767e4f4889d06a0cbed',
    '0381': '4944a0c357a0f64d5a9f75d6ae0ffcf5f925691d08621ee3df6e96a706db0d3c',
    '0382': 'dcec0edbb0fbf0aab26322fdb257586a1ed8a0b872de626c3af9d2c5f42e642c',
}
# Literal framebuffer test command line, excluding the final space and marbletime argument.
FB_ARGS_SHA256 = {
    30: '4f9e4014f5339cc6bc3146f8577717f49481ac231543c5952076c60b630afd57',
    60: '8918be7b538669a6629616fb03f0b5e2ca6397a365d8d90c0e26c55846d02610',
    120: '19f7da4e1bd49fe0ae5b8b564c1f1bba7e2d0f600207c8fa3af7f3fdadaa3855',
}
FB_MARKERS = (
    b'MARBLE FB SYNC1: pid=%d id=%u div=%u held=%u f=%u/%u k=%u p=%u us=%u/%u/%u B=%u ok=%u defer=%u drop=%u bad=%u late=%u',
    b'MARBLE FB COST1: ok=%u avg_us=%u max_us=%u over16=%u gap50=%u retry=%u',
)
IB_MARKERS = (
    b'MARBLE GPU IB1: n=%u scan=%u buffers=%u first=%llu',
    b'MARBLE GPU LOCK1: pid=%d m=%u n=%u scan=%u total_us=%u wait_us=%u held_us=%u slow=%u rc=%#x',
    b'MARBLE FB RATE1: us=%u copies=%u bad=%u busy=%u drop=%u gap50=%u maxgap_us=%u total=%u',
)
RATECFG = b'MARBLE FB RATECFG: hz=%u tick_us=%u flush_ticks=%u'
PM_MARKERS = (
    b'MARBLE PM S1: cycle=%u phase=%s cpu=%u current=%d status=%d ticks=%llu',
    b'MARBLE FB POWER1: gen=%u off=%u metal=%u',
    b'MARBLE FB WAKE1: gen=%u pid=%d id=%u held=%u f=%u/%u B=%u ok=%u',
)
K_MARKERS = (
    b'MARBLE UI LIVE1: b=%u off=%u vs=%u swap=%u/%u pid=%u id=%u copies=%u f=%u/%u q=%u age_ms=%u',
    b'MARBLE GPU LIVE1: b=%u calls=%u/%u sub=%u/%u live=%u wait=%u held=%u lost=%u id=%llu pid=%u m=%u phase=%u ms=%u',
    b'MARBLE PM IRQ1: cycle=%u waits=%u short=%u run=%u first=%u/%u last=%u/%u same=%u gap=%llu badcv=%u end=%u/%u',
    b'MARBLE USB MUX1: stage=%s rc=%d cfg=%u ep=%u/%u rx=%u tx=%u bad=%u',
    b'MARBLE USB CTRL1: type=%02x req=%02x value=%04x index=%04x len=%u',
)
K_ARGS_SHA256 = 'b4755ee9c85c6803b9499afd20ed74bda0d30034dba2fbcb7c912fb54946a21a'
L_MARKERS = (
    b'MARBLE USB PREF1: current=%u preferred=%u device=%u default=%u mode=%u count=%u',
    b'MARBLE USB RUN1: marbletime=%u reboot=%u delay_ms=%u v=%u setup=%u syn=%u connected=%u replies=%u refused=%u err=%d',
)
L_ARGS_SHA256 = '6649548dd41fdb28eeee02464b2ba4725946423086aa21fd3b643117307f6a82'
M_MARKERS = (
    b'MARBLE USB LINK1: active=%u cfg=%u setup=%u edges=%u rc=%d',
    b'MARBLE USB FLOW1: stage=%s link=%u conn=%u wrote=%u win=%u tosvc=%u fromsvc=%u usb_in=%u',
)
M1_ARGS_SHA256 = {
    '-': 'd775a451f2dc4baeec05fe44b7f1d00063e144f6c31c67db4c7ff0741fc69d29',
    'lockdownd': '38303608a18d4b8331bc249be1348cb9ad21ff862a36cfd9bcaecf0acae2bc3e',
}
LD1_ARGS_SHA256 = {
    '-': 'c0f9c256eb7f1195ab6d0559dd8b03d935842b61be28ec815d83cd43a6276d73',
    'lockdownd': '1e8872f7baffc78967462c7069661120a2fc2000ea551571ad6eb29b5dc740b3',
}
SMP2_MARKERS = (
    b'MARBLE SMP2 arm marbletime=%u names=%s rc=%d',
    b'MARBLE SMP2 begin marbletime=%u s=%u',
    b'MARBLE SMP2 done s=%u scanned=%u matched=%u sampled=%u',
    b'MARBLE SMP2 task s=%u pid=%d name=%s mh=%llx region=%u slide=%llx saved=%u skip=%u excess=%u',
    b'MARBLE SMP2 regs s=%u pid=%d tid=%llu pc=%llx lr=%llx sp=%llx n=%u stop=%s',
    b'MARBLE SMP2 bt s=%u pid=%d tid=%llu at=%u %llx %llx %llx %llx',
    b'MARBLE SMP2 missing s=%u pid=%d name=%s',
    b'MARBLE SMP2 fail s=%u pid=%d why=map',
    b'MARBLE SMP2 fail s=%u pid=%d why=alloc',
    b'MARBLE SMP2 fail s=%u pid=%d why=changed',
    b'MARBLE SMP2 drop format',
)
LD1_KERNELS = {'0382'}
SMP2_KERNELS = {'0381'} | LD1_KERNELS
M1_KERNELS = {'0380'} | SMP2_KERNELS
LINK_KERNELS = {'0379'} | M1_KERNELS
REBOOT_90M_KERNELS = {'0378'} | LINK_KERNELS
MUX_KERNELS = {'0377'} | REBOOT_90M_KERNELS
PM_KERNELS = {'0374'} | MUX_KERNELS
FAST_KERNELS = {'0373'} | PM_KERNELS
IB_KERNELS = {'0372'} | FAST_KERNELS


def check_fb_markers(kernel, version, image=None):
    for markers, present in ((FB_MARKERS, version in FB_DISKS), (IB_MARKERS, version in IB_KERNELS),
                             ((RATECFG,), version in FAST_KERNELS), (PM_MARKERS, version in PM_KERNELS),
                             (K_MARKERS, version in MUX_KERNELS), (L_MARKERS, version in REBOOT_90M_KERNELS),
                             (M_MARKERS, version in LINK_KERNELS), ((CFG1,), version in M1_KERNELS),
                             (SMP2_MARKERS, version in SMP2_KERNELS), (LD1_MARKERS, version in LD1_KERNELS)):
        for marker in markers:
            assert kernel.count(marker + b'\n\0') == int(present), marker
            if image is not None:
                assert image.count(marker) == int(present), marker
    assert kernel.count(b'marbleibdiag\0') == int(version in IB_KERNELS)
    if version in M1_KERNELS:
        check_m1(kernel)
        for marker in (b'SMP --- sample %d', b'SMP %s[%d] slide 0x%llx mh 0x%llx',
                       b'SMP %s t%d pc 0x%llx lr 0x%llx sp 0x%llx bt'):
            assert kernel.count(marker) == int(version not in SMP2_KERNELS), marker
            if image is not None:
                assert image.count(marker) == int(version not in SMP2_KERNELS), marker
        if image is not None:
            assert image.count(M1.encode('ascii') + b'\0') == 1
    assert b'marblefb_hz\0' in kernel
    if version in PM_KERNELS:
        assert b'platform-sleep-wake-after\0' in kernel
        for obsolete in (b'parking (halt)', b'parking (quiesce)', b'CPU halt/suspend is not implemented',
                         b'CPU quiesce is not implemented', b'MARBLE CPU: cpu=%u resume is not implemented'):
            assert obsolete not in kernel, obsolete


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
    ap.add_argument('--fb-hz', type=int, choices=(10, 15, 20, 30, 60, 120),
                    help='require this explicit marblefb_hz value (default requires no override)')
    ap.add_argument('--kernel', choices=KERNELS, default='0370')
    ap.add_argument('--sample', choices=M1_ARGS_SHA256, default='-', help='m1 process sampler target')
    ap.add_argument('--base', type=Path, default=ROOT / 'out/audio2-s16-0370-20261213')
    args = ap.parse_args()
    if not __debug__:
        ap.error('requires assertions')
    if args.fb_hz == 120 and args.kernel not in FAST_KERNELS:
        ap.error('120 Hz requires the 8333 us framebuffer timer')
    if args.sample != '-' and args.kernel not in M1_KERNELS:
        ap.error('--sample requires an m1 kernel')
    image = args.image.read_bytes()
    base, line = boot_header(image)
    assert re.fullmatch(r'[1-9][0-9]{9}', args.marbletime)
    words = line.split()
    assert len(line) <= 590 and len({key(s) for s in words}) == len(words)
    effective = {key(w): w for w in words}
    if args.kernel in M1_KERNELS:
        assert 'marblecfg=m1' in words, 'missing marblecfg=m1'
        assert f'marblesample={args.sample}' in words, 'wrong m1 sampler target'
        if args.kernel in LD1_KERNELS:
            assert 'marblelddiag=1' in words, 'missing LD1 opt-in'
        # The pinned pair intentionally has no overrides. Verify all explicit
        # keys against the literal hash below, and allow only missing m1 keys.
        for word in M1.split():
            assert key(word) not in effective, 'unexpected override: ' + word
            effective[key(word)] = word
    else:
        assert 'marblecfg' not in effective
    required = ('cpus=8 marbleprelink=1 marblegpu=2 marblegpudelay=2000 marblemetal=1 '
                'sweetwpa=0 marbleaudioinstall=0 marbleglink=0 marbleamp=0 marblei2c=0 '
                'marbleadsp=1 marblebufs=30 marblelisten=0 marblebatt=0 marbletime=' + args.marbletime)
    if args.kernel in REBOOT_90M_KERNELS:
        required += ' marbleadspdelay=5400000 marblereboot=1'
        assert not args.keepalive and not any(w.startswith(('marblebringup=', 'marblereset=')) for w in words)
    else:
        required += ' marbleadspdelay=90000 marblebringup=0'
    for word in required.split():
        assert effective.get(key(word)) == word, word
    reset_args = [word for word in words if word.partition('=')[0] == 'marblereboot']
    assert reset_args == ([] if args.keepalive else ['marblereboot=1']), 'unexpected reset mode'
    fb_args = [word for word in words if word.partition('=')[0] == 'marblefb_hz']
    expected_fb = [] if args.fb_hz is None else [f'marblefb_hz={args.fb_hz}']
    assert fb_args == expected_fb, 'unexpected framebuffer cadence'
    assert not any(s.startswith(('marble-audio=', 'marblewifi=', 'marblegmuboot=')) for s in words)
    baseline = json.loads((args.base / 'verification.json').read_text())
    kernel = bytearray((args.base / 'kernel.adsp').read_bytes())
    assert sha(kernel) == baseline['kernel_sha256'] == KERNELS[args.kernel], 'wrong kernel'
    if args.kernel in RAW_KERNELS:
        prefix, _, stamp = line.rpartition(' marbletime=')
        assert args.fb_hz in FB_ARGS_SHA256
        if args.kernel in MUX_KERNELS:
            assert args.fb_hz == 120 and 'marbleusb=3' in words
            assert args.keepalive == (args.kernel == '0377')
            expected_args = K_ARGS_SHA256 if args.keepalive else L_ARGS_SHA256
            if args.kernel in M1_KERNELS:
                expected_args = M1_ARGS_SHA256[args.sample]
                if args.kernel in LD1_KERNELS:
                    expected_args = LD1_ARGS_SHA256[args.sample]
        else:
            expected_args = FB_ARGS_SHA256[args.fb_hz]
        assert stamp == args.marbletime and sha(prefix.encode('ascii')) == expected_args, 'changed framebuffer boot arguments'
        assert baseline['raw_kernel_sha256'] == RAW_KERNELS[args.kernel]
        pos = baseline['cntp_offset']
        assert 0 <= pos <= len(kernel) - 4 and kernel[pos:pos+4] == bytes.fromhex('1f2003d5')
        assert sha(kernel[:pos] + bytes.fromhex('28e21bd5') + kernel[pos+4:]) == RAW_KERNELS[args.kernel]
        assert baseline['cmdline'] == line and baseline['image_sha256'] == sha(image)
        assert baseline['marbletime'] == args.marbletime
    check_fb_markers(kernel, args.kernel, image)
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
    if args.kernel in FB_DISKS:
        assert sha(disk) == FB_DISKS[args.kernel], 'unexpected framebuffer test RAMDisk'
    magic, version, n, table, _ = struct.unpack_from('<8sIIII', disk)
    assert len(disk) == length and (magic, version, table, n) == (b'MARBLEFW', 1, 24, 37)
    files = {}
    for i in range(n):
        raw_name, start, size = struct.unpack_from('<32sII', disk, table + i*40)
        name = raw_name.rstrip(b'\0').decode('ascii')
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
    if args.kernel in LINK_KERNELS:
        # The built-in mux is the only controller owner in this profile.
        for name in (b'AppleUSBDeviceMux', b'IOUSBDeviceInterface'):
            assert name + b'\0' in kernel and name not in bytes(files['prelink.plist']), name
    if args.keepalive or args.kernel in REBOOT_90M_KERNELS:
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
                          kernel=args.kernel, fb_tick_us=8333 if args.fb_hz == 120 else 16667,
                          fb_flush_ticks=max(1, 60 // (args.fb_hz or 10)), ramdisk_sha256=sha(disk),
                          cmdline=line, cmdline_bytes=len(line),
                          segments=len(segs), entries=n, payload={k: sha(files[k]) for k in METAL_FILES}), indent=2))


if __name__ == '__main__':
    main()
