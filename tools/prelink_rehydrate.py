#!/usr/bin/env python3
"""Rehydrate the prelinked kexts out of an iOS kernelcache and check them.

The kernelcache is not a container of kext files: the prelinker folded every
kext's segments into shared __PRELINK_TEXT / __PLK_TEXT_EXEC / __PLK_DATA_CONST
/ __PRELINK_DATA segments.  A kext survives only as its Mach-O header (at
_PrelinkExecutableLoadAddr) plus a load-command table whose LC_SEGMENT vmaddr
values are the addresses those bytes now live at.

That is enough to get each kext back without guessing: for every LC_SEGMENT,
find the kernel segment that contains its vmaddr and read vmsize bytes from
there.  The section fileoff values in the kext header are *stale* (they point
into the pre-merge layout) - this tool reports them instead of trusting them,
because trusting them is how the first prototype read instructions as if they
were GOT entries.

    tools/prelink_rehydrate.py <kernelcache> [--closure-of BUNDLE_ID] [--json OUT]

Only reads: no files are written except the optional JSON report.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prelink_info as pi  # noqa: E402  (plist parsing only)

MH_MAGIC_64 = 0xFEEDFACF
MH_KEXT_BUNDLE = 0xB
LC_SEGMENT_64 = 0x19


class Segment:
    __slots__ = ("name", "vmaddr", "vmsize", "fileoff", "filesize", "sections")

    def __init__(self, name, vmaddr, vmsize, fileoff, filesize):
        self.name = name
        self.vmaddr = vmaddr
        self.vmsize = vmsize
        self.fileoff = fileoff
        self.filesize = filesize
        self.sections = []  # (sectname, addr, size, offset)


def parse_segments(buf, base):
    """Parse the Mach-O at `base` and return (filetype, segments)."""
    magic, cputype, _, filetype, ncmds, _ = struct.unpack_from("<IiiIII", buf, base)
    if magic != MH_MAGIC_64:
        raise ValueError(f"no Mach-O at {base:#x} (magic {magic:#x})")
    off = base + 32
    segs = []
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", buf, off)
        if cmd == LC_SEGMENT_64:
            name = buf[off + 8:off + 24].split(b"\0")[0].decode(errors="replace")
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", buf, off + 24)
            seg = Segment(name, vmaddr, vmsize, fileoff, filesize)
            nsects = struct.unpack_from("<I", buf, off + 64)[0]
            for s in range(nsects):
                so = off + 72 + s * 80
                sectname = buf[so:so + 16].split(b"\0")[0].decode(errors="replace")
                addr, size, offset = struct.unpack_from("<QQI", buf, so + 32)
                seg.sections.append((sectname, addr, size, offset))
            segs.append(seg)
        off += cmdsize
    return filetype, segs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kernelcache")
    ap.add_argument("--closure-of", default="com.apple.iokit.IOGPUFamily")
    ap.add_argument("--all", action="store_true", help="every kext, not just the closure")
    ap.add_argument("--json", help="write the full report here")
    args = ap.parse_args()

    buf = Path(args.kernelcache).read_bytes()
    # prelink_info.find_macho() hands back the Mach-O slice, not its offset.
    macho = pi.find_macho(buf)
    kc_base = buf.find(macho[:16])
    if kc_base < 0:
        sys.exit("could not locate the Mach-O inside the kernelcache")
    _, kc_segs = parse_segments(buf, kc_base)
    live = [s for s in kc_segs if s.vmsize]
    print(f"kernelcache: {len(buf)} bytes, Mach-O at {kc_base:#x}, "
          f"{len(live)} non-empty segments")

    def locate(vmaddr):
        for s in live:
            if s.vmaddr <= vmaddr < s.vmaddr + s.vmsize:
                return s, s.fileoff + (vmaddr - s.vmaddr)
        return None, None

    entries = pi.prelink_index(macho, "<")
    ids = {e.get("CFBundleIdentifier"): e for e in entries}
    if args.all:
        wanted = [e for e in entries if e.get("_PrelinkExecutableLoadAddr")]
    else:
        names, _missing = pi.closure(args.closure_of, ids)
        wanted = [ids[n] for n in names if n in ids and
                  "_PrelinkExecutableLoadAddr" in ids[n]]

    print(f"rehydrating {len(wanted)} kext(s)\n")
    rows = []
    for e in wanted:
        bundle = e.get("CFBundleIdentifier")
        load = e["_PrelinkExecutableLoadAddr"]
        hdr_off = locate(load)[1]
        row = {"bundle": bundle, "version": e.get("CFBundleVersion"),
               "load": load, "header_off": hdr_off, "segments": [],
               "problems": []}
        if hdr_off is None:
            row["problems"].append("header address not inside any kernel segment")
            rows.append(row)
            continue
        try:
            filetype, ksegs = parse_segments(buf, hdr_off)
        except ValueError as exc:
            row["problems"].append(str(exc))
            rows.append(row)
            continue
        if filetype != MH_KEXT_BUNDLE:
            row["problems"].append(f"filetype {filetype} is not a kext bundle")

        total = 0
        for s in ksegs:
            info = {"name": s.name, "vmaddr": s.vmaddr, "vmsize": s.vmsize,
                    "sections": [x[0] for x in s.sections]}
            if s.vmsize == 0:
                info["where"] = "empty"
                row["segments"].append(info)
                continue
            if s.vmaddr == 0:
                # kpi pseudo-kexts carry a __LINKEDIT placeholder at address 0;
                # they have no code to rehydrate.
                info["where"] = "placeholder"
                row["segments"].append(info)
                continue
            host, foff = locate(s.vmaddr)
            if foff is None:
                info["where"] = "MISSING"
                row["problems"].append(f"segment {s.name} at {s.vmaddr:#x} unmapped")
                row["segments"].append(info)
                continue
            if s.vmaddr + s.vmsize > host.vmaddr + host.vmsize:
                row["problems"].append(f"segment {s.name} runs past {host.name}")
            blob = buf[foff:foff + s.vmsize]
            info["where"] = host.name
            info["file_off"] = foff
            info["nonzero"] = sum(1 for b in blob if b)
            total += s.vmsize
            # 节必须落在自己的段内；fileoff 只报告不采信
            for sectname, addr, size, offset in s.sections:
                if size and not (s.vmaddr <= addr and addr + size <= s.vmaddr + s.vmsize):
                    row["problems"].append(f"{s.name},{sectname} section outside segment")
                expected = offset
                actual = (locate(addr)[1] or 0) - foff if locate(addr)[1] else None
                if size and actual is not None and expected != actual:
                    info.setdefault("stale_sections", []).append(
                        f"{sectname}: header says +{expected:#x}, really +{actual:#x}")
            row["segments"].append(info)
        row["extent"] = total

        # __text 至少要有指令，且不是整段零
        text = next((x for s in ksegs for x in s.sections
                     if s.name == "__TEXT_EXEC" and x[0] == "__text"), None)
        if text:
            _, addr, size, _ = text
            foff = locate(addr)[1]
            if foff and size >= 4:
                first = struct.unpack_from("<I", buf, foff)[0]
                row["text_first_insn"] = f"{first:#010x}"
                if first == 0:
                    row["problems"].append("__text starts with a zero word")
        rows.append(row)

    ok = [r for r in rows if not r["problems"]]
    print(f"{'kext':52s} {'ver':>10s} {'bytes':>8s}  seg  status")
    for r in rows:
        segs = sum(1 for s in r["segments"] if s.get("vmsize"))
        status = "ok" if not r["problems"] else f"{len(r['problems'])} problem(s)"
        print(f"{r['bundle'][:52]:52s} {str(r.get('version') or '-'):>10s} "
              f"{r.get('extent', 0):8d}  {segs:3d}  {status}")
    for r in rows:
        for p in r["problems"]:
            print(f"  !! {r['bundle']}: {p}")
    print(f"\n{len(ok)}/{len(rows)} clean")

    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1))
        print(f"report written to {args.json}")


if __name__ == "__main__":
    main()
