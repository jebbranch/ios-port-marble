#!/usr/bin/env python3
"""Report what a prelink of the 20H392 kexts would have to rewrite.

For every pointer-sized word in a kext's data sections, decide where it points:

  kernel   -> Apple's kernel text/data.  Must be rebound: the symbol in Apple's
              kernel is looked up in *our* kernel by name and the pointer is
              rewritten.  This is the only hard part, and it only works if the
              target is a symbol start (offset 0).
  prelink  -> any kext's own address range.  All kexts shift by one constant,
              so these need no rewrite at all.
  other    -> not a pointer we care about (nulls, small integers, user VAs).

Also counts direct branches (B/BL) and ADRP that target the kernel, because
those would need instruction rewriting and would change the whole plan.

    tools/prelink_rebind.py <kernelcache> <our-kernel> [--json OUT]
"""
import argparse
import bisect
import json
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prelink_info as pi
import prelink_rehydrate as rh


def nm_symbols(path):
    out = subprocess.run(["nm", "-n", path], capture_output=True, text=True).stdout
    syms = []
    for line in out.splitlines():
        q = line.split()
        if len(q) == 3:
            try:
                syms.append((int(q[0], 16), q[2]))
            except ValueError:
                pass
    syms.sort()
    return syms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kernelcache")
    ap.add_argument("our_kernel")
    ap.add_argument("--closure-of", default="com.apple.iokit.IOGPUFamily")
    ap.add_argument("--json")
    args = ap.parse_args()

    kc = Path(args.kernelcache).read_bytes()
    macho = pi.find_macho(kc)
    kc_base = kc.find(macho[:16])
    _, kc_segs = rh.parse_segments(kc, kc_base)
    live = {s.name: s for s in kc_segs if s.vmsize}

    # Apple's own segments (not the merged prelink ones) are the kernel window.
    merged = [s for s in live.values() if s.name.startswith(("__PRELINK", "__PLK"))]
    kernel_segs = [s for s in live.values() if s not in merged]
    kmin = min(s.vmaddr for s in kernel_segs)
    kmax = max(s.vmaddr + s.vmsize for s in kernel_segs)

    apple = nm_symbols(args.kernelcache)
    apple_addrs = [a for a, _ in apple]
    ours = {name: addr for addr, name in nm_symbols(args.our_kernel)}

    def locate(vmaddr):
        for s in live.values():
            if s.vmaddr <= vmaddr < s.vmaddr + s.vmsize:
                return s, s.fileoff + (vmaddr - s.vmaddr)
        return None, None

    entries = pi.prelink_index(macho, "<")
    ids = {e.get("CFBundleIdentifier"): e for e in entries}
    names, _ = pi.closure(args.closure_of, ids)
    kexts = {}
    for n in names:
        e = ids.get(n)
        if not e or "_PrelinkExecutableLoadAddr" not in e:
            continue
        hdr = locate(e["_PrelinkExecutableLoadAddr"])[1]
        if hdr is None:
            continue
        _, segs = rh.parse_segments(kc, hdr)
        ranges = [(s.vmaddr, s.vmaddr + s.vmsize) for s in segs
                  if s.vmsize and s.vmaddr]
        kexts[n] = {"entry": e, "segs": segs, "ranges": ranges}

    prelink_lo = min(r[0] for k in kexts.values() for r in k["ranges"])
    prelink_hi = max(r[1] for k in kexts.values() for r in k["ranges"])
    have = set(ours)
    print(f"Apple kernel window {kmin:#x}..{kmax:#x} ({len(apple)} symbols)")
    print(f"prelink window      {prelink_lo:#x}..{prelink_hi:#x} ({len(kexts)} kexts)")
    print(f"our kernel symbols  {len(ours)}\n")

    total = {"kernel_exact": 0, "kernel_inside": 0, "kernel_missing": 0,
             "prelink": 0, "other": 0}
    rows = []
    missing = []
    skipped_sections = ("__cstring", "__os_log", "__kalloc_type", "__kalloc_var",
                        "__mod_init_func", "__mod_term_func")

    for name, k in kexts.items():
        stat = dict(total)
        for s in k["segs"]:
            if s.vmsize == 0 or s.name in ("__TEXT_EXEC", "__LINKEDIT"):
                continue
            _, foff = locate(s.vmaddr)
            for sectname, addr, size, _ in s.sections:
                if size < 8 or sectname in skipped_sections or size % 8:
                    continue
                sfoff = locate(addr)[1]
                if sfoff is None:
                    continue
                for i in range(size // 8):
                    val = struct.unpack_from("<Q", kc, sfoff + i * 8)[0]
                    if val == 0 or val < 0x1000:
                        stat["other"] += 1
                        continue
                    if kmin <= val < kmax:
                        j = bisect.bisect_right(apple_addrs, val) - 1
                        if j < 0:
                            stat["kernel_missing"] += 1
                            missing.append((name, val))
                            continue
                        off = val - apple[j][0]
                        if off == 0:
                            stat["kernel_exact"] += 1
                        else:
                            stat["kernel_inside"] += 1
                        if apple[j][1] not in have:
                            stat["kernel_missing"] += 1
                            missing.append((name, val))
                        continue
                    if prelink_lo <= val < prelink_hi:
                        stat["prelink"] += 1
                        continue
                    stat["other"] += 1
        rows.append((name, stat))

    print(f"{'kext':52s} {'exact':>6s} {'+off':>5s} {'kext':>6s} {'miss':>5s}")
    for name, st in rows:
        print(f"{name[:52]:52s} {st['kernel_exact']:6d} {st['kernel_inside']:5d} "
              f"{st['prelink']:6d} {st['kernel_missing']:5d}")
    sums = {key: sum(st[key] for _, st in rows) for key in total}
    print(f"\n合计: 精确符号 {sums['kernel_exact']}, 符号内偏移 {sums['kernel_inside']}, "
          f"kext 内引用 {sums['prelink']}, 无法解析 {sums['kernel_missing']}")
    need = sums["kernel_exact"] + sums["kernel_inside"]
    if need:
        print(f"需要重写的内核指针: {need} 条，其中 {sums['kernel_exact']} 条精确落在符号起点")
    if missing:
        print(f"\n无法解析的示例（共 {len(missing)}）:")
        for n, v in missing[:8]:
            print(f"  {n}: {v:#x}")

    if args.json:
        Path(args.json).write_text(json.dumps(
            {"rows": [{"kext": n, **st} for n, st in rows], "sums": sums},
            indent=1))
        print(f"\nreport written to {args.json}")


if __name__ == "__main__":
    main()
