#!/usr/bin/env python3
"""Build the prelink blob and its rebind table from a 20H392 kernelcache.

Route A: rather than relinking the kernel to grow its zero-sized __PRELINK_*
segments, the kext images travel in the RAMDisk and the kernel maps them into
the reserved gap at boot.  The gap already exists - __PRELINK_TEXT is declared
at 0xfffffe0004004000, immediately below __TEXT at 0xfffffe0007004000 - so all
kexts shift by one constant and every kext-to-kext pointer stays valid.

Two outputs:

  prelink.bin   the kext images, placed at (apple_address + delta)
  prelink.rel   magic, blob base, span, then {offset, value} per pointer that
                must be rewritten.  `value` is the address of the same symbol in
                *our* kernel (link-time); the kernel adds its own slide.

The tool refuses to write anything if a kext would land outside the gap, if a
kernel pointer has no symbol in our kernel, or if any rewritten word does not
currently hold the Apple address it claims to.
"""
import argparse
import os
import bisect
import struct
import subprocess
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prelink_info as pi
import prelink_rehydrate as rh
import prelink_rebind as rb

BLOB_BASE = 0xFFFFFE0004004000      # address of the __PRELINK_TEXT placeholder
KERNEL_TEXT = 0xFFFFFE0007004000    # our kernel's __TEXT, the gap's ceiling
MAGIC = b"SWPKR1\0\0"


_ELEM = None


def inline_objects(text):
    """Turn Apple's ID/IDREF sharing into a self-contained plist.

    Only scalars are shared this way (string/integer/data/...), and they never
    contain child elements, so this works on scalars directly - matching whole
    <dict> blocks would swallow the definitions nested inside them.  Every
    IDREF is replaced by the value it pointed at, then all attributes are
    dropped, which is what plistlib and OSUnserializeXML both accept.
    """
    import re
    scalar = re.compile(r"<(?P<tag>string|integer|data|real|true|false)"
                        r"(?P<attrs>[^>]*?)(?:/>|>(?P<body>.*?)</(?P=tag)>)", re.S)

    objects = {}
    for m in scalar.finditer(text):
        ident = re.search(r'\bID="(\d+)"', m.group("attrs"))
        if ident:
            objects[ident.group(1)] = "" if m.group("body") is None else m.group("body")

    def repl(m):
        attrs = m.group("attrs")
        ref = re.search(r'\bIDREF="(\d+)"', attrs)
        tag = m.group("tag")
        if ref:
            if ref.group(1) not in objects:
                raise SystemExit(f"refusing: dangling IDREF {ref.group(1)} in the plist")
            return "<%s>%s</%s>" % (tag, objects[ref.group(1)], tag)
        body = m.group("body")
        return "<%s/>" % tag if body is None else "<%s>%s</%s>" % (tag, body, tag)

    text = scalar.sub(repl, text)
    if "IDREF" in text:
        raise SystemExit("refusing: plist still has IDREF after inlining")
    return text


CODELESS_LOAD_ADDR = 0x7fffffffffffffff   # kOSKextCodelessKextLoadAddr


# Bundle ids that are already linked into our kernel as builtin kexts.  Their
# kmod_info is registered by the kernel itself, so listing them again either
# duplicates a class (IOSurfaceRootUserClient) or, if made codeless, crashes in
# OSKext::loadExecutable on a NULL kmod_info.  Drop the entry and let the
# dependency resolve against the builtin copy.
DROP_BUILTIN = {
    "com.apple.iokit.IOSurface",
    # Security kexts: AppleImage4 panics on a policy this kernel's MARBLE AMFI
    # does not have, and AppleMobileFileIntegrity is its dependent.  Dropping
    # both keeps IOGPUFamily loadable; its AMFI calls resolve to kernel exports.
    "com.apple.security.AppleImage4",
    "com.apple.driver.AppleMobileFileIntegrity",
    # Families our kernel already builds in.  The USB device closure reaches
    # them through IOAccessoryManager -> AppleOnboardSerial, and registering
    # Apple's copy duplicates a class the kernel has: IOHIDEventService
    # panicked, and IONetworkingFamily carries IONetworkInterface /
    # IONetworkStackUserClient, which our Wi-Fi shim defines itself.
    "com.apple.iokit.IOHIDFamily",
    "com.apple.iokit.IONetworkingFamily",
    "com.apple.iokit.IOSkywalkFamily",
}

