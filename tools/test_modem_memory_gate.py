#!/usr/bin/env python3
"""Synthetic host tests for check_modem_memory_gate.py; no device access."""

import importlib.util
from pathlib import Path
import struct
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_modem_memory_gate", ROOT / "tools" / "check_modem_memory_gate.py"
)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


LIVE_DTS = """
/ {
    reserved-memory {
        #address-cells = <1>;
        #size-cells = <1>;
        slpi_region@88000000 {
            no-map;
            reg = <0x88000000 0x1900000>;
            phandle = <0xb1>;
        };
        mpss_region@8bc00000 {
            no-map;
            reg = <0x8bc00000 0x13200000>;
            phandle = <0x9d>;
        };
        linux,cma {
            compatible = "shared-dma-pool";
            alloc-ranges = <0x0 0x0 0x0 0xffffffff>;
            reusable;
            size = <0x0 0x2000000>;
            phandle = <0x9e>;
        };
    };
    soc {
        remoteproc-slpi@02400000 {
            memory-region = <0xb1>;
        };
        remoteproc-mss@04080000 {
            memory-region = <0x9d 0x9e>;
            child { note = "braces } in quoted text"; };
        };
    };
};
"""


def adt_node(name, props=(), children=()):
    node = GATE.adt.Node()
    node.props = [("name", 0, name.encode() + b"\0")]
    node.props.extend((key, 0, value) for key, value in props)
    node.children = list(children)
    return node


def u64(value):
    return struct.pack("<Q", value)


class ModemMemoryGateTests(unittest.TestCase):
    def make_boot_adt(self, base=0x840000000, size=0x100000000,
                      ranges=(), children=()):
        chosen = adt_node("chosen", [
            ("dram-base", u64(base)),
            ("dram-size", u64(size)),
        ], [adt_node("memory-map", ranges, children)])
        return GATE.adt.serialize(adt_node("device-tree", children=[chosen]))

    def make_payload(self, embedded_adt, phys=0x840000000):
        segment_data = b"test"
        adt_off = 0x2A8 + 32 + len(segment_data)
        blob = bytearray(adt_off)
        struct.pack_into("<8sII", blob, 0, b"MARBLEXN", 1, 1)
        struct.pack_into("<7Q", blob, 0x10,
                         0x1000000, 0x1000000, adt_off, len(embedded_adt),
                         0x1004000, phys, 0x100000000)
        struct.pack_into("<4Q", blob, 0x2A8,
                         0x1000000, 0x4000, 0x2C8, len(segment_data))
        blob[0x2C8:] = segment_data
        return blob + embedded_adt

    def test_detects_high_only_boot_adt_and_reusable_low_cma(self):
        report = GATE.analyze(LIVE_DTS, self.make_boot_adt())
        self.assertEqual(report["live_fdt"]["mpss_base"], "0x8bc00000")
        self.assertEqual(report["live_fdt"]["mpss_size_bytes"], 0x13200000)
        self.assertEqual(report["live_fdt"]["slpi_base"], "0x88000000")
        self.assertEqual(report["live_fdt"]["slpi_size_bytes"], 0x1900000)
        self.assertTrue(report["gate"]["slpi_carveout_fits_below_4g"])
        self.assertTrue(report["gate"]["slpi_disjoint_from_mpss"])
        self.assertEqual(report["live_fdt"]["metadata_pool_size_bytes"], 0x2000000)
        self.assertTrue(report["live_fdt"]["metadata_pool_reusable"])
        self.assertFalse(report["boot_adt"]["chosen_dram_starts_below_4g"])
        self.assertIsNone(report["payload_boot_args"])
        self.assertEqual(
            report["gate"]["status"],
            "blocked-needs-explicit-low-PA-metadata-source",
        )

    def test_counts_memory_map_properties_not_children(self):
        blob = self.make_boot_adt(
            ranges=[("AAPL,phandle", struct.pack("<I", 2)),
                    ("RAMDisk", struct.pack("<2Q", 0x8427F8000, 0x57C0000))],
            children=[adt_node("not-a-range")],
        )
        report = GATE.analyze(LIVE_DTS, blob)
        self.assertEqual(report["boot_adt"]["memory_map_entries"], 1)
        self.assertEqual(report["boot_adt"]["memory_map_child_nodes"], 1)
        self.assertEqual(report["boot_adt"]["memory_map_ranges"]["RAMDisk"],
                         {"paddr": "0x8427f8000", "size_bytes": 0x57C0000})

    def test_rejects_malformed_memory_map_property(self):
        blob = self.make_boot_adt(ranges=[("RAMDisk", u64(1))])
        with self.assertRaisesRegex(ValueError, "range property"):
            GATE.analyze(LIVE_DTS, blob)

    def test_payload_memory_is_distinct_from_input_chosen(self):
        packed = self.make_boot_adt(ranges=[
            ("RAMDisk", struct.pack("<2Q", 0x8427F8000, 0x57C0000)),
        ])
        report = GATE.analyze(
            LIVE_DTS, self.make_boot_adt(base=0xF4600000),
            self.make_payload(packed),
        )
        self.assertTrue(report["boot_adt"]["chosen_dram_starts_below_4g"])
        self.assertFalse(report["payload_boot_args"]["starts_below_4g"])
        self.assertEqual(report["payload_boot_args"]["embedded_adt"]["memory_map_entries"], 1)
        self.assertFalse(report["gate"]["low_metadata_ownership_proven"])
        self.assertFalse(report["gate"]["readonly_pas_query_requires_metadata"])
        self.assertFalse(report["gate"]["boot_approval"])

    def test_rejects_truncated_payload(self):
        with self.assertRaisesRegex(ValueError, "truncated"):
            GATE.analyze(LIVE_DTS, self.make_boot_adt(), b"MARBLEXN")

    def test_rejects_payload_adt_past_end(self):
        blob = self.make_payload(self.make_boot_adt())
        struct.pack_into("<Q", blob, 0x20, len(blob))
        with self.assertRaisesRegex(ValueError, "ADT bounds"):
            GATE.audit_payload(blob)

    def test_rejects_payload_segment_past_adt(self):
        blob = self.make_payload(self.make_boot_adt())
        struct.pack_into("<Q", blob, 0x2A8 + 24, 0x4000)
        with self.assertRaisesRegex(ValueError, "segment bounds"):
            GATE.audit_payload(blob)

    def test_rejects_wrong_memory_region_order(self):
        bad_dts = LIVE_DTS.replace(
            "memory-region = <0x9d 0x9e>;",
            "memory-region = <0x9e 0x9d>;",
        )
        with self.assertRaisesRegex(ValueError, "order"):
            GATE.analyze(bad_dts, self.make_boot_adt())

    def test_rejects_slpi_region_reference_mismatch(self):
        bad_dts = LIVE_DTS.replace(
            "remoteproc-slpi@02400000 {\n            memory-region = <0xb1>;",
            "remoteproc-slpi@02400000 {\n            memory-region = <0x9d>;",
        )
        with self.assertRaisesRegex(ValueError, "SLPI memory-region"):
            GATE.analyze(bad_dts, self.make_boot_adt())

    def test_rejects_mpss_without_no_map(self):
        bad_dts = LIVE_DTS.replace("no-map;", "status = \"okay\";")
        with self.assertRaisesRegex(ValueError, "no-map"):
            GATE.analyze(bad_dts, self.make_boot_adt())


if __name__ == "__main__":
    unittest.main()
