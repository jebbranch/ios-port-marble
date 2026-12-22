#!/usr/bin/env python3
"""Offline static preflight for the 0404 PAS-init-only candidate.

This verifier never opens a device. It checks that the CI kernel, CNTP patch,
payload, firmware table, and Android boot-v4 wrapper all refer to the same
candidate. It deliberately reports low-PA ownership as unresolved because the
current Android CMA observation is not a boot-handoff proof.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mkpayload  # noqa: E402

CNTP = bytes.fromhex("28e21bd5")
NOP = bytes.fromhex("1f2003d5")
FW_HEADER = struct.Struct("<8sIIII")
FW_ENTRY = struct.Struct("<32sII")
BOOT_HEADER = struct.Struct("<8sIIII4II1536sI")
FIXED = (
    b"MARBLE FIXED1: profile=m1-fixed cpus=8 serial=3 gicrstride=0x40000 "
    b"wdt=-1 rd=ufsroot0 ufsroot=userdata lba=0x3603600 blocks=5243387 "
    b"ufsrw=1 rootrw=1 audioinstall=1 wififw=3 wifimhi=30 wifidrv=4\n"
)
MARKERS = (
    b"MARBLE MODEM PASQ0404: begin pas=%u meta=%#llx",
    b"MARBLE MODEM PASQ0404: init ret=%#llx r1=%#llx r2=%#llx",
    b"MARBLE MODEM PASQ0404: shutdown ret=%#llx r1=%#llx r2=%#llx",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fw_entries(data):
    magic, version, count, entries_off, reserved = FW_HEADER.unpack_from(data)
    require((magic, version, entries_off, reserved) == (b"MARBLEFW", 1, 24, 0),
            "invalid MARBLEFW1 header")
    end = entries_off + count * FW_ENTRY.size
    require(end <= len(data), "truncated MARBLEFW table")
    entries = {}
    for i in range(count):
        name, off, size = FW_ENTRY.unpack_from(data, entries_off + i * FW_ENTRY.size)
        name = name.split(b"\0", 1)[0].decode("ascii")
        require(name and name not in entries and off >= end and off + size <= len(data),
                f"invalid firmware entry {name!r}")
        entries[name] = data[off:off + size]
    return entries


def verify(args):
    raw = args.raw_kernel.read_bytes()
    kernel = args.kernel.read_bytes()
    require(raw.count(CNTP) == 1, "raw kernel must have one CNTP_CTL instruction")
    off = raw.index(CNTP)
    require(kernel == raw[:off] + NOP + raw[off + 4:],
            "patched kernel differs beyond the unique CNTP NOP")
    require(kernel.count(CNTP) == 0, "patched kernel still contains CNTP_CTL")
    for marker in MARKERS:
        require(kernel.count(marker) == 1, f"kernel marker is not unique: {marker!r}")
    require(kernel.count(FIXED) == 1, "fixed profile marker is not unique")
    lifecycle_markers = (
        b"MARBLE MODEM MEMSETUP0405: ret=%#llx r1=%#llx r2=%#llx",
        b"MARBLE MODEM AUTH0405: ret=%#llx r1=%#llx r2=%#llx",
        b"MARBLE MODEM LIFECYCLE0405: auth accepted, MPSS remains running",
    )
    if args.lifecycle:
        for lifecycle_marker in lifecycle_markers:
            require(kernel.count(lifecycle_marker) == 1,
                    f"lifecycle marker is not unique: {lifecycle_marker!r}")

    payload = args.payload.read_bytes()
    require(payload[:8] == b"MARBLEXN" and struct.unpack_from("<I", payload, 8)[0] == 1,
            "invalid MARBLEXNU payload header")
    count = struct.unpack_from("<I", payload, 12)[0]
    virt, entry, adt_off, adt_size, kernel_end, phys_base, mem_size = \
        struct.unpack_from("<7Q", payload, 0x10)
    cmdline = payload[0x48:0x2a8].split(b"\0", 1)[0].decode("ascii")
    require(len(cmdline.encode()) <= 590, "boot line exceeds 590-byte budget")
    require(cmdline == args.expected_cmdline, "payload boot line differs from frozen line")
    pas_arg = [w for w in cmdline.split() if w.startswith("marblemodempas=")]
    require(len(pas_arg) == 1, "modem PAS probe selector is missing or duplicated")
    pas_id = pas_arg[0].split("=", 1)[1]
    require(pas_id.isdigit() and 1 <= int(pas_id) <= 255,
            "marblemodempas must carry a PAS id in 1..255")
    # The frozen profile keeps its existing ADSP bring-up selector.  0404's
    # modem probe is gated by marblemodempas=<pas id>; 4 = MPSS, 99 = negative
    # control that TrustZone is expected to refuse.
    require("marblereboot=1" in cmdline.split(), "candidate must retain automatic reset")
    table_end = 0x2a8 + count * 32
    require(count > 1 and table_end <= len(payload) and adt_off >= table_end and
            adt_off + adt_size <= len(payload), "payload bounds are invalid")

    macho = mkpayload.parse_macho(bytearray(kernel))
    sources = [s for s in macho["segs"] if s["vmsize"]]
    segments = [struct.unpack_from("<4Q", payload, 0x2a8 + 32 * i)
                for i in range(count)]
    require(count == len(sources) + 1, "payload does not have one segment per kernel segment plus RAMDisk")
    for source in sources:
        found = [s for s in segments if s[0] == source["vmaddr"]]
        require(len(found) == 1, f"missing payload segment {source['name']}")
        _, vmsize, file_off, file_size = found[0]
        require((vmsize, file_size) == (source["vmsize"], source["filesize"]),
                f"payload segment size mismatch {source['name']}")
        require(payload[file_off:file_off + file_size] ==
                kernel[source["fileoff"]:source["fileoff"] + source["filesize"]],
                f"payload bytes mismatch {source['name']}")
    ramdisk = [s for s in segments if s[0] not in {x["vmaddr"] for x in sources}]
    require(len(ramdisk) == 1, "payload must have one RAMDisk segment")
    rd_va, rd_vsize, rd_off, rd_size = ramdisk[0]
    fw = args.fwblob.read_bytes()
    require(payload[rd_off:rd_off + rd_size] == fw and rd_size == len(fw),
            "payload RAMDisk differs from firmware blob")
    entries = fw_entries(fw)
    require("modem.mdt" in entries and "modem.b31" in entries and "adsp2.mdt" in entries,
            "PAS candidate lacks MDT/hash inputs")
    mdt = entries["modem.mdt"]
    require(len(mdt) == 6364, "unexpected modem.mdt size")

    image = args.image.read_bytes()
    shim = args.shim.read_bytes()
    require(shim.endswith(payload), "shim Image does not end with exact payload")
    require(image.count(MARKERS[0]) == image.count(MARKERS[1]) == image.count(MARKERS[2]) == 1,
            "PAS markers are not unique in Android image")
    header = BOOT_HEADER.unpack_from(image)
    magic, kernel_size, ramdisk_size, _, header_size = header[:5]
    version, signature_size = header[9], header[11]
    kstart = 4096
    rstart = kstart + ((kernel_size + 4095) // 4096) * 4096
    require((magic, version, header_size) == (b"ANDROID!", 4, 1584),
            "image is not Android boot image v4")
    require(image[kstart:kstart + kernel_size] == shim, "boot image kernel differs from shim")
    require(len(image) == rstart + ((ramdisk_size + 4095) // 4096) * 4096 + signature_size,
            "unexpected trailing bytes in Android image")
    if args.lifecycle:
        for lifecycle_marker in lifecycle_markers:
            require(image.count(lifecycle_marker) == 1,
                    f"lifecycle marker is not unique in Android image: {lifecycle_marker!r}")
    report = {
        "passed": True, "device_access": False, "device_booted": False,
        "device_writes": False, "ownership_proven": False,
        "ownership_blocker": "0xf5000000 came from a live Android CMA observation and has no ABL/shim handoff proof",
        "ci_run": args.ci_run, "ci_commit": args.ci_commit,
        "image": str(args.image), "image_bytes": len(image), "image_sha256": sha(image),
        "raw_kernel_bytes": len(raw), "raw_kernel_sha256": sha(raw),
        "patched_kernel_sha256": sha(kernel), "cntp_offset": hex(off),
        "payload_bytes": len(payload), "payload_sha256": sha(payload),
        "payload_segment_count": count, "kernel_segment_count": len(sources),
        "phys_base": hex(phys_base), "mem_size": hex(mem_size),
        "ramdisk_bytes": len(fw), "ramdisk_sha256": sha(fw),
        "ramdisk_entries": len(entries), "modem_mdt_bytes": len(mdt),
        "modem_mdt_sha256": sha(mdt), "modem_hash_piece": "modem.b31",
        "boot_line": cmdline, "boot_line_bytes": len(cmdline.encode()),
        "markers_kernel": {m.decode(): kernel.count(m) for m in
                           (*MARKERS, *lifecycle_markers, FIXED)},
        "markers_image": {m.decode(): image.count(m) for m in
                          (*MARKERS, *lifecycle_markers, FIXED)},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    for name in ("raw-kernel", "kernel", "payload", "fwblob", "shim", "image", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--expected-cmdline", required=True)
    ap.add_argument("--ci-run", type=int, required=True)
    ap.add_argument("--ci-commit", required=True)
    ap.add_argument("--lifecycle", action="store_true",
                    help="require 0405 MEM_SETUP and AUTH_AND_RESET markers")
    verify(ap.parse_args())


if __name__ == "__main__":
    main()
