#!/usr/bin/env python3
"""Strict host tests for the pure Marble Qualcomm MDT codec."""

import argparse
from pathlib import Path
import struct
import subprocess
import tempfile


HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "marble_mdt.h"

struct Blob { const uint8_t *p; size_t n; };
static int read_blob(void *ctx, uint64_t at, void *out, size_t n) {
    struct Blob *b = (struct Blob *)ctx;
    if (at > b->n || n > b->n - at) return 1;
    memcpy(out, b->p + at, n);
    return 0;
}
static int piece_read(void *ctx, unsigned piece, uint64_t at, void *out, size_t n) {
    struct Blob *b = (struct Blob *)ctx;
    (void)piece;
    if (at > b->n || n > b->n - at) return 1;
    memcpy(out, b->p + at, n);
    return 0;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    FILE *f = fopen(argv[1], "rb");
    assert(f);
    fseek(f, 0, SEEK_END);
    long end = ftell(f);
    assert(end > 0);
    rewind(f);
    uint8_t *bytes = (uint8_t *)malloc((size_t)end);
    assert(bytes && fread(bytes, 1, (size_t)end, f) == (size_t)end);
    fclose(f);
    struct Blob blob = {bytes, (size_t)end};
    marble_mdt_image_t image;
    assert(marble_mdt_parse(&image, blob.n, read_blob, &blob) == MARBLE_MDT_OK);
    assert(image.count == 3 && image.hash == 2 && image.relocatable);
    assert(image.header_size >= 52 && marble_mdt_span(&image) == 0x1000);
    assert(marble_mdt_metadata_size(&image) == image.header_size + 0x20);
    uint8_t meta[512] = {0};
    int metadata_rc = marble_mdt_metadata(&image, read_blob, &blob, meta, sizeof(meta));
    if (metadata_rc != MARBLE_MDT_OK) {
        fprintf(stderr, "metadata rc=%d hash=%d header=%llu hash_file=%llu hash_off=%llu file=%llu\n",
            metadata_rc, image.hash, (unsigned long long)image.header_size,
            (unsigned long long)image.segment[image.hash].file_size,
            (unsigned long long)image.segment[image.hash].file_offset,
            (unsigned long long)image.file_size);
    }
    assert(metadata_rc == MARBLE_MDT_OK);
    assert(!memcmp(meta, bytes, image.header_size));
    assert(!memcmp(meta + image.header_size, bytes + 0x220, 0x20));
    uint64_t at = 0;
    assert(marble_mdt_place(&image, 1, 0x90000000, 0x4000, &at) == MARBLE_MDT_OK);
    assert(at == 0);
    assert(marble_mdt_place(&image, 1, 0x90000000, 0x10, &at) == MARBLE_MDT_OUTSIDE);
    marble_mdt_split_t split;
    assert(marble_mdt_split(&split, bytes, image.header_size) == MARBLE_MDT_OK);
    assert(split.count == 3 && split.size >= 0x240);
    uint8_t joined[0x240] = {0};
    assert(marble_mdt_split_read(&split, piece_read, &blob, 0, joined,
        sizeof(joined)) == MARBLE_MDT_OK);
    assert(!memcmp(joined, bytes, image.header_size));
    free(bytes);
    puts("PASS: MDT ELF32/64 parse, metadata, relocatable placement, split map and bounds");
    return 0;
}
'''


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
        harness = root / "harness.c"
        harness.write_text(HARNESS)
        exe = root / "mdt-test"
        cc = ["clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2",
              "-Werror", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
              "-I", str(source.parent), str(source), str(harness), "-o", str(exe)]
        subprocess.run(cc, check=True)
        for bits in (32, 64):
            fixture = root / f"fixture-{bits}.mbn"
            fixture.write_bytes(make_elf(bits))
            subprocess.run([exe, fixture], check=True)
    print("PASS: strict MDT codec host tests (ELF32/ELF64, metadata, split, placement)")


if __name__ == "__main__":
    main()
