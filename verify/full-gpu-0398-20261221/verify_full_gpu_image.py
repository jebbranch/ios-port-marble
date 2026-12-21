#!/usr/bin/env python3
"""Static preflight for the 0385 Wi-Fi UI user-client candidate.

This verifies the linked kernel, its CNTP NOP copy, the prelink/RAMDisk,
payload segment map, and Android boot-image wrapping. It never accesses a
device.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import adt  # noqa: E402
import mkpayload  # noqa: E402

MARKER = "MARBLE WIFI UC0385: open type=%u client=%p"
CNTP = bytes.fromhex("28e21bd5")
NOP = bytes.fromhex("1f2003d5")
FW_HEADER = struct.Struct("<8sIIII")
FW_ENTRY = struct.Struct("<32sII")
ANDROID_V4_HEADER = struct.Struct("<8sIIII4II1536sI")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_fwblob(data):
    require(len(data) >= FW_HEADER.size, "MARBLEFW blob is truncated")
    magic, version, count, entries_off, reserved = FW_HEADER.unpack_from(data)
    require((magic, version, entries_off, reserved) == (b"MARBLEFW", 1, 24, 0),
            "unexpected MARBLEFW header")
    table_end = entries_off + count * FW_ENTRY.size
    require(table_end <= len(data), "MARBLEFW entry table is truncated")
    entries = {}
    for index in range(count):
        raw_name, offset, size = FW_ENTRY.unpack_from(data, entries_off + index * FW_ENTRY.size)
        name = raw_name.split(b"\0", 1)[0].decode("ascii")
        require(name and name not in entries, "duplicate or empty MARBLEFW entry")
        require(offset >= table_end and offset + size <= len(data),
                f"MARBLEFW entry is outside the blob: {name}")
        entries[name] = data[offset:offset + size]
    return entries


def verify(args):
    raw = args.raw_kernel.read_bytes()
    kernel = args.kernel.read_bytes()
    require(raw.count(CNTP) == 1, "raw kernel must contain exactly one CNTP_CTL")
    offset = raw.index(CNTP)
    require(kernel == raw[:offset] + NOP + raw[offset + len(CNTP):],
            "kernel.adsp differs from raw kernel beyond the unique CNTP NOP")
    require(kernel.count(CNTP) == 0, "patched kernel still contains CNTP_CTL")
    require(kernel.count(MARKER.encode()) == 1, "0385 kernel marker is not unique")
    extra_markers = args.extra_marker or []
    for marker in extra_markers:
        require(kernel.count(marker.encode()) == 1,
                f"extra kernel marker is not unique: {marker}")

    symbols = subprocess.check_output(["xcrun", "nm", "-gU", str(args.kernel)], text=True)
    require("__ZN20IO80211APIUserClient10gMetaClassE" in symbols and
            "__ZTV20IO80211APIUserClient" in symbols,
            "linked kernel lacks IO80211APIUserClient class symbols")

    payload = args.payload.read_bytes()
    magic, version, segment_count = struct.unpack_from("<8sII", payload, 0)
    require((magic, version) == (b"MARBLEXN", 1), "unexpected XNU payload header")
    require(segment_count == 11, f"expected 10 kernel segments + RAMDisk, got {segment_count}")
    cmdline = args.expected_cmdline
    cmdline_bytes = cmdline.encode("ascii")
    require(len(cmdline_bytes) <= 590, "boot line exceeds the 590-byte project budget")
    require(payload[0x48:0x48 + len(cmdline_bytes)] == cmdline_bytes and
            payload[0x48 + len(cmdline_bytes)] == 0,
            "payload command line differs from the frozen candidate line")

    virt_base, entry, adt_off, adt_size, kernel_end, phys_base, mem_size = \
        struct.unpack_from("<7Q", payload, 0x10)
    macho = mkpayload.parse_macho(bytearray(kernel))
    fixed_kernel = bytearray(kernel)
    fixups = mkpayload.apply_chained_fixups(fixed_kernel, macho)
    require(fixups == 0, f"expected no chained fixups in the linked kernel, got {fixups}")
    kernel_segments = [segment for segment in macho["segs"] if segment["vmsize"]]
    payload_segments = [
        struct.unpack_from("<4Q", payload, 0x2A8 + index * 32)
        for index in range(segment_count)
    ]
    require(len(payload_segments) == len(kernel_segments) + 1,
            "payload segment table does not contain exactly one RAMDisk segment")
    checked = 0
    for segment in kernel_segments:
        matches = [item for item in payload_segments if item[0] == segment["vmaddr"]]
        require(len(matches) == 1, f"kernel segment is missing or duplicated: {segment['name']}")
        vmaddr, vmsize, fileoff, filesize = matches[0]
        require((vmsize, filesize) == (segment["vmsize"], segment["filesize"]),
                f"kernel segment size differs: {segment['name']}")
        require(payload[fileoff:fileoff + filesize] ==
                fixed_kernel[segment["fileoff"]:segment["fileoff"] + segment["filesize"]],
                f"kernel segment bytes differ: {segment['name']}")
        checked += 1

    ramdisk_entries = [item for item in payload_segments
                       if item[0] not in {segment["vmaddr"] for segment in kernel_segments}]
    require(len(ramdisk_entries) == 1, "payload RAMDisk segment is missing or duplicated")
    ramdisk_va, ramdisk_vmsize, ramdisk_off, ramdisk_size = ramdisk_entries[0]
    fwblob = args.ramdisk.read_bytes()
    require(payload[ramdisk_off:ramdisk_off + ramdisk_size] == fwblob,
            "payload RAMDisk bytes differ from the frozen MARBLEFW blob")
    require(ramdisk_vmsize >= ramdisk_size, "RAMDisk virtual size is shorter than its data")

    adt_blob = payload[adt_off:adt_off + adt_size]
    root, _ = adt.parse(adt_blob)
    chosen = next(child for child in root.children if child.name == "chosen")
    memory_map = next(child for child in chosen.children if child.name == "memory-map")
    mapped_ramdisk = struct.unpack("<2Q", memory_map.prop("RAMDisk"))
    expected_ramdisk = (ramdisk_va - virt_base + phys_base, ramdisk_vmsize)
    require(mapped_ramdisk == expected_ramdisk, "ADT RAMDisk map differs from payload segment")

    entries = parse_fwblob(fwblob)
    base_entries = parse_fwblob(args.base_ramdisk.read_bytes())
    metal_files = ("metal.bin", "metal.plist", "metalprobe.bin", "shim.bin")
    require(entries.keys() == set(base_entries) | set(metal_files) and len(entries) == 43,
            "candidate RAMDisk inventory differs from 0394 + four Metal payload files")
    changed_entries = [name for name in base_entries if base_entries[name] != entries[name]]
    require(changed_entries == ["prelink.rel"],
            f"unexpected RAMDisk content changes versus 0394: {changed_entries}")
    required_entries = {
        "amss.bin", "board-2.bin", "m3.bin", "regdb.bin",
        "prelink.bin", "prelink.rel", "prelink.plist",
        "audio.bin", "audio.plist", "gmu_gen70000.bin",
        "a730_sqe.fw", "a730_zap.mbn", *metal_files,
    }
    require(required_entries <= entries.keys(), "RAMDisk lacks required firmware/prelink/Metal assets")
    payload_dir = ROOT / "out/nativemetal/payload"
    for name in metal_files:
        require(entries[name] == (payload_dir / name).read_bytes(),
                f"RAMDisk Metal payload differs from built {name}")

    image = args.image.read_bytes()
    header = ANDROID_V4_HEADER.unpack_from(image)
    boot_magic, kernel_size, ramdisk_size, _, header_size = header[:5]
    header_version, android_cmdline, signature_size = header[9], header[10], header[11]
    kernel_offset = 4096
    ramdisk_offset = kernel_offset + ((kernel_size + 4095) // 4096) * 4096
    image_kernel = args.shim_image.read_bytes()
    image_ramdisk = args.shim_ramdisk.read_bytes()
    require(boot_magic == b"ANDROID!" and header_size == 1584 and header_version == 4,
            "candidate is not an Android boot image v4")
    require(image[kernel_offset:kernel_offset + kernel_size] == image_kernel,
            "boot image kernel body differs from the built shim Image")
    require(image_kernel.endswith(payload), "shim Image does not end with the candidate payload")
    require(image[ramdisk_offset:ramdisk_offset + ramdisk_size] == image_ramdisk,
            "boot image ramdisk differs from the built shim ramdisk")
    require(len(image) == ramdisk_offset + ((ramdisk_size + 4095) // 4096) * 4096 +
            signature_size, "Android boot image has unexpected trailing bytes")
    require(image.count(MARKER.encode()) == 1, "0385 marker is not unique in the boot image")
    for marker in extra_markers:
        require(image.count(marker.encode()) == 1,
                f"extra marker is not unique in the boot image: {marker}")

    prelink = {}
    for name, sizes in (("prelink.bin", (48185344,)),
                        # 391,107 entries on 0394; 391,106 on 0396/0398 (-16 B).
                        ("prelink.rel", (6257744, 6257728)),
                        ("prelink.plist", (2106587,))):
        data = (args.prelink_dir / name).read_bytes()
        require(len(data) in sizes, f"unexpected {name} length")
        require(entries[name] == data, f"RAMDisk {name} differs from the built prelink")
        prelink[name] = {"bytes": len(data), "sha256": digest(data)}

    return {
        "passed": True,
        "device_booted": False,
        "device_writes": False,
        "image": str(args.image),
        "image_bytes": len(image),
        "image_sha256": digest(image),
        "raw_kernel_sha256": digest(raw),
        "patched_kernel_sha256": digest(kernel),
        "kernel_bytes": len(kernel),
        "cntp_ctl_raw_occurrences": 1,
        "cntp_nop_offset": hex(offset),
        "marker": MARKER,
        "marker_count_kernel": kernel.count(MARKER.encode()),
        "marker_count_image": image.count(MARKER.encode()),
        "user_client_class_symbols": True,
        "extra_markers": [
            {"marker": marker, "count_kernel": kernel.count(marker.encode()),
             "count_image": image.count(marker.encode())}
            for marker in extra_markers
        ],
        "command_line": cmdline,
        "boot_line_bytes": len(cmdline_bytes),
        "payload_bytes": len(payload),
        "payload_kernel_segments_verified": checked,
        "payload_segment_count": segment_count,
        "ramdisk_bytes": len(fwblob),
        "ramdisk_entries": len(entries),
        "ramdisk_reference": args.base_label,
        f"ramdisk_changed_entries_vs_{args.base_label}": changed_entries,
        "ramdisk_phys": hex(expected_ramdisk[0]),
        "ramdisk_size_padded": hex(expected_ramdisk[1]),
        "prelink": prelink,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--shim-image", type=Path, required=True)
    parser.add_argument("--shim-ramdisk", type=Path, required=True)
    parser.add_argument("--raw-kernel", type=Path, required=True)
    parser.add_argument("--kernel", type=Path, required=True)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--ramdisk", type=Path, required=True)
    parser.add_argument("--base-ramdisk", type=Path, required=True)
    parser.add_argument("--base-label", default="0388",
                        help="label for the supplied reference RAMDisk (default: 0388)")
    parser.add_argument("--prelink-dir", type=Path, required=True)
    parser.add_argument("--expected-cmdline", required=True)
    parser.add_argument("--extra-marker", action="append", default=[],
                        help="additional exact marker that must occur once in kernel and image")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
