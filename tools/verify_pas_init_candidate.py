#!/usr/bin/env python3
"""Offline static preflight for PAS INIT, lifecycle, and worker-reset images.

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
    if args.local_commit:
        require(args.ci_run is None and args.ci_commit is None,
                "local build identity cannot carry a CI identity")
    else:
        require(args.ci_run is not None and args.ci_commit,
                "provide the CI identity or --local-commit")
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
        b"MARBLE MODEM LOAD0405: seg=%u paddr=%#x dst=%#llx filesz=%u memsz=%u",
        b"MARBLE MODEM AUTH0405: ret=%#llx r1=%#llx r2=%#llx",
        b"MARBLE MODEM FAILSHUT0405: ret=%#llx r1=%#llx r2=%#llx",
        b"MARBLE MODEM LIFECYCLE0405: auth accepted, MPSS remains running",
    )
    if args.worker_reset:
        require(args.lifecycle, "--worker-reset requires --lifecycle")
        lifecycle_markers += (
            b"MARBLE MODEM ARM0406: pas=%d adsp=%d reboot=%d marbletime=%u wait_ms=%u",
            b"MARBLE MODEM RESET0406: PSCI SYSTEM_RESET marbletime=%u",
        )
    if args.ready_observation:
        require(args.worker_reset, "--ready-observation requires --worker-reset")
        lifecycle_markers += (
            b"MARBLE MODEM OBS0408: smem=%#llx size=%#x pid=0/1 in=435 active=%d readonly=%d map_rc=%d marbletime=%u",
            b"MARBLE MODEM LOC0407: phase=%u seq=%u rc=%d part=%#x/%#x cl=%u free=%#x/%#x item=%#x/%u",
            b"MARBLE MODEM SMP2P0407: phase=%u seq=%u hdr=%#x/%#x/%#x/%#x/%#x index=%d value=%#x",
            b"MARBLE MODEM READY0407: samples=%u valid=%u clear=%u fresh=%u fatal=%u auth=%u interval_ms=%u window_ms=%u",
        )
    if args.active_smp2p:
        require(args.ready_observation, "--active-smp2p requires --ready-observation")
        lifecycle_markers += (
            b"MARBLE MODEM ACTIVE0408: rc=%d out=%#x/%u in=%#x/%u existed=%d entry=%d ring=%d mutex=%#x ipcc=%#x",
        )
    if args.glink:
        require(args.active_smp2p, "--glink requires --active-smp2p")
        lifecycle_markers += (
            b"MARBLE MODEM GLINK0409: rc=%d desc=%#x/%u tx=%#x/%u rx=%#x/%u version=%d/%d poll=%d ring=%d",
            b"MARBLE MODEM GLINK0410: retry=%d version=%d/%d poll=%d ring=%d rx=%#x/%u",
        )
    if args.glink_trace:
        require(args.glink, "--glink-trace requires --glink")
        lifecycle_markers += (
            b"MARBLE MODEM QRTR0411: started=%d services=%d glink-up=%d",
            b"MARBLE MODEM IPCC0414: send=%#x id=%#x kicks=%u data=%u drop=%u unknown=%u",
            b"MARBLE MODEM QRTR0414: hello=%u/%u node=%u rx=%u tx=%u bad=%u refused=%u full=%u dms=%u uim=%u nas=%u",
            b"MARBLE MODEM DMS0414: sent=%u match=%u ok=%u mode=%u err=%u txn=%u port=%u refused=%u bad=%u stale=%u timeout=%u",
            b"MARBLE MODEM GLINK0414: rx=%d txh=%#x txt=%#x rxh=%#x rxt=%#x msg=%u/%u seen=%u/%u/%u/%u last=%u/%u/%#x ch=%u,%u,%u,%u,%u,%u broken=%u",
        )
    if args.modem_low:
        require(args.glink_trace, "--modem-low requires --glink-trace")
        lifecycle_markers += (
            b"MARBLE MODEM PD0415: announced=%u req=%u reply=%u bad=%u sent=%u pending=%u full=%u resume=%u",
            b"MARBLE MODEM SVC0415: slot=%u service=%#x instance=%#x node=%u port=%u",
            b"MARBLE MODEM LOW0415: refused low=%#x",
            b"MARBLE MODEM LOW0415: low=%#x end=%#llx image=%#llx/%#llx seg=%#llx/%#llx high=%#llx",
        )
    if args.mp_assign:
        require(args.modem_low, "--mp-assign requires --modem-low")
        lifecycle_markers += (
            b"MARBLE MODEM MPASSIGN0416: prepared low=%#x args=%#llx map=%#llx src=%#llx dst=%#llx ext=%#llx bytes=%#x/%#x",
            b"MARBLE MODEM MPASSIGN0416: ret=%#llx r1=%#llx r2=%#llx resumed=%u busy=%u assigned=%u",
            b"MARBLE MODEM MPASSIGN0416: refused parameter readback low=%#x",
            b"MARBLE MODEM MPASSIGN0416: refused selector=%d",
            b"MARBLE MODEM MPASSIGN0416: refused PAS=%u",
            b"MARBLE MODEM MPASSIGN0416: refused without active SMP2P and GLINK",
            b"MARBLE MODEM MPASSIGN0416: PAS start refused after assignment failure",
        )
    init_shutdown_marker = (
        b"MARBLE MODEM PASQ0404: shutdown ret=%#llx r1=%#llx r2=%#llx"
    )
    if not args.lifecycle:
        require(kernel.count(init_shutdown_marker) == 1,
                "init-only shutdown marker is not unique")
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
    require(phys_base == 0x840000000 and mem_size == 0x100000000,
            "payload must preserve the frozen 4 GiB high-memory boot range")
    require(entry >= virt and kernel_end >= virt and kernel_end - virt <= mem_size,
            "payload kernel end/entry are outside the managed high-memory range")
    cmdline = payload[0x48:0x2a8].split(b"\0", 1)[0].decode("ascii")
    require(len(cmdline.encode()) <= 590, "boot line exceeds 590-byte budget")
    require(cmdline == args.expected_cmdline, "payload boot line differs from frozen line")
    pas_arg = [w for w in cmdline.split() if w.startswith("marblemodempas=")]
    require(len(pas_arg) == 1, "modem PAS probe selector is missing or duplicated")
    pas_id = pas_arg[0].split("=", 1)[1]
    require(pas_id.isdigit() and 1 <= int(pas_id) <= 255,
            "marblemodempas must carry a PAS id in 1..255")
    if args.lifecycle:
        require(pas_id == "4", "0405 lifecycle candidate must target MPSS PAS 4")
        require("marbleadsp=0" in cmdline.split(),
                "0405 lifecycle candidate must keep ADSP firmware bring-up disabled")
    assign_arg = [w for w in cmdline.split() if w.startswith("marblemodemassign=")]
    if args.mp_assign:
        require(assign_arg == ["marblemodemassign=1"],
                "MP_ASSIGN preflight requires one explicit assignment gate")
    else:
        require(not assign_arg, "assignment selector requires --mp-assign validation")
    if args.worker_reset:
        for key, value in (("marbleadsp", "0"), ("marblereboot", "1"), ("ufslogsecs", "1")):
            require([w for w in cmdline.split() if w.startswith(key + "=")] == [key + "=" + value],
                    f"0406 requires a single {key}={value}")
        require(not any(w.split("=", 1)[0] in ("marblepasq", "marblelog") for w in cmdline.split()),
                "0406 must use the default ring and leave the exclusive PAS query off")
        stamps = [w.split("=", 1)[1] for w in cmdline.split() if w.startswith("marbletime=")]
        require(len(stamps) == 1 and stamps[0].isdigit() and 0 < int(stamps[0]) < 2**32,
                "0406 needs a single nonzero 32-bit marbletime")
    if args.ready_observation:
        require([w for w in cmdline.split() if w.startswith("marblemodemready=")]
                == ["marblemodemready=1"], "0407 requires one marblemodemready=1")
    for enabled, key in ((args.active_smp2p, "marblemodemactive"), (args.glink, "marblemodemglink")):
        if enabled:
            require([w for w in cmdline.split() if w.startswith(key + "=")] == [key + "=1"],
                    f"expected exactly one {key}=1")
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
    require(mdt[:7] == b"\x7fELF\x01\x01\x01" and len(mdt) >= 52,
            "modem.mdt is not a complete ELF32 little-endian image")
    mdt_phoff = struct.unpack_from("<I", mdt, 28)[0]
    mdt_ehsize, mdt_phentsize, mdt_phnum = struct.unpack_from("<HHH", mdt, 40)
    require(mdt_ehsize == 52 and mdt_phentsize == 32 and 1 < mdt_phnum <= 32,
            "unsupported modem.mdt program-header layout")
    require(mdt_phoff <= len(mdt) and mdt_phnum * mdt_phentsize <= len(mdt) - mdt_phoff,
            "modem.mdt program-header table is out of bounds")
    hash_indexes = []
    load_segments = []
    for index in range(mdt_phnum):
        typ, file_off, _, paddr, file_size, segment_mem_size, flags, _ = \
            struct.unpack_from("<8I", mdt, mdt_phoff + index * mdt_phentsize)
        if typ != 1 and flags & 0x07000000 == 0x02000000:
            hash_indexes.append((index, file_size))
        if typ != 1 or flags & 0x07000000 == 0x02000000 or not segment_mem_size:
            continue
        require(file_size <= segment_mem_size and paddr + segment_mem_size <= 1 << 32,
                f"invalid PT_LOAD geometry in modem.mdt segment {index}")
        load_segments.append((index, file_off, paddr, file_size, segment_mem_size))
    require(len(hash_indexes) == 1, "modem.mdt must have one hash program header")
    hash_index, hash_size = hash_indexes[0]
    require(hash_size > 0 and f"modem.b{hash_index:02d}" in entries and
            len(entries[f"modem.b{hash_index:02d}"]) >= hash_size,
            "MDT hash piece missing or too short")
    require(load_segments, "modem.mdt has no PT_LOAD segments")
    load_min = min(item[2] for item in load_segments)
    load_max = max(item[2] + item[4] for item in load_segments)
    load_span = ((load_max + 0xfff) & ~0xfff) - load_min
    if args.lifecycle:
        require((load_min, load_span) == (0x8bc00000, 0x13200000),
                "MPSS PT_LOAD span differs from the selected DT carveout")
    missing_pieces = [
        index for index, _, _, file_size, _ in load_segments
        if file_size and (f"modem.b{index:02d}" not in entries or
                          len(entries[f"modem.b{index:02d}"]) < file_size)
    ]
    require(not missing_pieces, f"MDT load pieces missing or short: {missing_pieces}")

    image = args.image.read_bytes()
    shim = args.shim.read_bytes()
    require(shim.endswith(payload), "shim Image does not end with exact payload")
    require(image.count(MARKERS[0]) == image.count(MARKERS[1]) == 1,
            "PAS markers are not unique in Android image")
    if not args.lifecycle:
        require(image.count(init_shutdown_marker) == 1,
                "init-only shutdown marker is not unique in Android image")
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
        "modem_load_segment_count": len(load_segments),
        "modem_load_min": hex(load_min), "modem_load_max": hex(load_max),
        "modem_load_span": hex(load_span),
        "candidate_mode": "pas-lifecycle" if args.lifecycle else "pas-init-only",
        "modem_pt_loads": [
            {"index": index, "paddr": hex(paddr), "filesz": file_size,
             "memsz": mem_size, "destination": hex(paddr)}
            for index, _, paddr, file_size, mem_size in load_segments
        ],
        "boot_line": cmdline, "boot_line_bytes": len(cmdline.encode()),
        "markers_kernel": {m.decode(): kernel.count(m) for m in
                           (*MARKERS, *lifecycle_markers, init_shutdown_marker, FIXED)},
        "markers_image": {m.decode(): image.count(m) for m in
                          (*MARKERS, *lifecycle_markers, init_shutdown_marker, FIXED)},
    }
    if args.worker_reset:
        report["modem_reset_path"] = "pas4-worker-0406"
    if args.local_commit:
        del report["ci_run"], report["ci_commit"]
        report.update(build_source="local", source_commit=args.local_commit)
    if args.ready_observation:
        report["modem_ready_observation"] = {
            "smem_pa": "0x80900000", "smem_bytes": 0x200000,
            "pid": [0, 1], "inbound_item": 435,
            "window_ms": 15000, "interval_ms": 100, "readonly": not args.active_smp2p,
        }
    if args.active_smp2p:
        report["modem_active_smp2p"] = {
            "out_item": 428, "in_item": 435, "remote_pid": 1,
            "ipcc_id": hex((2 << 16) | 2), "mutex_pa": "0x1f43000",
            "ipcc_pa": "0xed18000", "writes": True,
        }
    if args.glink:
        report["modem_glink"] = {"desc_item": 478, "tx_item": 479, "rx_item": 480,
                                 "tx_bytes": 0x8000, "writes": True}
    if args.glink_trace:
        report["modem_glink"].update(send_pa="0xed1800c", signal="0x20000",
                                     channel="IPCRTR", dms_query="GET_OPERATING_MODE")
    if args.modem_low:
        require([v for v in cmdline.split() if v.startswith("marblemodemlow=")] ==
                ["marblemodemlow=0x00000000"], "missing loader handoff placeholder")
        prefix = bytearray(shim[:-len(payload)])
        prefix[16:24] = bytes(8)
        allowed_prefixes = {
            "16e518fe40d5a4524d07f5f32881d6dec55038b4d11cf5fe8abab149e90d5dd6",
            # 0416 includes commit 840c3b4 startup-banner suppression.
            "b11b622825629f4ee67520011f3e67027bd4b654a23add40672f840dc145cef9",
        }
        require(sha(prefix) in allowed_prefixes and
                struct.unpack_from("<Q", shim, 16)[0] == len(shim),
                "low handoff loader differs from an audited prefix")
        candidates = []
        for va, vs, off, fs in segments:
            if fs >= 0x290000:
                candidates.append([len(prefix) + off, fs, phys_base + va - virt])
        require(candidates, "no source segment fits the handoff")
        report["modem_low"] = dict(image_bytes=len(shim), segments=candidates, prefix_sha256=sha(prefix))
        report["ownership_blocker"] = (
            "MP_ASSIGN result, parameter-buffer visibility and QTEE bridge requirements "
            "remain unverified until one device boot"
            if args.mp_assign else
            "runtime shim handoff required before PAS metadata use"
        )
        if args.mp_assign:
            report["mp_assign"] = dict(fnid="0x42000c16", arginfo="0x1117",
                source_vmid=3, destinations=[3, 15], permission="RW",
                region_offset="0x10000", region_bytes="0x280000",
                params_offset="0x4000", params_bytes="0x100",
                hardware_result="not-tested")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    for name in ("raw-kernel", "kernel", "payload", "fwblob", "shim", "image", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--expected-cmdline", required=True)
    ap.add_argument("--ci-run", type=int)
    ap.add_argument("--ci-commit")
    ap.add_argument("--local-commit", help="source commit for a local full build")
    ap.add_argument("--lifecycle", action="store_true",
                    help="require 0405 MEM_SETUP and AUTH_AND_RESET markers")
    ap.add_argument("--worker-reset", action="store_true",
                    help="require both 0406 modem worker markers and compatible selectors")
    ap.add_argument("--ready-observation", action="store_true",
                    help="require the read-only 0407 markers and selector")
    ap.add_argument("--active-smp2p", action="store_true",
                    help="require the active 0408 outbound SMP2P handshake marker")
    ap.add_argument("--glink", action="store_true",
                    help="require the active 0409 GLINK item and version marker")
    ap.add_argument("--glink-trace", action="store_true",
                    help="require the 0414 GLINK control-state diagnostic marker")
    ap.add_argument("--modem-low", action="store_true", help="require a 0415 runtime low-memory handoff")
    ap.add_argument("--mp-assign", action="store_true", help="require the 0416 MP_ASSIGN ABI and boot gate")
    verify(ap.parse_args())


if __name__ == "__main__":
    main()
