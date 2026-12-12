#!/usr/bin/env python3
"""Package/verify an audio hang repair image. Never accesses a device."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path('/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/trees/dev/dxb/xnu')
RAW = SOURCE.parent / 'build/xnu.obj/DEVELOPMENT_ARM64_MARBLE/kernel.development.marble'
KC = ROOT.parent / 'iphone-x-recon/artifacts/kernelcache-20H392.macho'
MARKERS = (
    'MARBLE MARK: halcfg v1 profile=%d pass=%d iova=%#llx hi=%d tdm=%d rb=%d check=%d',
    'MARBLE MARK: halcheck v1 open=%d close=%d unmap=%d',
    'MARBLE HALSTREAM: invalid configuration; no GLINK or OPEN',
    'MARBLE HALSTREAM: missing verified S1 mapping; no OPEN',
    'MARBLE MARK: halstream ctrl v1 %s op=%#x status=%#x',
    'MARBLE GLINK: PSCI SYSTEM_RESET',
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(command, log, env=None):
    with log.open('w') as output:
        subprocess.run(command, cwd=ROOT, env=env, stdout=output,
                       stderr=subprocess.STDOUT, check=True)


def closure_ids(path):
    root = ET.fromstring(path.read_bytes().rstrip(b'\0'))
    values = list(root)
    if root.tag == 'plist':
        values = list(values[0])
    array = next(values[i + 1] for i, node in enumerate(values[:-1])
                 if node.tag == 'key' and node.text == '_PrelinkInfoDictionary')
    names = []
    for entry in array:
        children = list(entry)
        for i, node in enumerate(children[:-1]):
            if node.tag == 'key' and node.text == 'CFBundleIdentifier':
                name = children[i + 1].text
                if not name.startswith('com.apple.kpi.'):
                    names.append(name)
    assert names
    return names


def verify(folder):
    manifest = json.loads((folder / 'manifest.json').read_text())
    kernel = (folder / 'kernel.adsp').read_bytes()
    image = Path(manifest['image']).read_bytes()
    assert image[:8] == b'ANDROID!'
    assert digest(image) == manifest['image_sha256']
    assert digest(kernel) == manifest['kernel_sha256']
    candidates = []
    for match in re.finditer(b'MARBLEXN', image):
        pos = match.start()
        version, count = struct.unpack_from('<II', image, pos + 8)
        if version == 1 and 1 <= count <= 24:
            candidates.append((pos, count))
    assert len(candidates) == 1
    pos, count = candidates[0]
    command = image[pos + 0x48:pos + 0x2a8].split(b'\0', 1)[0].decode()
    pairs = [word.split('=', 1) for word in command.split() if '=' in word]
    flags = dict(pairs)
    assert len(flags) == len(pairs), 'duplicate boot argument'
    assert len(command.encode()) <= 590
    assert command == manifest['cmdline']
    expected = {'cpus': '8', 'marblebringup': '2', 'marblebatt': '0',
                'marblegpu': '0', 'marblereboot': '1', 'marblebufs': '30',
                'marblehalcheck': str(manifest['check']), 'marblelisten': '0'}
    assert all(flags.get(key) == value for key, value in expected.items())
    assert 'marble-audio' not in flags
    assert not kernel.count(bytes.fromhex('28e21bd5'))
    assert all(kernel.count(marker.encode()) == 1 for marker in MARKERS)
    spec = importlib.util.spec_from_file_location('audio_payload', ROOT / 'scripts/mkpayload.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    patched = bytearray(kernel)
    macho = module.parse_macho(patched)
    module.apply_chained_fixups(patched, macho)
    entries = [struct.unpack_from('<QQQQ', image, pos + 0x2a8 + i * 32)
               for i in range(count)]
    checked = []
    for segment in macho['segs']:
        if not segment['vmsize']:
            continue
        entry = next(item for item in entries if item[0] == segment['vmaddr'])
        assert entry[1] == segment['vmsize'] and entry[3] == segment['filesize']
        start, size = segment['fileoff'], segment['filesize']
        assert image[pos + entry[2]:pos + entry[2] + size] == patched[start:start + size]
        checked.append(segment['name'])
    result = {'passed': True, 'cmdline_bytes': len(command), 'marbletime': flags['marbletime'],
              'kernel_segments': checked, 'markers': len(MARKERS), 'device_access': False,
              'image': manifest['image'], 'image_sha256': manifest['image_sha256']}
    (folder / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('label')
    ap.add_argument('--check', type=int, choices=(0, 1), default=1)
    ap.add_argument('--verify-only', action='store_true')
    args = ap.parse_args()
    assert re.fullmatch(r'[a-z0-9-]+', args.label)
    folder = ROOT / 'out' / args.label
    if args.verify_only:
        verify(folder)
        return
    folder.mkdir(exist_ok=False)
    raw = RAW.read_bytes()
    assert raw.count(bytes.fromhex('28e21bd5')) == 1
    kernel = raw.replace(bytes.fromhex('28e21bd5'), bytes.fromhex('1f2003d5'))
    (folder / 'kernel.adsp').write_bytes(kernel)
    names = closure_ids(ROOT / 'out/prelink/prelink.plist')
    env = os.environ.copy()
    env.update(KERNEL=str(folder / 'kernel.adsp'), CPUS='8', KEEPALIVE='0',
               GPU_PROBE_LEVEL='0', PRELINK_DIR=str(folder / 'prelink'),
               D22AP_ADT=str(ROOT.parent / 'xnu/research/ipsw-x/d22ap.adt'),
               ADSP_FW_DIR=str(ROOT.parent / 'adsp-fw'))
    run(['python3', '-I', 'tools/prelink_build.py', str(KC), str(folder / 'kernel.adsp'),
         '--closure-of', ','.join(names), '--out-dir', str(folder / 'prelink')],
        folder / 'prelink-build.log', env)
    flags = ['marbleprelink=1', 'marblebringup=2', 'marblebatt=0', 'marblegpu=0',
             'marblelisten=0', 'marblereboot=1', 'marblebufs=30',
             'marblehalcheck=' + str(args.check)]
    run(['bash', 'scripts/mkimage.sh', *flags], folder / 'image-build.log', env)
    image_path = ROOT / 'images' / (args.label + '.img')
    assert not image_path.exists()
    shutil.copy2(ROOT / 'images/shim-iosroot-adsp.img', image_path)
    payload = (ROOT / 'out/marble-adsp.payload').read_bytes()
    command = payload[0x48:0x2a8].split(b'\0', 1)[0].decode()
    source_commit = subprocess.check_output(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'],
                                            text=True).strip()
    manifest = {'source_commit': source_commit, 'raw_kernel': str(RAW),
                'raw_kernel_sha256': digest(raw), 'kernel_sha256': digest(kernel),
                'image': str(image_path), 'image_sha256': digest(image_path.read_bytes()),
                'cmdline': command, 'check': args.check, 'closure_ids': names,
                'prelink_sha256': {name: digest((folder / 'prelink' / name).read_bytes())
                                  for name in ('prelink.bin', 'prelink.rel', 'prelink.plist')}}
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    verify(folder)


if __name__ == '__main__':
    main()