DROP_LIBS = set(DROP_BUILTIN)   # dependency edges that no longer have an entry


def _as_codeless(entry):
    """Rewrite a pseudo-kext entry so OSKext registers it without an image.

    Apple ships com.apple.kpi.* as pseudo kexts: identifiers, versions and
    OSBundleLibraries, but their "executable" lives in the kernel image, not in
    the region we map.  XNU has a sentinel for exactly this case - a load
    address of kOSKextCodelessKextLoadAddr makes OSKext skip the OSData wrapper
    entirely (OSKext.cpp:1973), which is what we need: the library resolves, and
    nothing tries to read or free memory that does not exist.
    """
    import re
    for key, value in (("_PrelinkExecutableLoadAddr", "0x%x" % CODELESS_LOAD_ADDR),
                       ("_PrelinkExecutableSourceAddr", "0x%x" % CODELESS_LOAD_ADDR),
                       ("_PrelinkExecutableSize", "0x0"),
                       ("_PrelinkKmodInfo", "0x0")):
        pat = r"(<key>%s</key><integer>)[^<]*(</integer>)" % key
        entry = re.sub(pat, lambda m: m.group(1) + value + m.group(2), entry, count=1)
    return entry


def _strip_libs(entry, ids):
    """Remove OSBundleLibraries edges to kexts we deliberately do not ship."""
    for ident in ids:
        pat = (r"<key>%s</key>\s*<string>[^<]*</string>" % re.escape(ident))
        entry = re.sub(pat, "", entry)
    return entry


