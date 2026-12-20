#!/usr/bin/env python3
"""Offline-only audit of the MPSS and 32-bit metadata memory prerequisites.

This tool reads a saved live-FDT DTS, an input ADT, and optionally a packaged
MARBLEXNU payload. ADT chosen/dram-* is not by itself a VM-allocation contract.
It never opens adb/fastboot or accesses a device, and never grants boot approval.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import adt  # noqa: E402


def node_block(text, name):
    match = re.search(r"(?m)^[ \t]*" + re.escape(name) + r"[ \t]*\{", text)
    if not match:
        raise ValueError(f"missing DTS node: {name}")
    start = text.find("{", match.start())
    depth = 0
    quote = None
    escaped = False
    line_comment = False
    block_comment = False
    index = start
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""
        if line_comment:
            if char == "\n":
                line_comment = False
        elif block_comment:
            if char == "*" and next_char == "/":
                block_comment = False
                index += 1
        elif quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char == "/" and next_char == "/":
            line_comment = True
            index += 1
        elif char == "/" and next_char == "*":
            block_comment = True
            index += 1
        elif char in ("'", '"'):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:index]
        index += 1
    raise ValueError(f"unterminated DTS node: {name}")


def cells(block, property_name):
    pattern = r"(?m)^[ \t]*" + re.escape(property_name) + r"[ \t]*=[ \t]*<([^>]*)>[ \t]*;"
    match = re.search(pattern, block)
    if not match:
        raise ValueError(f"missing DTS property: {property_name}")
    values = []
    for token in match.group(1).split():
        values.append(int(token, 0))
    return values


def phandle(block, name):
    values = cells(block, name)
    if len(values) != 1:
        raise ValueError(f"{name} must contain one cell")
    return values[0]


def walk(node):
    yield node
    for child in node.children:
        yield from walk(child)


def node_named(root, name):
    matches = [node for node in walk(root) if node.name == name]
    if len(matches) != 1:
        raise ValueError(f"expected one ADT node named {name}, found {len(matches)}")
    return matches[0]


def integer_property(node, name):
    value = node.prop(name)
    if value is None or len(value) not in (4, 8):
        raise ValueError(f"missing or invalid ADT integer property: {node.name}/{name}")
    return int.from_bytes(value, "little")


def audit_live_fdt(text):
    slpi = node_block(text, "slpi_region@88000000")
    slpi_reg = cells(slpi, "reg")
    if len(slpi_reg) != 2:
        raise ValueError("SLPI reg must be a one-cell address/size pair")
    slpi_base, slpi_size = slpi_reg
    slpi_phandle = phandle(slpi, "phandle")
    if not re.search(r"(?m)^[ \t]*no-map(?:[ \t]*=[ \t]*<>)?[ \t]*;", slpi):
        raise ValueError("SLPI carveout is not marked no-map")
    slpi_remoteproc = node_block(text, "remoteproc-slpi@02400000")
    slpi_memory_regions = cells(slpi_remoteproc, "memory-region")
    if slpi_memory_regions != [slpi_phandle]:
        raise ValueError("SLPI memory-region does not match its reserved carveout")
    if slpi_base < 0x1_0000_0000 and slpi_base + slpi_size > 0x1_0000_0000:
        raise ValueError("SLPI carveout crosses the 4 GiB boundary")

    mpss = node_block(text, "mpss_region@8bc00000")
    mpss_reg = cells(mpss, "reg")
    if len(mpss_reg) != 2:
        raise ValueError("MPSS reg must be a one-cell address/size pair")
    mpss_base, mpss_size = mpss_reg
    mpss_phandle = phandle(mpss, "phandle")
    if not re.search(r"(?m)^[ \t]*no-map(?:[ \t]*=[ \t]*<>)?[ \t]*;", mpss):
        raise ValueError("MPSS carveout is not marked no-map")

    cma = node_block(text, "linux,cma")
    cma_phandle = phandle(cma, "phandle")
    cma_size_cells = cells(cma, "size")
    cma_range_cells = cells(cma, "alloc-ranges")
    if len(cma_size_cells) != 2 or len(cma_range_cells) != 4:
        raise ValueError("unexpected CMA address/size cell layout")
    cma_size = (cma_size_cells[0] << 32) | cma_size_cells[1]
    cma_base = (cma_range_cells[0] << 32) | cma_range_cells[1]
    cma_range_size = (cma_range_cells[2] << 32) | cma_range_cells[3]

    mss = node_block(text, "remoteproc-mss@04080000")
    memory_regions = cells(mss, "memory-region")
    if memory_regions != [mpss_phandle, cma_phandle]:
        raise ValueError("MSS memory-region order does not match MPSS then CMA")

    return {
        "slpi_base": slpi_base,
        "slpi_size": slpi_size,
        "slpi_phandle": slpi_phandle,
        "slpi_memory_region_phandles": slpi_memory_regions,
        "mpss_base": mpss_base,
        "mpss_size": mpss_size,
        "mpss_no_map": True,
        "mss_memory_region_phandles": memory_regions,
        "metadata_pool_base_limit": cma_base,
        "metadata_pool_range_size": cma_range_size,
        "metadata_pool_size": cma_size,
        "metadata_pool_reusable": bool(re.search(
            r"(?m)^[ \t]*reusable(?:[ \t]*=[ \t]*<>)?[ \t]*;", cma
        )),
    }


def audit_boot_adt(blob):
    root, consumed = adt.parse(blob)
    if consumed != len(blob):
        raise ValueError("ADT has trailing or truncated data")
    chosen = node_named(root, "chosen")
    base = integer_property(chosen, "dram-base")
    size = integer_property(chosen, "dram-size")
    memory_maps = [node for node in chosen.children if node.name == "memory-map"]
    ranges = {}
    child_count = 0
    if len(memory_maps) > 1:
        raise ValueError("multiple chosen/memory-map nodes")
    if memory_maps:
        memory_map = memory_maps[0]
        child_count = len(memory_map.children)
        # XNU DTMemoryMapRange values are properties, not child nodes.
        for name, flags, value in memory_map.props:
            if name in ("name", "AAPL,phandle"):
                continue
            if name in ranges or flags or len(value) != 16:
                raise ValueError(f"invalid memory-map range property: {name}")
            paddr, length = struct.unpack("<2Q", value)
            if paddr + length > 1 << 64:
                raise ValueError(f"memory-map range overflows: {name}")
            ranges[name] = {"paddr": hex(paddr), "size_bytes": length}
    return {
        "dram_base": base,
        "dram_size": size,
        "dram_end": base + size,
        "memory_map_entries": len(ranges),
        "memory_map_ranges": ranges,
        "memory_map_child_nodes": child_count,
        "chosen_dram_starts_below_4g": base < 0x1_0000_0000,
    }


def audit_payload(blob):
    if len(blob) < 0x2A8:
        raise ValueError("truncated payload header")
    magic, version, count = struct.unpack_from("<8sII", blob)
    if magic != b"MARBLEXN" or version != 1:
        raise ValueError("unexpected payload magic/version")
    table_end = 0x2A8 + count * 32
    if count == 0 or table_end > len(blob):
        raise ValueError("invalid payload segment table")
    virt, _, adt_off, adt_size, kernel_end, phys, size = struct.unpack_from(
        "<7Q", blob, 0x10
    )
    if (adt_size == 0 or adt_off < table_end or
            adt_off + adt_size > len(blob)):
        raise ValueError("invalid payload ADT bounds")
    if size == 0 or phys + size > 1 << 64 or kernel_end < virt:
        raise ValueError("invalid payload boot memory range")
    for index in range(count):
        vmaddr, vmsize, offset, length = struct.unpack_from(
            "<4Q", blob, 0x2A8 + index * 32
        )
        if (length > vmsize or offset < table_end or
                offset + length > adt_off or vmaddr < virt or
                vmaddr + vmsize > kernel_end or
                kernel_end - virt > size):
            raise ValueError("invalid payload segment bounds")
    packed_adt = blob[adt_off:adt_off + adt_size]
    return {
        "sha256": hashlib.sha256(blob).hexdigest(),
        "phys_base": hex(phys),
        "mem_size_bytes": size,
        "mem_end": hex(phys + size),
        "starts_below_4g": phys < 0x1_0000_0000,
        "scope": "header copied to boot_args by shim/loader.c; not runtime proof",
        "embedded_adt_sha256": hashlib.sha256(packed_adt).hexdigest(),
        "embedded_adt": audit_boot_adt(packed_adt),
    }


def analyze(live_dts_text, boot_adt_blob, payload_blob=None):
    live = audit_live_fdt(live_dts_text)
    boot = audit_boot_adt(boot_adt_blob)
    return {
        "schema_version": 2,
        "device_access": False,
        "live_fdt": {
            "slpi_base": hex(live["slpi_base"]),
            "slpi_size_bytes": live["slpi_size"],
            "slpi_end": hex(live["slpi_base"] + live["slpi_size"]),
            "slpi_no_map": True,
            "slpi_memory_region_phandles": [
                hex(v) for v in live["slpi_memory_region_phandles"]
            ],
            "mpss_base": hex(live["mpss_base"]),
            "mpss_size_bytes": live["mpss_size"],
            "mpss_end": hex(live["mpss_base"] + live["mpss_size"]),
            "mpss_no_map": live["mpss_no_map"],
            "mss_memory_region_phandles": [hex(v) for v in live["mss_memory_region_phandles"]],
            "low_metadata_pool_base_limit": hex(live["metadata_pool_base_limit"]),
            "low_metadata_pool_range_size": live["metadata_pool_range_size"],
            "metadata_pool_size_bytes": live["metadata_pool_size"],
            "metadata_pool_reusable": live["metadata_pool_reusable"],
        },
        "boot_adt": {
            "dram_base": hex(boot["dram_base"]),
            "dram_size_bytes": boot["dram_size"],
            "dram_end": hex(boot["dram_end"]),
            "memory_map_entries": boot["memory_map_entries"],
            "memory_map_ranges": boot["memory_map_ranges"],
            "memory_map_child_nodes": boot["memory_map_child_nodes"],
            "chosen_dram_starts_below_4g": boot["chosen_dram_starts_below_4g"],
            "scope": "input ADT only; chosen/dram-* alone does not define XNU VM",
        },
        "payload_boot_args": audit_payload(payload_blob) if payload_blob is not None else None,
        "gate": {
            "slpi_carveout_fits_below_4g":
                live["slpi_base"] + live["slpi_size"] <= 0x1_0000_0000,
            "slpi_disjoint_from_mpss":
                live["slpi_base"] + live["slpi_size"] <= live["mpss_base"]
                or live["mpss_base"] + live["mpss_size"] <= live["slpi_base"],
            "mpss_carveout_fits_below_4g":
                live["mpss_base"] + live["mpss_size"] <= 0x1_0000_0000,
            "low_pool_is_reusable_cma": live["metadata_pool_reusable"],
            "low_metadata_ownership_proven": False,
            "boot_approval": False,
            "readonly_pas_query_requires_metadata": False,
            "status": "blocked-needs-explicit-low-PA-metadata-source",
            "scope": "firmware PAS init/memory-setup only, not a readonly support query",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-dts", type=Path, required=True)
    parser.add_argument("--boot-adt", type=Path, required=True)
    parser.add_argument("--payload", type=Path,
                        help="optional final payload; inspects its boot_args fields and ADT")
    args = parser.parse_args()
    report = analyze(args.live_dts.read_text(), adt.load(args.boot_adt),
                     args.payload.read_bytes() if args.payload else None)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
