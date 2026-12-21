#!/usr/bin/env python3
"""Offline preflight for Marble XNU payloads and Android boot-v4 images."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import adt  # noqa: E402
import mkpayload  # noqa: E402


CNTP = bytes.fromhex("28e21bd5")
NOP = bytes.fromhex("1f2003d5")
BOOT_HEADER = struct.Struct("<8sIIII4II1536sI")
FW_HEADER = struct.Struct("<8sIIII")
FW_ENTRY = struct.Struct("<32sII")
FIXED_PROFILE_MARKER = (
    b"MARBLE FIXED1: profile=m1-fixed cpus=8 serial=3 gicrstride=0x40000 "
    b"wdt=-1 rd=ufsroot0 ufsroot=userdata lba=0x3603600 blocks=5243387 "
    b"ufsrw=1 rootrw=1 audioinstall=1 wififw=3 wifimhi=30 wifidrv=4\n"
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_fwblob(data):
    require(len(data) >= FW_HEADER.size, "truncated MARBLEFW blob")
    magic, version, count, entries_off, reserved = FW_HEADER.unpack_from(data)
    require((magic, version, entries_off, reserved) ==
            (b"MARBLEFW", 1, 24, 0), "unexpected MARBLEFW header")
    end = entries_off + count * FW_ENTRY.size
    require(end <= len(data), "truncated MARBLEFW table")
    entries = {}
    for index in range(count):
        raw_name, offset, size = FW_ENTRY.unpack_from(
            data, entries_off + index * FW_ENTRY.size)
        name = raw_name.split(b"\0", 1)[0].decode("ascii")
        require(name and name not in entries, "empty or duplicate MARBLEFW name")
        require(offset >= end and offset + size <= len(data),
                f"MARBLEFW bounds error: {name}")
        entries[name] = data[offset:offset + size]
    return entries


def verify(args):
    raw = args.raw_kernel.read_bytes()
    kernel = args.kernel.read_bytes()
    require(raw.count(CNTP) == 1, "raw kernel must have one CNTP_CTL instruction")
    cntp_offset = raw.index(CNTP)
    require(kernel == raw[:cntp_offset] + NOP + raw[cntp_offset + 4:],
            "patched kernel differs beyond the unique CNTP NOP")
    require(kernel.count(CNTP) == 0, "patched kernel retains CNTP_CTL")

    marker = args.marker.encode("ascii") if args.marker else None
    reset_marker = args.reset_marker.encode("ascii") if args.reset_marker else None
    if not args.fixed_profile_only:
        require(marker and reset_marker, "PAS marker arguments are required")
        require(raw.count(marker) == kernel.count(marker) == 1,
                "PAS result marker is not unique in raw/patched kernel")
        require(raw.count(reset_marker) == kernel.count(reset_marker) == 1,
                "PAS reset marker is not unique in raw/patched kernel")
    fixed_profile_present = (
        raw.count(FIXED_PROFILE_MARKER) == kernel.count(FIXED_PROFILE_MARKER) == 1
    )
    if args.require_fixed_profile or args.fixed_profile_only:
        require(fixed_profile_present,
                "fixed compile-time profile marker is not unique in raw/patched kernel")
    if not args.fixed_profile_only:
        require(b"marblepasq" in kernel, "kernel lacks the PASQ boot-arg parser")

    payload = args.payload.read_bytes()
    require(len(payload) >= 0x2A8, "truncated MARBLEXNU payload")
    magic, version, segment_count = struct.unpack_from("<8sII", payload)
    require((magic, version) == (b"MARBLEXN", 1), "unexpected payload header")
    virt, entry, adt_off, adt_size, kernel_end, phys_base, mem_size = \
        struct.unpack_from("<7Q", payload, 0x10)
    cmdline_bytes = payload[0x48:0x2a8].split(b"\0", 1)[0]
    cmdline = cmdline_bytes.decode("ascii")
    require(len(cmdline_bytes) <= 590, "boot line exceeds 590-byte project budget")
    require(cmdline == args.expected_cmdline, "payload boot line differs from frozen line")
    require(cmdline.split().count("marbleadsp=0") == 1,
            "ADSP firmware bring-up must remain disabled")
    if args.fixed_profile_only:
        require("marblepasq=1" not in cmdline.split(),
                "fixed-profile check must not repeat the one-shot PAS query")
        require("marblereboot=1" not in cmdline.split(),
                "KEEPALIVE candidate must not request a timed reset")
        require("marblecfg=m1" in cmdline.split() and
                "marbleprelink=1" in cmdline.split(),
                "fixed-profile candidate lacks the frozen M1/prelink selectors")
    else:
        require(cmdline.split().count("marblepasq=1") == 1,
                "marblepasq=1 is not present exactly once")
        require(cmdline.split().count("marblereboot=1") == 1,
                "marblereboot=1 is not present exactly once")
    enabled_keys = [word.partition("=")[0] for word in cmdline.split()]
    fixed_keys = {
        "serial", "cpus", "gicrstride", "wdt", "rd", "ufsroot",
        "ufsroot_lba", "ufsroot_blocks", "ufsrw", "rootrw",
        "marbleaudioinstall", "marblewififw", "marblewifimhi",
        "marblewifidrv",
    }
    if fixed_profile_present:
        require(not fixed_keys.intersection(enabled_keys),
                "compile-time marble profile argument leaked into cmdline")
    forbidden_keys = {
        "marblewifi", "marblegpu", "marblemetal", "marble-audio",
        "marbletorch",
    }
    enabled_keys = [word.partition("=")[0] for word in cmdline.split()]
    require(not forbidden_keys.intersection(enabled_keys),
            "unrelated Wi-Fi/GPU/audio/Torch runtime flag is present")

    table_end = 0x2a8 + segment_count * 32
    require(segment_count > 1 and table_end <= len(payload),
            "invalid payload segment table")
    require(adt_off >= table_end and adt_off + adt_size <= len(payload),
            "ADT is outside payload bounds")
    require(entry >= virt and kernel_end >= virt and
            kernel_end - virt <= mem_size and phys_base + mem_size < 1 << 64,
            "invalid payload boot memory fields")
    segments = [
        struct.unpack_from("<4Q", payload, 0x2a8 + 32 * index)
        for index in range(segment_count)
    ]
    macho = mkpayload.parse_macho(bytearray(kernel))
    fixed = bytearray(kernel)
    fixups = mkpayload.apply_chained_fixups(fixed, macho)
    require(fixups == 0, f"unexpected chained kernel fixups: {fixups}")
    kernel_segments = [segment for segment in macho["segs"] if segment["vmsize"]]
    require(segment_count == len(kernel_segments) + 1,
            "payload must contain all kernel segments plus one RAMDisk")
    verified_segments = 0
    for source in kernel_segments:
        found = [segment for segment in segments if segment[0] == source["vmaddr"]]
        require(len(found) == 1, f"payload missing/duplicates {source['name']}")
        vmaddr, vmsize, offset, size = found[0]
        require((vmsize, size) == (source["vmsize"], source["filesize"]),
                f"payload size mismatch for {source['name']}")
        require(offset >= table_end and offset + size <= adt_off,
                f"payload bounds error for {source['name']}")
        require(payload[offset:offset + size] ==
                fixed[source["fileoff"]:source["fileoff"] + source["filesize"]],
                f"payload bytes mismatch for {source['name']}")
        verified_segments += 1

    ramdisk_candidates = [segment for segment in segments
                          if segment[0] not in {item["vmaddr"] for item in kernel_segments}]
    require(len(ramdisk_candidates) == 1, "payload must have one RAMDisk segment")
    ramdisk_va, ramdisk_vmsize, ramdisk_off, ramdisk_size = ramdisk_candidates[0]
    fwblob = args.ramdisk.read_bytes()
    require(payload[ramdisk_off:ramdisk_off + ramdisk_size] == fwblob,
            "payload RAMDisk differs from supplied MARBLEFW blob")
    require(ramdisk_size == len(fwblob) and ramdisk_vmsize >= ramdisk_size,
            "invalid RAMDisk segment lengths")
    entries = read_fwblob(fwblob)
    unexpected_assets = [
        name for name in entries
        if not (name.startswith("adsp2.b") or name == "adsp2.mdt" or
                name in ("prelink.bin", "prelink.rel", "prelink.plist"))
    ]
    require(not unexpected_assets,
            f"diagnostic RAMDisk carries unrelated assets: {unexpected_assets}")

    adt_blob = payload[adt_off:adt_off + adt_size]
    root, consumed = adt.parse(adt_blob)
    require(consumed == len(adt_blob), "payload ADT has trailing/truncated data")
    chosen = next((node for node in root.children if node.name == "chosen"), None)
    require(chosen is not None, "payload ADT lacks chosen")
    memory_map = next((node for node in chosen.children if node.name == "memory-map"), None)
    require(memory_map is not None, "payload ADT lacks chosen/memory-map")
    mapped = memory_map.prop("RAMDisk")
    require(mapped is not None and len(mapped) == 16, "RAMDisk ADT property missing")
    mapped_pa, mapped_size = struct.unpack("<2Q", mapped)
    expected_pa = ramdisk_va - virt + phys_base
    require((mapped_pa, mapped_size) == (expected_pa, ramdisk_vmsize),
            "RAMDisk ADT mapping differs from payload segment")

    prelink = {}
    for name in ("prelink.bin", "prelink.rel", "prelink.plist"):
        data = (args.prelink_dir / name).read_bytes()
        require(entries.get(name) == data, f"RAMDisk differs from built {name}")
        prelink[name] = {"bytes": len(data), "sha256": sha256(data)}

    shim = args.shim_image.read_bytes()
    require(shim.endswith(payload), "shim Image does not end with exact payload")
    boot = args.image.read_bytes()
    require(len(boot) >= BOOT_HEADER.size, "truncated Android boot image")
    header = BOOT_HEADER.unpack_from(boot)
    boot_magic, kernel_size, ramdisk_size, _, header_size = header[:5]
    version, boot_cmdline, signature_size = header[9], header[10], header[11]
    kernel_start = 4096
    ramdisk_start = kernel_start + ((kernel_size + 4095) // 4096) * 4096
    require((boot_magic, header_size, version) == (b"ANDROID!", 1584, 4),
            "image is not Android boot image v4")
    require(boot[kernel_start:kernel_start + kernel_size] == shim,
            "boot image kernel body differs from shim Image")
    shim_ramdisk = args.shim_ramdisk.read_bytes()
    require(boot[ramdisk_start:ramdisk_start + ramdisk_size] == shim_ramdisk,
            "boot image ramdisk differs from built shim ramdisk")
    require(len(boot) == ramdisk_start + ((ramdisk_size + 4095) // 4096) * 4096 +
            signature_size, "unexpected bytes after boot image")
    if args.require_fixed_profile:
        require(boot.count(FIXED_PROFILE_MARKER) == 1,
                "fixed compile-time profile marker is not unique in final image")
    if args.fixed_profile_only:
        require(boot.count(FIXED_PROFILE_MARKER) == 1,
                "fixed-profile marker is not unique in final image")
    else:
        require(boot.count(marker) == 1, "PAS result marker is not unique in final image")
        require(boot.count(reset_marker) == 1,
                "PAS reset marker is not unique in final image")
        require(boot.count(b"marblereboot=1") == 1,
                "auto-reset boot argument is not unique in final image")
        require(boot.count(b"marblepasq=1") == 1,
                "PASQ boot argument is not unique in final image")

    return {
        "passed": True,
        "device_access": False,
        "device_booted": False,
        "device_writes": False,
        "image": str(args.image),
        "image_bytes": len(boot),
        "image_sha256": sha256(boot),
        "raw_kernel_sha256": sha256(raw),
        "patched_kernel_sha256": sha256(kernel),
        "raw_kernel_bytes": len(raw),
        "cntp_ctl_raw_occurrences": 1,
        "cntp_nop_offset": hex(cntp_offset),
        "payload_bytes": len(payload),
        "payload_sha256": sha256(payload),
        "payload_kernel_segments_verified": verified_segments,
        "payload_segment_count": segment_count,
        "phys_base": hex(phys_base),
        "mem_size_bytes": mem_size,
        "ramdisk_bytes": len(fwblob),
        "ramdisk_entries": len(entries),
        "ramdisk_entry_names": sorted(entries),
        "ramdisk_unrelated_assets": unexpected_assets,
        "ramdisk_sha256": sha256(fwblob),
        "ramdisk_pa": hex(mapped_pa),
        "ramdisk_size_padded": hex(mapped_size),
        "boot_line": cmdline,
        "boot_line_bytes": len(cmdline_bytes),
        "candidate_mode": "fixed-profile" if args.fixed_profile_only else "pas-query",
        "pas_result_marker": args.marker,
        "pas_marker_kernel_count": kernel.count(marker) if marker else None,
        "pas_marker_image_count": boot.count(marker) if marker else None,
        "pas_reset_marker": args.reset_marker,
        "pas_reset_marker_kernel_count": kernel.count(reset_marker) if reset_marker else None,
        "pas_reset_marker_image_count": boot.count(reset_marker) if reset_marker else None,
        "fixed_profile_marker": FIXED_PROFILE_MARKER.decode("ascii").rstrip("\n")
            if fixed_profile_present else None,
        "fixed_profile_marker_kernel_count": kernel.count(FIXED_PROFILE_MARKER),
        "fixed_profile_marker_image_count": boot.count(FIXED_PROFILE_MARKER),
        "prelink": prelink,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw-kernel", "kernel", "payload", "ramdisk", "shim-image",
                 "shim-ramdisk", "image", "prelink-dir", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--marker")
    parser.add_argument("--reset-marker")
    parser.add_argument(
        "--fixed-profile-only", action="store_true",
        help="validate a profile witness boot without repeating PASQ or auto-reset",
    )
    parser.add_argument("--require-fixed-profile", action="store_true")
    parser.add_argument("--expected-cmdline", required=True)
    args = parser.parse_args()
    report = verify(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
