#!/usr/bin/env python3
"""Recover the iOS kext's stub -> symbol table from a macOS kext of the same source.

The kernelcache kexts ship with LC_SYMTAB stripped, so a stub's GOT entry cannot
be named.  The macOS build of the same kext (KDK, same xnu generation) does keep
its symbol and indirect tables, and its code is compiled from the same source, so
the call sites line up.  This tool:

  1. parses the iOS kext out of the kernelcache, finds every `bl` that lands in
     its __stubs section, and builds a signature from the instructions leading
     into the call;
  2. does the same for the macOS kext, where each stub is named through
     LC_DYSYMTAB's indirect symbol table;
  3. pairs call sites by signature and prints stub index -> symbol name.

Usage:
    kext_stub_map.py <kernelcache> <apple-kext-binary> [--bundle-id ID]
"""
import argparse
import struct
import sys
from collections import defaultdict
from pathlib import Path

import capstone

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prelink_info as pi
import prelink_rehydrate as rh

SEG, SECT = 0x19, 0x1A
STUB_LEN_ARM64 = 12     # adrp/ldr/br
STUB_LEN_AUTH = 16      # arm64e auth stub


def read_commands(data: bytes, base: int):
    """Return (segments, symbols, indirect, sections) for a Mach-O at `base`."""
    magic = struct.unpack_from("<I", data, base)[0]
    if magic != 0xFEEDFACF:
        return None
    ncmds = struct.unpack_from("<I", data, base + 16)[0]
    off = base + 32
    segs, sects = [], []
    symtab = dysym = None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, off)
        if cmd == SEG:
            name = data[off + 8:off + 24].split(b"\0")[0].decode()
            vmaddr, vmsize = struct.unpack_from("<QQ", data, off + 24)
            nsects = struct.unpack_from("<I", data, off + 64)[0]
            s_off = off + 72
            for _s in range(nsects):
                sect = data[s_off:s_off + 16].split(b"\0")[0].decode()
                addr, s_size = struct.unpack_from("<QQ", data, s_off + 32)
                hdr_off, align = struct.unpack_from("<II", data, s_off + 48)
                flags, res1 = struct.unpack_from("<II", data, s_off + 64)
                sects.append({"seg": name, "sect": sect, "addr": addr, "size": s_size,
                              "header_off": hdr_off, "flags": flags, "res1": res1})
                s_off += 80
            segs.append({"name": name, "vmaddr": vmaddr, "vmsize": vmsize, "sects": []})
        elif cmd == 0x2:
            symtab = struct.unpack_from("<IIII", data, off + 8)
        elif cmd == 0xB:
            dysym = struct.unpack_from("<" + "I" * 18, data, off + 8)
        off += size
    return {"segs": segs, "sects": sects, "symtab": symtab, "dysym": dysym, "base": base}


def symbol_name(data: bytes, mi, index: int) -> str:
    symtab = mi["symtab"]
    if not symtab or symtab[1] == 0 or index >= symtab[1]:
        return None
    symoff, _nsyms, stroff, _strsize = symtab
    strx = struct.unpack_from("<I", data, mi["base"] + symoff + index * 16)[0]
    return data[mi["base"] + stroff + strx:].split(b"\0")[0].decode("utf-8", "replace")


def stub_names(data: bytes, mi, stubs_sect):
    """stub index -> symbol name, via the indirect symbol table."""
    dysym = mi["dysym"]
    if not dysym:
        return {}
    ind_off, ind_count = dysym[12], dysym[13]
    out = {}
    stub_len = STUB_LEN_AUTH if "auth" in stubs_sect["sect"] else STUB_LEN_ARM64
    count = stubs_sect["size"] // stub_len
    for i in range(count):
        idx = struct.unpack_from("<I", data, mi["base"] + ind_off + (stubs_sect["res1"] + i) * 4)[0]
        if idx & 0xC0000000 or idx >= (mi["symtab"][1] if mi["symtab"] else 0):
            out[i] = None
            continue
        out[i] = symbol_name(data, mi, idx)
    return out


def code_range(mi):
    for s in mi["sects"]:
        if s["sect"] in ("__text", "__TEXT_EXEC") and s["size"]:
            return s
    return None


