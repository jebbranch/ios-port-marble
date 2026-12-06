#!/usr/bin/env python3
"""Read the prelink index out of an iOS kernelcache and print a kext's closure.

Why this exists: on iOS the kexts are not files on disk, they are merged into
the kernelcache and indexed by __PRELINK_INFO.  OSKextLoadKextWithIdentifier()
only finds what is in that index, so "which kexts would have to be prelinked"
is a question about this plist, not about the filesystem.

Usage:
    prelink_info.py <kernelcache-or-macho> [--kext com.apple.iokit.IOGPUFamily]
                    [--list] [--json out.json]

The input may be a raw Mach-O (after `pyimg4 im4p extract`) or an IM4P/IMG4
container, which is unwrapped here by locating the embedded Mach-O.

Apple writes the prelink plist in a private dialect of XML plists: values carry
object ids and sizes as attributes (<integer ID="0" size="64">0x...>), some are
empty, and the document has no XML declaration or closing </plist>.  plistlib
rejects all three, so the text is normalised first.
"""

from __future__ import annotations

import argparse
import json
import plistlib
import re
import struct
import sys
from pathlib import Path

MACHO64 = 0xFEEDFACF
MACHO64_LE = 0xCFFAEDFE
MH_EXECUTE = 0x2
MH_KEXT_BUNDLE = 0xb
MH_FILESET = 0xc
LC_SEGMENT_64 = 0x19

KPI_PREFIX = "com.apple.kpi."


def read_macho(data: bytes, base: int = 0) -> bytes:
    """Return the slice starting at a Mach-O header, or raise."""
    if base + 4 > len(data):
        raise ValueError("file too small")
    magic = struct.unpack_from("<I", data, base)[0]
    if magic == MACHO64:
        order = "<"
    elif magic == MACHO64_LE:
        order = ">"
    else:
        raise ValueError(f"no Mach-O at offset {base:#x} (magic {magic:#x})")
    return data[base:]


def find_macho(data: bytes) -> bytes:
    """Accept a raw Mach-O, or find the first Mach-O inside an IM4P/IMG4 blob."""
    try:
        return read_macho(data)
    except ValueError:
        pass
    # IM4P payloads are wrapped in ASN.1; the Mach-O starts with the magic.
    for magic in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf"):
        idx = data.find(magic)
        while idx != -1:
            try:
                return read_macho(data, idx)
            except ValueError:
                idx = data.find(magic, idx + 4)
    raise ValueError("no Mach-O found in input")


def sections(macho: bytes, order: str) -> dict[tuple[str, str], tuple[int, int]]:
    """Map (segment, section) -> (file offset, size) for a 64-bit Mach-O."""
    if len(macho) < 32:
        raise ValueError("truncated Mach-O header")
    _magic, _cpu, _sub, filetype, ncmds, sizeofcmds, _flags, _res = struct.unpack_from(
        order + "IiIIIIII", macho, 0
    )
    if filetype not in (MH_EXECUTE, MH_KEXT_BUNDLE, MH_FILESET):
        raise ValueError(f"unexpected Mach-O filetype {filetype}")
    out: dict[tuple[str, str], tuple[int, int]] = {}
    off = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from(order + "II", macho, off)
        if cmdsize < 8:
            break
        if cmd == LC_SEGMENT_64:
            segname = macho[off + 8 : off + 24].split(b"\0")[0].decode("ascii", "replace")
            nsects = struct.unpack_from(order + "I", macho, off + 64)[0]
            soff = off + 72
            for _s in range(nsects):
                sectname = macho[soff : soff + 16].split(b"\0")[0].decode("ascii", "replace")
                size = struct.unpack_from(order + "Q", macho, soff + 40)[0]
                foff = struct.unpack_from(order + "I", macho, soff + 48)[0]
                out[(segname, sectname)] = (foff, size)
                soff += 80
        off += cmdsize
    return out


