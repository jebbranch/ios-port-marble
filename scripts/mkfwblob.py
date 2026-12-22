#!/usr/bin/env python3
"""Pack Qualcomm split firmware (adsp2.mdt + adsp2.bNN) into a MARBLEFW1 blob.

The blob is handed to the kernel through the payload's RAMDisk slot, so
marble_adsp.c can load the ADSP without any filesystem support.

Container (little endian):
    char     magic[8]      "MARBLEFW1"
    uint32   version       1
    uint32   count
    uint32   entries_off   24
    uint32   reserved
    struct { char name[32]; uint32 off; uint32 size; } entries[count]
    data ..., each file 4-byte aligned

Usage:
    mkfwblob.py SRCDIR OUT [--prefix adsp2] [--wifi-fw WCN_DIR]
                          [--gpu-fw GMU_FILE] [--modem-dir MODEM_DIR]
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import struct
import sys

HDR = struct.Struct('<8sIIII')
ENT = struct.Struct('<32sII')
MAGIC = b'MARBLEFW1'
WIFI_FW_FILES = ('amss.bin', 'board-2.bin', 'm3.bin', 'regdb.bin')
METAL_FILES = ('metal.bin', 'metal.plist', 'metalprobe.bin', 'shim.bin')


def collect(srcdir, prefix):
    names = []
    for name in sorted(os.listdir(srcdir)):
        if name == prefix + '.mdt' or (name.startswith(prefix + '.b') and
                                       name[len(prefix) + 2:].isdigit()):
            names.append(os.path.join(srcdir, name))
    if os.path.join(srcdir, prefix + '.mdt') not in names:
        sys.exit('error: %s.mdt not found in %s' % (prefix, srcdir))
    return names


def collect_wifi(wifi_dir):
    manifest_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'vendor/foxlinne-wifi/firmware-manifest.json',
    )
    rows = {}
    if os.path.isfile(manifest_path):
        rows = {e['name']: e for e in json.load(open(manifest_path))['files']}
    paths = []
    for name in WIFI_FW_FILES:
        path = os.path.join(wifi_dir, name)
        if not os.path.isfile(path):
            sys.exit('error: Wi-Fi firmware %s not found in %s' % (name, wifi_dir))
        if name in rows:
            data = open(path, 'rb').read()
            if len(data) != rows[name]['bytes'] or hashlib.sha256(data).hexdigest() != rows[name]['sha256']:
                sys.exit('error: Wi-Fi firmware digest/size mismatch: %s' % path)
        paths.append(path)
    return paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('srcdir')
    ap.add_argument('out')
    ap.add_argument('--prefix', default='adsp2')
    ap.add_argument('--modem-dir', help='private read-only extraction containing modem.mdt and modem.bNN')
    ap.add_argument('--wifi-fw', help='directory containing WCN6855 amss.bin/board-2.bin/m3.bin/regdb.bin')
    ap.add_argument('--gpu-fw', help='GMU microcode gmu_gen70000.bin')
    ap.add_argument('--prelink', help='directory with prelink.bin/prelink.rel (route A)')
    ap.add_argument('--metal', help='directory with metal.bin/metal.plist (the Metal plugin bundle)')
    ap.add_argument('--audio', help='directory with audio.bin/audio.plist (the speaker HAL bundle)')
    ap.add_argument('--music', help='one file packed as music.bin (staged into Files at boot)')
    ap.add_argument('--ringtone', help='one file packed as ringtone.bin (staged for Settings preview)')
    ap.add_argument('--gpu-extra', action='append', default=[],
                    help='additional GPU microcode (a730_sqe.fw, a730_zap.mbn)')
    a = ap.parse_args()

    paths = collect(a.srcdir, a.prefix)
    if a.modem_dir:
        paths.extend(collect(a.modem_dir, 'modem'))
    if a.wifi_fw:
        paths.extend(collect_wifi(a.wifi_fw))
    if a.prelink:
        for n in ('prelink.bin', 'prelink.rel', 'prelink.plist'):
            f = os.path.join(a.prelink, n)
            if not os.path.isfile(f):
                sys.exit('error: prelink entry missing: %s' % f)
            paths.append(f)
    metal_hashes = {}
    if a.metal:
        folder = Path(a.metal)
        if not folder.is_dir() or set(os.listdir(folder)) != {*METAL_FILES, 'SHA256SUMS'}:
            sys.exit('error: expected only native payload and SHA256SUMS; run scripts/build_gpu_plugin.sh')
        lines = (folder / 'SHA256SUMS').read_text().splitlines()
        metal_hashes = {name: digest for digest, name in (line.split() for line in lines)}
        if len(lines) != len(METAL_FILES) or set(metal_hashes) != set(METAL_FILES):
            sys.exit('error: invalid NativeMetal manifest')
        paths.extend(str(folder / name) for name in METAL_FILES)
    if a.audio:
        for n in ('audio.bin', 'audio.plist'):
            f = os.path.join(a.audio, n)
            if not os.path.isfile(f):
                sys.exit('error: audio payload missing: %s' % f)
            paths.append(f)
    music_path = None
    if a.music:
        if not os.path.isfile(a.music):
            sys.exit('error: music payload missing: %s' % a.music)
        music_path = os.path.abspath(a.music)
        paths.append(music_path)
    ringtone_path = None
    if a.ringtone:
        if not os.path.isfile(a.ringtone):
            sys.exit('error: ringtone payload missing: %s' % a.ringtone)
        ringtone_path = os.path.abspath(a.ringtone)
        paths.append(ringtone_path)
    if a.gpu_fw:
        if not os.path.isfile(a.gpu_fw):
            sys.exit('error: GMU firmware not found: %s' % a.gpu_fw)
        paths.append(a.gpu_fw)
    for extra in a.gpu_extra:
        if not os.path.isfile(extra):
            sys.exit('error: GPU firmware not found: %s' % extra)
        paths.append(extra)
    if len(paths) > 64:
        sys.exit('error: MARBLEFW1 supports at most 64 entries, got %d' % len(paths))
    entries_off = HDR.size
    data_off = entries_off + ENT.size * len(paths)
    data_off = (data_off + 3) & ~3

    payload = bytearray()
    entries = []
    for path in paths:
        name = os.path.basename(path)
        if music_path and os.path.abspath(path) == music_path:
            name = 'music.bin'
        if ringtone_path and os.path.abspath(path) == ringtone_path:
            name = 'ringtone.bin'
        if len(name.encode()) >= 32:
            sys.exit('error: firmware filename too long for MARBLEFW1: %s' % name)
        blob = open(path, 'rb').read()
        if name in metal_hashes:
            if not blob or hashlib.sha256(blob).hexdigest() != metal_hashes[name]:
                sys.exit('error: NativeMetal payload changed: ' + name)
            if name == 'metal.plist' and plistlib.loads(blob).get('MarbleNativeMetal') != 'A725-8796-v1':
                sys.exit('error: wrong Metal driver')
        while len(payload) % 4:
            payload.append(0)
        entries.append((name, data_off + len(payload), len(blob)))
        payload += blob

    out = bytearray()
    out += HDR.pack(MAGIC, 1, len(entries), entries_off, 0)
    for name, off, size in entries:
        out += ENT.pack(name.encode(), off, size)
    out += bytes(data_off - len(out))
    out += payload

    with open(a.out, 'wb') as f:
        f.write(out)

    mdt = open(os.path.join(a.srcdir, a.prefix + '.mdt'), 'rb').read()
    print('packed %d files, %d bytes -> %s' % (len(entries), len(out), a.out))
    print('  mdt %d bytes, blob %d bytes' % (len(mdt), len(out)))
    for name, off, size in entries:
        if name.endswith('.mdt'):
            print('  %-12s off=%#x size=%d' % (name, off, size))


if __name__ == '__main__':
    main()