def call_sites(data: bytes, mi, stubs_sect, stubs_lo, stubs_hi, stub_len, window=6):
    """Every `bl` into the stub section, with a mnemonic signature of the lead-in."""
    sect = code_range(mi)
    if sect is None:
        return []
    # section offsets are relative to the Mach-O (or fat slice) start
    start = mi["base"] + sect["header_off"]
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    insns = list(md.disasm(data[start:start + sect["size"]], sect["addr"]))
    sites = []
    for i, ins in enumerate(insns):
        if ins.mnemonic != "bl":
            continue
        try:
            tgt = int(ins.op_str.split("#")[1], 16)
        except (IndexError, ValueError):
            continue
        if not (stubs_lo <= tgt < stubs_hi):
            continue
        idx = (tgt - stubs_lo) // stub_len
        sig = tuple(x.mnemonic for x in insns[max(0, i - window):i])
        sites.append({"idx": idx, "sig": sig, "addr": ins.address})
    return sites


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kernelcache")
    ap.add_argument("apple_kext")
    ap.add_argument("--bundle-id", default="com.apple.iokit.IOReportFamily")
    args = ap.parse_args()

    kc = Path(args.kernelcache).read_bytes()
    macho = pi.find_macho(kc)
    kc_base = kc.find(macho[:16])
    _, kc_segs = rh.parse_segments(kc, kc_base)
    live = {s.name: s for s in kc_segs if s.vmsize}

    def locate(vmaddr):
        for s in live.values():
            if s.vmaddr <= vmaddr < s.vmaddr + s.vmsize:
                return s.fileoff + (vmaddr - s.vmaddr)
        return None

    entry = None
    for e in pi.prelink_index(macho, "<"):
        if e.get("CFBundleIdentifier") == args.bundle_id:
            entry = e
            break
    if not entry:
        sys.exit("bundle id not in the kernelcache index")
    ios_base = locate(entry["_PrelinkExecutableLoadAddr"])
    ios = read_commands(kc, ios_base)
    ios_stubs = next((s for s in ios["sects"] if s["sect"] in ("__stubs", "__auth_stubs")), None)
    if ios_stubs is None:
        sys.exit("iOS kext has no stub section")
    ios_len = STUB_LEN_AUTH if "auth" in ios_stubs["sect"] else STUB_LEN_ARM64
    ios_sites = call_sites(kc, ios, ios_stubs, ios_stubs["addr"],
                           ios_stubs["addr"] + ios_stubs["size"], ios_len)

    mac = Path(args.apple_kext).read_bytes()
    slices = []
    if struct.unpack_from(">I", mac, 0)[0] in (0xCAFEBABE, 0xCAFEBABF):
        n = struct.unpack_from(">I", mac, 4)[0]
        for i in range(n):
            cpu, _sub, off, _size, _align = struct.unpack_from(">IIIII", mac, 8 + i * 20)
            slices.append((cpu, off))
    else:
        slices.append((0, 0))
    macs = []
    for cpu, off in slices:
        mi = read_commands(mac, off)
        if not mi:
            continue
        st = next((s for s in mi["sects"] if s["sect"] in ("__stubs", "__auth_stubs")), None)
        if st is None:
            continue
        length = STUB_LEN_AUTH if "auth" in st["sect"] else STUB_LEN_ARM64
        names = stub_names(mac, mi, st)
        sites = call_sites(mac, mi, st, st["addr"], st["addr"] + st["size"], length)
        macs.append({"cpu": cpu, "names": names, "sites": sites,
                     "stub_count": st["size"] // length})
        print(f"macOS slice cpu={cpu:#x}: {st['size'] // length} stubs, "
              f"{len(sites)} call sites, {sum(1 for v in names.values() if v)} named")

    # signature -> macOS stub symbol (only keep unambiguous ones)
    by_sig = defaultdict(set)
    for m in macs:
        for s in m["sites"]:
            nm = m["names"].get(s["idx"])
            if nm:
                by_sig[s["sig"]].add(nm)

    print(f"\niOS: {len(ios_sites)} call sites over {ios_stubs['size'] // ios_len} stubs")
    resolved = {}
    for s in ios_sites:
        cand = by_sig.get(s["sig"])
        if cand and len(cand) == 1:
            resolved.setdefault(s["idx"], set()).add(next(iter(cand)))

    for idx in range(ios_stubs["size"] // ios_len):
        hits = resolved.get(idx)
        name = sorted(hits)[0] if hits and len(hits) == 1 else (
            "AMBIGUOUS " + ",".join(sorted(hits)) if hits else "UNRESOLVED")
        print(f"  stub {idx:2}: {name}")


if __name__ == "__main__":
    main()
