#!/usr/bin/env python3
"""Read device identity, HFS header and pre-boot ring header. No device writes."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path


def adb(serial, command):
    return subprocess.check_output(['adb', '-s', serial, 'exec-out', command], timeout=30)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--serial', required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    state = subprocess.check_output(['adb', '-s', args.serial, 'get-state'],
                                    text=True, timeout=10).strip()
    assert state in ('recovery', 'device'), state
    if state == 'device':
        assert adb(args.serial, 'getprop sys.boot_completed').strip() == b'1'
        assert b'uid=0(root)' in adb(args.serial, 'su -c id')

    def root_read(command):
        if state == 'device':
            command = "su -c '" + command + "'"
        return adb(args.serial, command)

    model = adb(args.serial, 'getprop ro.product.device').decode().strip()
    assert model == 'marble', model
    geometry = root_read('cat /sys/class/block/sda33/start /sys/class/block/sda33/size')
    sectors_start, sectors_size = map(int, geometry.split())
    assert (sectors_start, sectors_size) == (24858624, 470183896)
    volume_block = 0x3603600 - sectors_start // 8
    assert sectors_start % 8 == 0 and volume_block == 53529600
    volume = root_read('dd if=/dev/block/sda33 bs=4096 skip=%d count=1 2>/dev/null' % volume_block)
    assert len(volume) == 4096
    header = volume[1024:1536]
    signature = header[:2]
    assert signature in (b'H+', b'HX'), signature
    block_size, total_blocks, free_blocks = struct.unpack_from('>III', header, 40)
    assert block_size in (4096, 8192, 16384) and 0 < free_blocks < total_blocks
    ring = root_read('dd if=/dev/block/sda33 bs=4096 skip=58771962 count=1 2>/dev/null')
    magic, version, size, total, seq = struct.unpack_from('<8sIIQQ', ring)
    assert magic in (b'SWEETLOG', b'MARBLELO') and version == 1 and size == 4194304
    # Keep the raw serial out of committed/public evidence.
    result = {'passed': True, 'device': '<your-device>', 'product': model, 'state': state,
              'device_writes': False, 'partition_start_sectors': sectors_start,
              'partition_size_sectors': sectors_size, 'hfs_signature': signature.decode(),
              'hfs_block_size': block_size, 'hfs_total_blocks': total_blocks,
              'hfs_free_blocks': free_blocks, 'hfs_header_sha256': hashlib.sha256(header).hexdigest(),
              'pre_ring_total': total, 'pre_ring_sequence': seq}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
