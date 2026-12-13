#!/usr/bin/env python3
"""Build and verify one isolated, RAM-only IOAudio2 notification/map probe."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/trees/dev/dxb/xnu')
RAW = SOURCE.parent / 'build/xnu.obj/DEVELOPMENT_ARM64_MARBLE/kernel.development.marble'
KC = ROOT.parent / 'iphone-x-recon/artifacts/kernelcache-20H392.macho'
BASE_MANIFEST = ROOT / 'verify/audio-hang-repair-20261212/check2-manifest.json'
MARKERS = (
    'MARBLE WPA: staging disabled',
    'MARBLE WPA: restore=%d path=%s',
    'MARBLE AUDIO2: isolated glink=%d reboot=%d',
    'MARBLE AUDIO2: notify uid=%s pid=%d type=%u set=%u ref=%#llx rc=%#x',
    'MARBLE AUDIO2 VM: target_pid=%d current=%u type=%#x ok=%u bytes=%llu',
    'MARBLE AUDIO2 PCM: descriptor stream=%u frames=%u bytes=%u',
    'MARBLE AUDIO2 PCM: stop stream=%u frames=%u nonzero=%u peak=%u hash=%#x',
    'MARBLE AUDIO2 FORMAT: ok=%u stream=%u rate=%llu frames=%u bpf=%u',
    'MARBLE AUDIO2 CALL: pid=%d sel=%u sin=%u sout=%u in=%u out=%u rc=%#x',
    'MARBLE AUDIO2 LIVE: pid=%d reads=%u active=%u nz=%u changes=%u peak=%u status=%#x',
    'MARBLE AUDIO2 LIVE: exit pid=%d reads=%u active=%u nz=%u changes=%u peak=%u status=%#x',
    'MARBLE AUDIO2 LIVE: no buffer pid=%d',
    'MARBLE AUDIO2 LIVE: unavailable pid=%d count=%u',
    'MARBLE AUDIO2 LEGACY: pid=%d sink=%s found=%d',
)
ARGS = (
    'marbleprelink=1', 'marbleaudioprobe=1', 'marblebringup=0',
    'marblelisten=0', 'marblebatt=0', 'marblegpu=0', 'marblebufs=30',
    'marblereboot=1', 'marbleglink=0', 'marbleaudioinstall=0',
    'marblemetal=0', 'marbleamp=0', 'marblei2c=0', 'marbleadspdelay=120000',
    # WPA is embedded in the kernel even when the RAMDisk has no Wi-Fi files.
    # Its default shim cannot boot without a later replacement by Metal.
    'sweetwpa=0',
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(command, log, env):
    with log.open('w') as output:
        subprocess.run(command, cwd=ROOT, env=env, stdout=output,
                       stderr=subprocess.STDOUT, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('label', default='audio2-s16-0370-20261213', nargs='?',
                    help='new output basename, without .img')
    args = ap.parse_args()
    assert re.fullmatch(r'[a-z0-9-]+', args.label)
    if not __debug__:
        ap.error('image validation requires Python assertions')
    candidate = ROOT / 'images' / (args.label + '.img')
    if candidate.exists():
        ap.error('refusing to overwrite an existing candidate')
    assert SOURCE.is_dir() and RAW.is_file() and KC.is_file() and BASE_MANIFEST.is_file()
    folder = ROOT / 'out' / args.label
    folder.mkdir(exist_ok=False)
    buildlog = folder

    raw = RAW.read_bytes()
    cntp = bytes.fromhex('28e21bd5')
    nop = bytes.fromhex('1f2003d5')
    assert raw.count(cntp) == 1, 'the current kernel must contain exactly one CNTP_CTL instruction'
    kernel = raw.replace(cntp, nop)
    kernel_path = folder / 'kernel.adsp'
    kernel_path.write_bytes(kernel)
    assert not kernel_path.read_bytes().count(cntp)
    assert all(kernel.count(marker.encode()) == 1 for marker in MARKERS)

    closure_ids = json.loads(BASE_MANIFEST.read_text())['closure_ids']
    prelink = folder / 'prelink'
    env = os.environ.copy()
    for key in ('WIFI_FW_DIR', 'RINGTONE_FILE', 'MUSIC_FILE', 'MARBLEIOLOG', 'QUIET'):
        env.pop(key, None)
    env.update(KERNEL=str(kernel_path), CPUS='8', KEEPALIVE='0', GPU_PROBE_LEVEL='0',
               PRELINK_DIR=str(prelink),
               D22AP_ADT=str(ROOT.parent / 'xnu/research/ipsw-x/d22ap.adt'),
               ADSP_FW_DIR=str(ROOT.parent / 'adsp-fw'))
    run(['python3', '-I', 'tools/prelink_build.py', str(KC), str(kernel_path),
         '--closure-of', ','.join(closure_ids), '--out-dir', str(prelink)],
        buildlog / 'prelink.log', env)
    run(['bash', 'scripts/mkimage.sh', *ARGS], buildlog / 'image.log', env)

    image = (ROOT / 'images/shim-iosroot-adsp.img').read_bytes()
    assert image[:8] == b'ANDROID!'
    locations = [m.start() for m in re.finditer(b'MARBLEXN', image)
                 if struct.unpack_from('<I', image, m.start() + 8)[0] == 1]
    assert len(locations) == 1
    base = locations[0]
    version, count = struct.unpack_from('<II', image, base + 8)
    assert version == 1 and 1 <= count <= 24
    cmdline = image[base + 0x48:base + 0x2a8].split(b'\0', 1)[0].decode()
    words = cmdline.split()
    flags = dict(word.split('=', 1) for word in words if '=' in word)
    assert len(flags) == sum('=' in word for word in words)
    for item in ARGS:
        key, value = item.split('=', 1)
        assert words.count(key) == 0 and flags.get(key) == value, item
    assert re.fullmatch(r'[1-9][0-9]{9}', flags['marbletime'])
    assert len(cmdline.encode()) <= 590
    assert not any(token in flags for token in (
        'marble-audio', 'marblehalstream', 'marbleampfirst', 'marbletdmclk',
        'marblereset'))
    assert flags.get('marbleadsp') == '1'

    assert all(image.count(marker.encode()) == 1 for marker in MARKERS)
    spec = importlib.util.spec_from_file_location('payload', ROOT / 'scripts/mkpayload.py')
    payload = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(payload)
    patched = bytearray(kernel)
    macho = payload.parse_macho(patched)
    payload.apply_chained_fixups(patched, macho)
    entries = [struct.unpack_from('<QQQQ', image, base + 0x2a8 + i * 32)
               for i in range(count)]
    checked = []
    for segment in macho['segs']:
        if not segment['vmsize']:
            continue
        entry = next(item for item in entries if item[0] == segment['vmaddr'])
        assert entry[1] == segment['vmsize'] and entry[3] == segment['filesize']
        start, size = segment['fileoff'], segment['filesize']
        assert image[base + entry[2]:base + entry[2] + size] == patched[start:start + size]
        checked.append(segment['name'])
    assert len(checked) + 1 == count
    _, _, disk_offset, disk_size = entries[-1]
    disk = image[base + disk_offset:base + disk_offset + disk_size]
    magic, version, nfiles, table, _ = struct.unpack_from('<8sIIII', disk)
    assert magic == b'MARBLEFW' and version == 1 and 0 < nfiles <= 64 and table == 24
    files = {}
    for i in range(nfiles):
        name, offset, size = struct.unpack_from('<32sII', disk, table + 40 * i)
        name = name.rstrip(b'\0').decode()
        assert name not in files and offset + size <= len(disk)
        assert re.fullmatch(r'adsp2\.(mdt|b\d+)|prelink\.(bin|plist|rel)', name), name
        files[name] = digest(disk[offset:offset+size])
    assert 'adsp2.mdt' in files
    for name in ('prelink.bin', 'prelink.rel', 'prelink.plist'):
        assert files[name] == digest((prelink / name).read_bytes())

    with candidate.open('xb') as output:
        output.write(image)
    assert candidate.read_bytes() == image
    manifest = {
        'passed': True, 'image': str(candidate.relative_to(ROOT)), 'image_sha256': digest(image),
        'raw_kernel_sha256': digest(raw), 'kernel_sha256': digest(kernel),
        'cmdline': cmdline, 'cmdline_bytes': len(cmdline.encode()),
        'marbletime': flags['marbletime'], 'source_commit': subprocess.check_output(
            ['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'], text=True).strip(),
        'closure_ids': closure_ids, 'kernel_segments_verified': checked,
        'marker_count': len(MARKERS), 'device_access': False, 'ramdisk_entries': len(files),
        'prelink_sha256': {name: digest((prelink / name).read_bytes())
                           for name in ('prelink.bin', 'prelink.rel', 'prelink.plist')},
    }
    result = folder / 'verification.json'
    result.write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
