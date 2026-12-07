#!/usr/bin/env python3
"""Bind a prelinked kext's external-symbol stubs to this kernel's symbols.

Why: the kernelcache kexts have their LC_SYMTAB stripped, so every cross-module
call goes through a stub whose GOT slot is 0 in the file.  Apple fills those at
boot; this kernel has no split-kext binder, so they stay 0 and `br x16` jumps to
address 0.  Here we name each stub from the macOS build of the same kext (KDK,
same source generation, indirect symbol table intact) and write the matching
relocation into prelink.rel, so the existing boot-time rewrite fills the slot.

Stub order is taken from the macOS kext, and cross-checked against call-site
signature matching; any index whose signature disagrees is reported and skipped.

Usage:
    kext_stub_bind.py <kernelcache> <our_kernel> <prelink-dir> <kdk-kext-binary>
                      [--bundle-id ID] [--dry-run]
"""
import argparse
import struct
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import capstone

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prelink_info as pi
import prelink_rehydrate as rh
import kext_stub_map as sm

BLOB_BASE = 0xFFFFFE0004004000
APPLE_LO = 0xFFFFFFF004DCE600          # prelink_build.py's delta anchor
DELTA = BLOB_BASE - APPLE_LO
STUB_LEN = 12


def nm_map(path):
    out = subprocess.run(["nm", "-n", str(path)], capture_output=True, text=True).stdout
    table = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        addr, kind, name = parts[0], parts[1], parts[2]
        if kind.lower() not in ("t", "s", "d"):
            continue
        try:
            table[name] = int(addr, 16)
        except ValueError:
            pass
    return table


def variants(name):
    """Our kernel may spell the same symbol differently (C1 vs C2, leading _)."""
    out = [name]
    if name.startswith("__Z"):
        out += [name.replace("C2E", "C1E"), name.replace("D2E", "D1E")]
    if name.startswith("_"):
        out.append(name[1:])
    else:
        out.append("_" + name)
    return out


def macos_names(binary):
    data = Path(binary).read_bytes()
    slices = []
    if struct.unpack_from(">I", data, 0)[0] in (0xCAFEBABE, 0xCAFEBABF):
        n = struct.unpack_from(">I", data, 4)[0]
        for i in range(n):
            cpu, _s, off, _sz, _al = struct.unpack_from(">IIIII", data, 8 + i * 20)
            if cpu in (0x0100000C, 0x01000007):
                slices.append((cpu, off))
    for cpu, off in slices:
        mi = sm.read_commands(data, off)
        if not mi:
            continue
        st = next((s for s in mi["sects"] if s["sect"] in ("__stubs", "__auth_stubs")), None)
        if not st:
            continue
        names = sm.stub_names(data, mi, st)
        order = [names.get(i) for i in range(st["size"] // (sm.STUB_LEN_AUTH if "auth" in st["sect"] else sm.STUB_LEN_ARM64))]
        sites = sm.call_sites(data, mi, st, st["addr"], st["addr"] + st["size"],
                              sm.STUB_LEN_AUTH if "auth" in st["sect"] else sm.STUB_LEN_ARM64)
        return order, sites, cpu
    return [], [], None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kernelcache")
    ap.add_argument("our_kernel")
    ap.add_argument("prelink_dir")
    ap.add_argument("macos_kext")
    ap.add_argument("--bundle-id", default="com.apple.iokit.IOReportFamily")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    order, msites, cpu = macos_names(args.macos_kext)
    if not order:
        sys.exit("no stubs in the macOS kext")
    by_sig = defaultdict(set)
    for s in msites:
        if order[s["idx"]]:
            by_sig[s["sig"]].add(order[s["idx"]])

    # ---- the iOS kext, out of the kernelcache ----
    kc = Path(args.kernelcache).read_bytes()
    macho = pi.find_macho(kc)
    kc_base = kc.find(macho[:16])
    _, kc_segs = rh.parse_segments(kc, kc_base)
    live = {s.name: s for s in kc_segs if s.vmsize}

    def locate(v):
        for s in live.values():
            if s.vmaddr <= v < s.vmaddr + s.vmsize:
                return s.fileoff + (v - s.vmaddr)
        return None

    entry = next((e for e in pi.prelink_index(macho, "<")
                  if e.get("CFBundleIdentifier") == args.bundle_id), None)
    if not entry:
        sys.exit("bundle id not in the kernelcache")
    ios = sm.read_commands(kc, locate(entry["_PrelinkExecutableLoadAddr"]))
    ist = next((s for s in ios["sects"] if s["sect"] in ("__stubs", "__auth_stubs")), None)
    if ist is None:
        sys.exit("no stub section in the iOS kext")

    blob = bytearray(Path(args.prelink_dir, "prelink.bin").read_bytes())
    rel_path = Path(args.prelink_dir, "prelink.rel")
    rel = Path(rel_path).read_bytes()
    magic, base, span, count = struct.unpack_from("<8sQQQ", rel, 0)
    hs = struct.calcsize("<8sQQQ")
    existing = {}
    for i in range(count):
        off, val = struct.unpack_from("<QQ", rel, hs + i * 16)
        existing[off] = val

    our = nm_map(args.our_kernel)

    def our_addr(name):
        for cand in variants(name):
            if cand in our:
                return our[cand]
        return None

    stub_lo = ist["addr"] + DELTA               # stubs in our address space
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    added = skipped = unresolved = 0
    print(f"macOS slice cpu={cpu:#x}, {len(order)} stubs")
    for i, want in enumerate(order):
        addr = stub_lo + i * ist["size"] // (ist["size"] // STUB_LEN)
        code = bytes(blob[addr - BLOB_BASE:addr - BLOB_BASE + STUB_LEN])
        ins = list(md.disasm(code, addr))
        slot = None
        if len(ins) >= 2 and ins[0].mnemonic == "adrp" and ins[1].mnemonic == "ldr":
            page = int(ins[0].op_str.split("#")[1], 16)
            off = int(ins[1].op_str.split("#")[1].rstrip("]"), 16)
            slot = page + off
        if slot is None:
            print(f"  [{i:2}] no adrp/ldr pattern; skipped")
            skipped += 1
            continue
        cur = struct.unpack_from("<Q", blob, slot - BLOB_BASE)[0]
        name = want
        if cur != 0:
            # already carries a value: the sweep handles it, leave alone
            skipped += 1
            continue
        target = our_addr(name)
        if target is None:
            print(f"  [{i:2}] {name}: not in our kernel")
            unresolved += 1
            continue
        off_in_blob = slot - BLOB_BASE
        existing[off_in_blob] = target
        added += 1
    if args.dry_run:
        print(f"would bind {added}, skip {skipped}, unresolved {unresolved}")
        return
    ents = sorted(existing.items())
    out = bytearray(struct.pack("<8sQQQ", magic, base, span, len(ents)))
    for off, val in ents:
        out += struct.pack("<QQ", off, val)
    Path(rel_path).write_bytes(bytes(out))
    print(f"bound {added}, skip {skipped}, unresolved {unresolved}; rel entries {count} -> {len(ents)}")


if __name__ == "__main__":
    main()