def keep_entries(text, keep):
    """Keep only the dicts in _PrelinkInfoDictionary whose identifier is kept."""
    import re
    anchor = "<key>_PrelinkInfoDictionary</key><array>"
    i = text.find(anchor)
    if i < 0:
        raise SystemExit("refusing: no _PrelinkInfoDictionary array in the plist")
    start = i + len(anchor)
    # the array's own </array>, not the first one in any nested array
    depth_arr = 1
    arr_end = None
    for m in re.finditer(r"</?array\b[^>]*>", text[start:]):
        tok = m.group(0)
        if tok.startswith("</"):
            depth_arr -= 1
            if depth_arr == 0:
                arr_end = start + m.start()
                break
        elif not tok.endswith("/>"):
            depth_arr += 1
    if arr_end is None:
        raise SystemExit("refusing: unterminated entry array in the plist")
    body = text[start:arr_end]

    entries = []
    depth = 0
    entry_start = None
    for m in re.finditer(r"</?dict\b[^>]*>", body):
        tok = m.group(0)
        if tok.startswith("</"):
            depth -= 1
            if depth == 0:
                entries.append(body[entry_start:m.end()])
        elif tok.endswith("/>"):
            # <dict/> is a complete, empty entry - not a nested open
            if depth == 0:
                entries.append(tok)
        else:
            if depth == 0:
                entry_start = m.start()
            depth += 1
    if depth != 0:
        raise SystemExit("refusing: unbalanced <dict> in the entry array")

    kept, dropped, codeless = [], [], 0
    for e in entries:
        ident = re.search(r"<key>CFBundleIdentifier</key><string>([^<]*)</string>", e)
        name = ident.group(1) if ident else "?"
        if name in keep:
            e = _strip_libs(e, DROP_LIBS)
            if name in DROP_BUILTIN:
                dropped.append(name)      # builtin already; see DROP_BUILTIN
            else:
                kept.append(e)
        elif name.startswith("com.apple.kpi."):
            # dependency provider, no image in our blob
            kept.append(_as_codeless(e))
            codeless += 1
        else:
            dropped.append(name)
    if not kept:
        raise SystemExit("refusing: pruning removed every entry")
    if len(kept) + len(dropped) != len(entries):
        raise SystemExit("refusing: entry accounting did not add up")
    print(f"plist: {len(entries)} entries -> kept {len(kept)} "
          f"({codeless} codeless kpi), dropped {len(dropped)} "
          f"(first dropped: {dropped[0] if dropped else '-'})")
    return text[:start] + "".join(kept) + text[arr_end:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kernelcache")
    ap.add_argument("our_kernel")
    ap.add_argument("--closure-of", default="com.apple.iokit.IOGPUFamily",
                    help="comma-separated bundle ids; the union of their closure is prelinked")
    ap.add_argument("--out-dir", default="out/prelink")
    args = ap.parse_args()

    kc = Path(args.kernelcache).read_bytes()
    macho = pi.find_macho(kc)
    kc_base = kc.find(macho[:16])
    _, kc_segs = rh.parse_segments(kc, kc_base)
    live = {s.name: s for s in kc_segs if s.vmsize}

    def locate(vmaddr):
        for s in live.values():
            if s.vmaddr <= vmaddr < s.vmaddr + s.vmsize:
                return s, s.fileoff + (vmaddr - s.vmaddr)
        return None, None

    entries = pi.prelink_index(macho, "<")
    ids = {e.get("CFBundleIdentifier"): e for e in entries}
    names = []
    for root in args.closure_of.split(","):
        root = root.strip()
        if not root:
            continue
        got, _ = pi.closure(root, ids)
        for n in got:
            if n not in names:
                names.append(n)

    kexts = []
    for n in names:
        e = ids.get(n)
        if not e or "_PrelinkExecutableLoadAddr" not in e:
            continue
        hdr = locate(e["_PrelinkExecutableLoadAddr"])[1]
        if hdr is None:
            continue
        _, segs = rh.parse_segments(kc, hdr)
        ranges = [(s.vmaddr, s.vmaddr + s.vmsize) for s in segs if s.vmsize and s.vmaddr]
        if not ranges:            # kpi pseudo-kext
            continue
        kexts.append({"name": n, "entry": e, "segs": segs,
                      "lo": min(r[0] for r in ranges),
                      "hi": max(r[1] for r in ranges)})

    # Apple packs every kext's __TEXT, strings and __DATA_CONST into shared
    # pages: a kext's class-name string or superclass pointer can live inside a
    # neighbour's segment.  Copying only the closure's own segments leaves those
    # references zeroed (boot156: OSMetaClass got a NULL name and a function
    # pointer where a meta class was expected).  So move the whole prelink area
    # verbatim instead - it is exactly the gap the blob occupies.
    prelink_segs = [s for s in live.values()
                    if s.vmsize and (s.name.startswith("__PLK")
                                     or s.name in ("__PRELINK_TEXT", "__PRELINK_DATA"))]
    if not prelink_segs:
        sys.exit("refusing: no prelink segments in the kernelcache")
    lo = min(s.vmaddr for s in prelink_segs)
    hi = max(s.vmaddr + s.vmsize for s in prelink_segs)
    delta = BLOB_BASE - lo
    span = hi - lo
    print(f"{len(kexts)} kexts, whole prelink area {lo:#x}..{hi:#x} ({span} bytes)")
    print(f"delta {delta:+#x} -> blob {BLOB_BASE:#x}..{BLOB_BASE + span:#x}")
    if BLOB_BASE + span > KERNEL_TEXT:
        sys.exit(f"refusing: blob would run {BLOB_BASE + span - KERNEL_TEXT} bytes "
                 f"into __TEXT at {KERNEL_TEXT:#x}")

    blob = bytearray(span)
    placed = 0
    for s in prelink_segs:
        _, foff = locate(s.vmaddr)
        if foff is None:
            sys.exit(f"refusing: segment {s.name} unmapped")
        at = (s.vmaddr + delta) - BLOB_BASE
        if at < 0 or at + s.vmsize > len(blob):
            sys.exit(f"refusing: {s.name} at {s.vmaddr:#x} exceeds blob")
        blob[at:at + s.vmsize] = kc[foff:foff + s.vmsize]
        placed += s.vmsize
    print(f"placed {placed} bytes of prelink segments, "
          f"{sum(1 for b in blob if b)} non-zero bytes total")

    # 重写表：每条指针 → 我们内核里同名符号的地址
    our = {name: addr for addr, name in rb.nm_symbols(args.our_kernel)}
    apple = rb.nm_symbols(args.kernelcache)
    apple_addrs = [a for a, _ in apple]
    kernel_segs = [s for s in live.values()
                   if not s.name.startswith(("__PRELINK", "__PLK"))]
    kmin = min(s.vmaddr for s in kernel_segs)
    kmax = max(s.vmaddr + s.vmsize for s in kernel_segs)

    # Sweep the whole blob, 8-byte aligned, instead of walking kext sections.
    # Section walking misses arm64 literal pools that live inside __TEXT_EXEC -
    # exactly where boot143/#144 kept finding an Apple address (far 0x4dfc498).
    # Every stored absolute address has to move: kernel ones are re-resolved by
    # symbol name, in-region ones just ride the same delta.
    # Sweep the blob at 4-byte alignment, not 8.
    # kmod_info_t is #pragma pack(4) and its `address` field sits at offset
    # 156 - a pointer that is 4-byte but not 8-byte aligned.  boot143..#145 all
    # aborted in OSKext::isInFileset() dereferencing exactly that field
    # (kmod_info->address == 0xfffffff004dfc480), because the 8-byte sweep
    # could only see the two halves of it.
    # A 4-byte offset is only considered when neither neighbouring 8-byte
    # window already yielded a pointer: that keeps one patch from landing on
    # top of another.
    patches = []
    bad_value = bad_name = 0
    region_shifted = outside_blob = 0
    claimed = set()

    # per-segment intervals, not the kext's [lo,hi]: a split kext's __DATA_CONST
    # can sit megabytes away from its text, and [lo,hi] would then swallow
    # unrelated kexts in between.
    _raw = sorted((sg.vmaddr, sg.vmaddr + sg.vmsize) for k in kexts
                  for sg in k["segs"] if sg.vmsize and sg.vmaddr)
    closure_ranges = []
    for a, b in _raw:
        if closure_ranges and a <= closure_ranges[-1][1]:
            closure_ranges[-1] = (closure_ranges[-1][0], max(closure_ranges[-1][1], b))
        else:
            closure_ranges.append((a, b))
    closure_starts = [a for a, _ in closure_ranges]

    def in_closure(vaddr):
        j = bisect.bisect_right(closure_starts, vaddr) - 1
        return j >= 0 and vaddr < closure_ranges[j][1]

    def classify(val, vaddr):
        """-> ('k', new_addr) / ('r', shifted) / (None, 0)

        Only the closure is loaded, so a pointer inside some other kext that we
        cannot resolve is noise; one inside the closure is fatal.
        """
        nonlocal bad_value, bad_name, outside_blob
        if kmin <= val < kmax:
            j = bisect.bisect_right(apple_addrs, val) - 1
            if j < 0 or val != apple[j][0]:
                if in_closure(vaddr):
                    bad_value += 1
                return None, 0
            new = our.get(apple[j][1])
            if new is None:
                if in_closure(vaddr):
                    bad_name += 1
                    if os.environ.get("PRELINK_DEBUG_MISSING"):
                        print(f"  missing symbol: {apple[j][1]!r} at {vaddr:#x}")
                return None, 0
            return "k", new
        if lo <= val < hi:
            target = val + delta
            if not (BLOB_BASE <= target < BLOB_BASE + span):
                outside_blob += 1
                return None, 0
            return "r", target
        return None, 0

    for at in range(0, len(blob) - 8, 4):
        if at % 8:
            if (at - 4) in claimed or (at + 4) in claimed:
                continue
        val = struct.unpack_from("<Q", blob, at)[0]
        kind, newval = classify(val, at + lo)
        if kind is None:
            continue
        patches.append((at, newval))
        claimed.add(at)
        if kind == "r":
            region_shifted += 1

    print(f"patches {len(patches)} (uncatchable {bad_value}, no symbol in our kernel {bad_name}, "
          f"in-region shifted {region_shifted}, target outside blob {outside_blob})")
    if bad_value or bad_name or outside_blob:
        sys.exit("refusing: not every pointer could be resolved")

    # ---- kmod_info: make sure its four address fields move with everything else
    # kmod_info_t is #pragma pack(4), so `address`/`start`/`stop` sit at 4-byte
    # (not 8-byte) offsets; the sweep's "do not land next to an already claimed
    # word" rule can leave them untouched, and OSKext then reads an Apple address
    # and reports "module start pointer is outside of kext range" (boot155/156).
    # With the whole area copied verbatim the structs are in the right place, so
    # this only has to relocate the fields explicitly.
    KMOD_SIZE = 0xC4
    patched_at = {off for off, _ in patches}
    added = 0
    for k in kexts:
        addr = k["entry"].get("_PrelinkKmodInfo")
        if not addr:
            continue
        if not (lo <= addr < hi):
            continue
        base_off = (addr + delta) - BLOB_BASE
        for field in (0, 156, 180, 188):    # next, address, start, stop
            at = base_off + field
            if at in patched_at:
                continue
            v = struct.unpack_from("<Q", blob, at)[0]
            if lo <= v < hi:
                patches.append((at, v + delta))
                patched_at.add(at)
                added += 1
            elif kmin <= v < kmax:
                j = bisect.bisect_right(apple_addrs, v) - 1
                if j >= 0 and v == apple[j][0] and apple[j][1] in our:
                    patches.append((at, our[apple[j][1]]))
                    patched_at.add(at)
                    added += 1
    print(f"kmod_info fields relocated: {added} extra entries")

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    # ---- prelink.plist: Apple's __PRELINK_INFO, pruned and moved ----
    # Two problems with shipping Apple's index verbatim:
    #   1. it lists all 239 kexts while prelink.bin only holds the ones we
    #      rehydrated, so every other entry names an address with no data
    #      behind it - OSKext walks them in order and takes a translation
    #      fault on the first one (boot142: mDNSOffloadUserClient + 0x18);
    #   2. the text is Apple's serialised form: values are shared through
    #      ID="n" / IDREF="n", so deleting a dict can leave a dangling
    #      reference and silently turn a version string into "".
    # Resolve the references first, then prune, then shift what is left.
    plist_off, plist_size = pi.sections(macho, "<")[("__PRELINK_INFO", "__info")]
    plist = kc[plist_off:plist_off + plist_size].decode("utf-8", "replace")
    kext_ranges = [(k["lo"], k["hi"]) for k in kexts]
    kc_hi = hi
    our = {name: addr for addr, name in rb.nm_symbols(args.our_kernel)}

    plist = inline_objects(plist)
    plist = keep_entries(plist, {k["name"] for k in kexts})
    # the section is padded to its size with NULs; OSUnserializeXML stops at the
    # closing tag but a photo of the panic string is easier to read without them
    plist = plist.rstrip("\x00")
    if not plist.endswith("</dict>"):
        raise SystemExit("refusing: pruned plist does not end at </dict>")

    # 软下限：伪 kext（com.apple.kpi.*）的 load addr 比 13 个真 kext 还低一点。
    region_lo = 0xfffffff003000000

    def remap(match):
        value = int(match.group(1).decode(), 16)
        # 先看是不是内核符号：两个内核把同样的代码放在不同地址，只能按名字查。
        j = bisect.bisect_right(apple_addrs, value) - 1
        if j >= 0 and value == apple[j][0] and apple[j][1] in our:
            return b"0x%x" % our[apple[j][1]]
        # 其余落在 prelink 区内的，整体平移。区间上界放宽到整片区域：
        # kmod_info 之类的结构体没有符号，落在 13 个 kext 之外但仍在 prelink 区。
        if value >= region_lo:
            return b"0x%x" % (value + delta)
        plist_unresolved.append(value)
        return match.group(0)

    def val_in_kernel(v):
        return kmin <= v < kmax

    plist_unresolved = []
    import re as _re
    body = _re.sub(rb"0x(fffffff[0-9a-f]+)", remap, plist.encode("utf-8"))
    (out / "prelink.plist").write_bytes(body)
    print(f"wrote {out/'prelink.plist'} ({len(body)} B, "
          f"{len(plist_unresolved)} addresses left alone)")

    (out / "prelink.bin").write_bytes(blob)
    head = struct.pack("<8sQQQ", MAGIC, BLOB_BASE, span, len(patches))
    rel = bytearray(head)
    for at, value in patches:
        rel += struct.pack("<QQ", at, value)
    (out / "prelink.rel").write_bytes(rel)
    print(f"wrote {out/'prelink.bin'} ({len(blob)} B) and {out/'prelink.rel'} "
          f"({len(rel)} B, {len(patches)} entries)")


if __name__ == "__main__":
    main()