def normalise_plist(text: str) -> str:
    """Strip Apple's object ids and repair the empty/self-closing scalars."""
    text = re.sub(r"<(\w+)\s[^>]*/>", r"<\1/>", text)
    text = re.sub(r"<(\w+)\s[^>]*>", r"<\1>", text)
    text = re.sub(r"<integer\s*/>", "<integer>0</integer>", text)
    text = re.sub(r"<integer>\s*</integer>", "<integer>0</integer>", text)
    text = re.sub(r"<data>\s*</data>", "<data></data>", text)
    return text


def prelink_index(macho: bytes, order: str) -> list[dict]:
    sect = sections(macho, order)
    key = ("__PRELINK_INFO", "__info")
    if key not in sect:
        raise SystemExit(
            "no __PRELINK_INFO,__info: this kernel has no prelink index "
            "(a hand-built kernel, not an Apple kernelcache)"
        )
    foff, size = sect[key]
    blob = macho[foff : foff + size]
    start = blob.find(b"<dict>")
    if start < 0:
        raise SystemExit("prelink section has no plist text")
    text = normalise_plist(blob[start:].decode("utf-8", "replace"))
    body_end = text.rfind("</array>")
    if body_end < 0:
        raise SystemExit("prelink plist has no terminal array")
    dict_end = text.find("</dict>", body_end)
    body = text[: dict_end + len("</dict>")]
    doc = f'<?xml version="1.0"?><plist version="1.0">{body}</plist>'
    plist = plistlib.loads(doc.encode())
    return plist["_PrelinkInfoDictionary"]


def closure(root: str, index: dict[str, dict]) -> tuple[list[str], list[str]]:
    seen: set[str] = set()
    stack = [root]
    missing: set[str] = set()
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        entry = index.get(cur)
        if entry is None:
            missing.add(cur)
            continue
        for dep in entry.get("OSBundleLibraries") or {}:
            if dep not in seen:
                stack.append(dep)
    return sorted(seen), sorted(missing)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kernelcache", type=Path)
    ap.add_argument("--kext", default="com.apple.iokit.IOGPUFamily")
    ap.add_argument("--list", action="store_true", help="print every identifier")
    ap.add_argument("--json", type=Path, help="write the full index summary here")
    args = ap.parse_args()

    data = args.kernelcache.read_bytes()
    macho = find_macho(data)
    order = "<" if struct.unpack_from("<I", macho, 0)[0] == MACHO64 else ">"
    entries = prelink_index(macho, order)
    index = {e.get("CFBundleIdentifier", "?"): e for e in entries}

    print(f"kernelcache : {args.kernelcache}")
    print(f"kexts       : {len(entries)} ({len(index)} unique identifiers)")

    if args.list:
        for ident in sorted(index):
            print("   ", ident)

    hit = index.get(args.kext)
    if hit is None:
        print(f"{args.kext}: NOT PRELINKED")
        return 1

    print(f"{args.kext}: present")
    for field in ("CFBundleVersion", "CFBundleExecutable", "OSBundleRequired"):
        if hit.get(field) is not None:
            print(f"    {field:22s} {hit[field]}")
    libs = hit.get("OSBundleLibraries") or {}
    print(f"    libraries ({len(libs)}):")
    for dep, ver in sorted(libs.items()):
        mark = "kpi" if dep.startswith(KPI_PREFIX) else "kext"
        print(f"        {mark}  {dep} >= {ver}")

    names, missing = closure(args.kext, index)
    real = [n for n in names if not n.startswith(KPI_PREFIX)]
    print(f"    closure: {len(names)} ({len(real)} real kexts, "
          f"{len(names) - len(real)} kpi), missing: {missing or 'none'}")
    for name in real:
        entry = index.get(name, {})
        print(f"        {name}  {entry.get('CFBundleVersion', '?')}")

    if args.json:
        summary = {
            "kexts": len(entries),
            "target": args.kext,
            "version": hit.get("CFBundleVersion"),
            "libraries": libs,
            "closure": names,
            "closure_real": real,
            "missing": missing,
        }
        args.json.write_text(json.dumps(summary, indent=2) + "\n")
        print(f"    wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
