#!/usr/bin/env python3
"""Strict host tests for the pure Marble Qualcomm MDT codec."""

import argparse
from pathlib import Path
import struct
import subprocess
import tempfile


HARNESS = Path(__file__).resolve().parent / "tests/marble_mdt_host.c"


def put32(blob, off, value):
    struct.pack_into("<I", blob, off, value)


def put64(blob, off, value):
    struct.pack_into("<Q", blob, off, value)


def make_elf(bits):
    if bits == 32:
        phoff, phentsize, phnum, ehsize = 52, 32, 3, 52
        header = phoff + phentsize * phnum
        blob = bytearray(0x240)
        blob[:16] = b"\x7fELF" + bytes([1, 1, 1, 0]) + bytes(8)
        struct.pack_into("<HHIIIIIHHHHHH", blob, 16, 2, 40, 1, 0, phoff, 0,
                         0, ehsize, phentsize, phnum, 0, 0, 0)
        base = phoff
        # Header pseudo-segment.
        put32(blob, base + 0, 0)
        put32(blob, base + 4, 0)
        put32(blob, base + 16, header)
        put32(blob, base + 20, header)
        # Relocatable load segment.
        base += phentsize
        put32(blob, base + 0, 1)
        put32(blob, base + 4, 0x200)
        put32(blob, base + 12, 0x1000)
        put32(blob, base + 16, 0x10)
        put32(blob, base + 20, 0x20)
        put32(blob, base + 24, 1 << 27)
        # Hash segment.
        base += phentsize
        put32(blob, base + 0, 0)
        put32(blob, base + 4, 0x220)
        put32(blob, base + 12, 0)
        put32(blob, base + 16, 0x20)
        put32(blob, base + 20, 0x20)
        put32(blob, base + 24, 2 << 24)
    else:
        phoff, phentsize, phnum, ehsize = 64, 56, 3, 64
        header = phoff + phentsize * phnum
        blob = bytearray(0x240)
        blob[:16] = b"\x7fELF" + bytes([2, 1, 1, 0]) + bytes(8)
        struct.pack_into("<HHIQQQIHHHHHH", blob, 16, 2, 183, 1, 0, phoff, 0,
                         0, ehsize, phentsize, phnum, 0, 0, 0)
        base = phoff
        struct.pack_into("<IIQQQQQQ", blob, base, 0, 0, 0, 0, 0, header, header, 0)
        base += phentsize
        struct.pack_into("<IIQQQQQQ", blob, base, 1, 1 << 27, 0x200, 0,
                         0x1000, 0x10, 0x20, 0)
        base += phentsize
        struct.pack_into("<IIQQQQQQ", blob, base, 0, 2 << 24, 0x220, 0,
                         0, 0x20, 0x20, 0)
    blob[0x200:0x210] = b"LOAD-SEGMENT-000"
    blob[0x220:0x240] = bytes(range(0x20))
    return bytes(blob)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True,
                        help="XNU tree after applying 0399")
    args = parser.parse_args()
    source = args.source / "bsd/dev/marble_mdt.c"
    header = args.source / "bsd/dev/marble_mdt.h"
    if not source.is_file() or not header.is_file():
        raise SystemExit("0399 MDT sources are missing from the supplied tree")
    with tempfile.TemporaryDirectory(prefix="marble-mdt-") as tmp:
        root = Path(tmp)
        exe = root / "mdt-test"
        cc = ["clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2",
              "-Werror", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
              "-I", str(source.parent), str(source), str(HARNESS), "-o", str(exe)]
        subprocess.run(cc, check=True)
        for bits in (32, 64):
            fixture = root / f"fixture-{bits}.mbn"
            fixture.write_bytes(make_elf(bits))
            subprocess.run([exe, fixture], check=True)
    print("PASS: strict MDT host tests (ELF32/64, independent pieces, negatives, 17538 truncations/mutations)")


if __name__ == "__main__":
    main()
