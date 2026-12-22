#!/usr/bin/env python3
"""Pack device-extracted modem/IPA/SLPI MDT pieces into MARBLEFW1.

This is a local, private-input helper. It never reads a device; point it at a
directory containing copies made by the read-only extraction procedure.
"""
import argparse
from pathlib import Path
import struct

HDR = struct.Struct('<8sIIII')
ENT = struct.Struct('<32sII')


def collect(root, stem):
    paths = [root / f'{stem}.mdt']
    if not paths[0].is_file():
        raise SystemExit(f'missing {paths[0]}')
    pieces = sorted(root.glob(f'{stem}.b[0-9][0-9]'))
    if not pieces:
        raise SystemExit(f'missing {stem}.bNN pieces')
    return paths + pieces


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('source', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    paths = []
    for stem in ('modem', 'ipa_fws', 'slpi2'):
        paths.extend(collect(args.source, stem))
    if len(paths) > 64:
        raise SystemExit('MARBLEFW1 supports at most 64 entries')
    data_off = (HDR.size + ENT.size * len(paths) + 3) & ~3
    payload = bytearray()
    entries = []
    for path in paths:
        name = path.name.encode('ascii')
        if len(name) >= 32:
            raise SystemExit(f'filename too long: {path.name}')
        while len(payload) & 3:
            payload.append(0)
        blob = path.read_bytes()
        entries.append((path.name, data_off + len(payload), len(blob)))
        payload.extend(blob)
    out = bytearray(HDR.pack(b'MARBLEFW1', 1, len(entries), HDR.size, 0))
    for name, off, size in entries:
        out.extend(ENT.pack(name.encode('ascii'), off, size))
    out.extend(bytes(data_off - len(out)))
    out.extend(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(out)
    print(f'packed {len(entries)} files, {len(out)} bytes -> {args.output}')


if __name__ == '__main__':
    main()
