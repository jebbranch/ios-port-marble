#!/usr/bin/env python3
"""Offline controls for PAS lifecycle and both reset paths."""

import json
from pathlib import Path
import re
import struct
import unittest

from check_modem_lifecycle_ring import postcheck_error, score


ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "verify/sensor-modem-0405/static-preflight.json").read_text())
REAL = ROOT / "logs/ring-modem-pas-0405-ci541.txt"
RAW = ROOT / "logs/raw/ring-modem-pas-0405-ci541.bin"
POST = json.loads((ROOT / "verify/sensor-modem-0405/device-after.json").read_text())
STAMP = "1797981600"
START = [
    "debug_log_init: Error!! gPanicBase is still not initialized",
    "MARBLE MODEM PASQ0404: begin pas=4 meta=0xf5000000 load=0x8bc00000+0x13200000",
    "MARBLE MODEM PASQ0404: init ret=0 r1=0 r2=0",
    "MARBLE MODEM MEMSETUP0405: ret=0 r1=0 r2=0",
]
LOADS = [
    f"MARBLE MODEM LOAD0405: seg={s['index']} paddr={s['paddr']} dst={s['destination']} "
    f"filesz={s['filesz']} memsz={s['memsz']}" for s in REPORT["modem_pt_loads"]
]
AUTH = "MARBLE MODEM AUTH0405: ret=0 r1=0 r2=0"
ACCEPT = "MARBLE MODEM LIFECYCLE0405: auth accepted, MPSS remains running"
SHUT = "MARBLE MODEM FAILSHUT0405: ret=0 r1=0 r2=0"
END = ["boot-args = " + REPORT["boot_line"], "MARBLE RTC: clock set from marbletime=" + STAMP,
       "MARBLE GLINK: PSCI SYSTEM_RESET"]
GOOD = START + LOADS + [AUTH, ACCEPT] + END
WORKER = json.loads((ROOT / "verify/sensor-modem-0406/static-preflight.json").read_text())
WORKER_STAMP = "1798008600"
ARM = f"MARBLE MODEM ARM0406: pas=4 adsp=0 reboot=1 marbletime={WORKER_STAMP} wait_ms=15000"
RESET = f"MARBLE MODEM RESET0406: PSCI SYSTEM_RESET marbletime={WORKER_STAMP}"
WORKER_GOOD = START + LOADS + [AUTH, ACCEPT, ARM, "other log", RESET, "another log"]

ASSIGN_REPORT = json.loads(
    (ROOT / "verify/sensor-modem-0416/static-preflight.json").read_text())
ASSIGN_STAMP = "1798250394"
ASSIGN_LOW = 0xa9000000
ASSIGN_HANDOFF = (
    "MARBLE MODEM LOW0415: low=0xa9000000 end=0xa9290000 "
    "image=0xa8000000/0xad000000 seg=0xa8fff000/0xa960f000 high=0x840400000")
ASSIGN_PREPARED = (
    "MARBLE MODEM MPASSIGN0416: prepared low=0xa9000000 args=0xa9004000 "
    "map=0xa9004040 src=0xa9004000 dst=0xa9004080 ext=0xa90040c0 "
    "bytes=0x280000/0x100")
ASSIGN_RESULT = (
    "MARBLE MODEM MPASSIGN0416: ret=0 r1=0 r2=0 resumed=0 busy=0 assigned=1")


def assign_report():
    report = dict(ASSIGN_REPORT)
    report["boot_line"] = re.sub(r"marblemodemlow=[^ ]+", "marblemodemlow=0xa9000000",
                                 report["boot_line"])
    report["modem_low"] = dict(image_bytes=0x5000000,
        segments=[[0xfff000, 0x610000, 0x840400000]])
    return report


def check(lines, state="recovery", report=REPORT, **kwargs):
    stamp = WORKER_STAMP if report is WORKER else STAMP
    return score("\r\n".join(lines), report, stamp, state, **kwargs)


def capture(lines, state="recovery"):
    data = "\r\n".join(lines).encode()
    size = 4 << 20
    header = struct.pack("<8sIIQQ", b"SWEETLOG", 1, size, len(data), 7)
    return dict(postcheck=dict(POST, state=state, pre_ring_total=len(data), pre_ring_sequence=7),
                raw=header.ljust(4096, b"\0") + data.ljust(size, b"\0"))


class RingTest(unittest.TestCase):
    def test_relocated_metadata_matches_original_image(self):
        report = dict(REPORT, modem_low=dict(image_bytes=0x9000000,
                                              segments=[[0xfff000, 0x600000, 0x840400000]]))
        record = ("MARBLE MODEM LOW0415: low=0xa9000000 end=0xa9290000 "
                  "image=0xa8000000/0xb1000000 seg=0xa8fff000/0xa95ff000 high=0x840400000")
        log = [line.replace("0xf5000000", "0xa9000000") for line in GOOD]
        result = check([record] + log, report=report)
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["modem_low"]["metadata"], "0xa9000000")
        for bad in (log, [record] + GOOD, [record, record] + log, log + [record],
                    [record.replace("a9290000", "a92a0000")] + log,
                    [record.replace("840400000", "840500000")] + log,
                    [record.replace("a8fff000", "a8ffe000")] + log):
            self.assertFalse(check(bad, report=report)["passed"])

    def test_mp_assign_success_is_ordered_and_bound_to_handoff(self):
        report = assign_report()
        boot_args = "boot-args = " + report["boot_line"]
        base = [line.replace("0xf5000000", "0xa9000000").replace(WORKER_STAMP, ASSIGN_STAMP)
                for line in WORKER_GOOD]
        init_index = next(i for i, line in enumerate(base)
                          if line.startswith("MARBLE MODEM PASQ0404: init"))
        base[init_index:init_index] = [
            "MARBLE MODEM ACTIVE0408: rc=0 out=0xdf030/340 in=0/0 existed=0 entry=0 ring=0",
            "MARBLE MODEM GLINK0409: rc=0 desc=0xdf198/32 tx=0xdf1c8/16384 rx=0/0 version=1/0 poll=0 ring=0",
            ASSIGN_PREPARED,
            ASSIGN_RESULT,
        ]
        lines = [boot_args, ASSIGN_HANDOFF] + base
        result = score("\r\n".join(lines), report, ASSIGN_STAMP, "recovery",
                       return_mode="unaided", **capture(lines))
        self.assertTrue(result["passed"], result)
        self.assertTrue(result["modem_low"]["shared_memory_assigned"])
        self.assertTrue(result["mp_assign"]["assigned"])
        self.assertEqual(result["mp_assign"]["shared_pa"], "0xa9010000")
        self.assertEqual(result["mp_assign"]["shared_bytes"], "0x280000")

        for bad in (ASSIGN_PREPARED.replace("map=0xa9004040", "map=0xa9000000"),
                    ASSIGN_RESULT.replace("assigned=1", "assigned=0"),
                    ASSIGN_RESULT.replace("ret=0", "ret=0xfffffff3"),
                    ASSIGN_PREPARED + "\r\n" + ASSIGN_PREPARED):
            altered = [line.replace(ASSIGN_PREPARED, bad) for line in lines]
            failed = score("\r\n".join(altered), report, ASSIGN_STAMP, "recovery",
                           return_mode="unaided", **capture(altered))
            self.assertFalse(failed["passed"], failed)
            self.assertFalse(failed.get("modem_low", {}).get("shared_memory_assigned", False))

    def test_ordered_success(self):
        result = check(GOOD)
        self.assertTrue(result["passed"], result["errors"])
        self.assertEqual(result["loaded_segments"], 30)
        self.assertTrue(check([line.replace("r2=0", "r2=0x1") for line in GOOD])["passed"])

    def test_identity_and_selectors(self):
        self.assertTrue(check(["MARBLE ADSP: disabled (marbleadsp=1)"] + GOOD)["passed"])
        for lines in ([f"marbletime={STAMP}0"] + GOOD, GOOD[:-3] + END[-1:],
                      [f"marbletime={STAMP}0"] + GOOD[:-3] + END[-1:], ["marbleadsp=1"] + GOOD,
                      ["boot-args = marblemodempas=99"] + GOOD, ["\tmarblereboot=0"] + GOOD):
            self.assertFalse(check(lines)["passed"])
        with self.assertRaises(ValueError):
            score("\n".join(GOOD), REPORT, "0", "recovery")
        self.assertEqual(check(START + END[-1:])["cleanup"], "unverified-identity")

    @unittest.skipUnless(REAL.is_file(), "private 0405 ring is not checked in")
    def test_real_0405(self):
        result = score(REAL.read_text(errors="replace"), REPORT, STAMP, "recovery")
        self.assertTrue(result["lifecycle_passed"])
        self.assertFalse(result["passed"])
        self.assertEqual(result["errors"], ["expected one automatic PSCI reset at end of ring"])
        result["ring"] = str(REAL.relative_to(ROOT))
        expected = ROOT / "verify/sensor-modem-0405/ring-verdict.json"
        self.assertEqual((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode(),
                         expected.read_bytes())

    @unittest.skipUnless(REAL.is_file() and RAW.is_file(), "private 0405 capture is not checked in")
    def test_real_postcheck(self):
        self.assertIsNone(postcheck_error(POST, RAW.read_bytes(), REAL.read_bytes(), "recovery"))

    def test_worker_reset(self):
        lifecycle = START + LOADS + [AUTH, ACCEPT]
        result = check(WORKER_GOOD, report=WORKER)
        self.assertTrue(result["ring_passed"])
        self.assertTrue(result["reset_requested"])
        self.assertFalse(result["passed"])
        self.assertFalse(result["automatic_reset"])
        self.assertFalse(check(WORKER_GOOD)["passed"])
        self.assertFalse(check(GOOD, report=WORKER)["ring_passed"])
        self.assertFalse(check(GOOD[:-1] + [ARM, RESET, END[-1]])["passed"])
        for tail in ([ARM], [RESET], [RESET, ARM], [ARM, ARM, RESET], [ARM, RESET, RESET],
                     [ARM, RESET, END[-1]], [ARM, RESET, "OTHER: PSCI SYSTEM_RESET"],
                     [ARM.replace("15000", "1500"), RESET], [ARM.replace("pas=4", "pas=99"), RESET]):
            result = check(lifecycle + ["boot-args = " + WORKER["boot_line"]] + tail, report=WORKER)
            self.assertTrue(result["lifecycle_passed"])
            self.assertFalse(result["reset_requested"])
            self.assertFalse(result["ring_passed"])
        self.assertFalse(check(lifecycle[:-1] + [ARM, ACCEPT, RESET], report=WORKER)["ring_passed"])
        stale = check(lifecycle + [ARM, RESET + "0"], report=WORKER)
        self.assertFalse(stale["identity_match"])
        self.assertFalse(stale["passed"])

    def test_unaided_return(self):
        for state in ("recovery", "device"):
            evidence = capture(WORKER_GOOD, state)
            for mode in ("unaided", "manual", "unknown"):
                with self.subTest(state=state, mode=mode):
                    result = check(WORKER_GOOD, state, WORKER, return_mode=mode, **evidence)
                    self.assertTrue(result["ring_passed"] and result["postcheck_passed"])
                    self.assertEqual(result["passed"], mode == "unaided")
                    self.assertEqual(result["automatic_reset"], result["passed"])

    def test_return_state_matches_postcheck(self):
        for observed, captured in (("device", "recovery"), ("recovery", "device"),
                                   ("unknown", "recovery"), ("unknown", "device"),
                                   ("unknown", "unknown")):
            with self.subTest(observed=observed, captured=captured):
                result = check(WORKER_GOOD, observed, WORKER, return_mode="unaided",
                               **capture(WORKER_GOOD, captured))
                self.assertTrue(result["ring_passed"])
                self.assertFalse(result["postcheck_passed"])
                self.assertFalse(result["automatic_reset"])
                self.assertFalse(result["passed"])

    def test_worker_selectors(self):
        for extra in ("", " ufslogsecs=2", " marblepasq=1", " marblelog=1", " marblepasq"):
            with self.subTest(extra=extra):
                lines = ["boot-args = " + WORKER["boot_line"] + extra] + WORKER_GOOD
                result = check(lines, report=WORKER, return_mode="unaided", **capture(lines))
                self.assertEqual(result["ring_passed"], not extra)
                self.assertEqual(result["passed"], not extra)

    def test_worker_requires_matching_postcheck(self):
        evidence = capture(WORKER_GOOD)
        raw, post = evidence["raw"], evidence["postcheck"]
        cases = [dict(raw=raw), dict(postcheck=post), dict(evidence, raw=raw[:-1]),
                 dict(evidence, raw=b"?" + raw[1:]), capture(WORKER_GOOD[:-1] + ["ANOTHER LOG"])]
        for field, value in (("passed", False), ("state", "device"), ("product", "other"),
                             ("device_writes", True), ("hfs_signature", "H+"), ("hfs_block_size", 8192),
                             ("hfs_total_blocks", 1), ("hfs_free_blocks", 0), ("hfs_free_blocks", None),
                             ("pre_ring_sequence", 8), ("pre_ring_total", 1)):
            cases.append(dict(evidence, postcheck={**post, field: value}))
        for i, case in enumerate(cases):
            with self.subTest(case=i):
                result = check(WORKER_GOOD, report=WORKER, return_mode="unaided", **case)
                self.assertTrue(result["ring_passed"])
                self.assertFalse(result["postcheck_passed"])
                self.assertFalse(result["passed"])

    def test_worker_failure_cleanup(self):
        interrupted = check(START + LOADS[:5] + [ARM, RESET], report=WORKER)
        self.assertFalse(interrupted["reset_requested"])
        self.assertEqual(interrupted["cleanup"], "missing")
        refused = START[:2] + [START[2].replace("ret=0", "ret=0x1"), ARM, RESET]
        self.assertTrue(check(refused, report=WORKER)["reset_requested"])
        late = check(START + [ARM, SHUT, RESET], report=WORKER)
        self.assertEqual(late["cleanup"], "order-or-reset-unverified")
        failed = START + LOADS[:5] + [SHUT, ARM]
        for tail in ([], [RESET]):
            result = check(failed + tail, report=WORKER)
            self.assertEqual(result["cleanup"], "succeeded")
            self.assertFalse(result["lifecycle_passed"])
            self.assertEqual(result["reset_requested"], bool(tail))
            self.assertFalse(result["passed"])

    def test_shape_order_and_status(self):
        for lines in (START + LOADS[:-1], START + LOADS * 2, START + LOADS[::-1],
                      START + [LOADS[0].replace("filesz=7204", "filesz=7205")] + LOADS[1:],
                      START + [AUTH] + LOADS, START + LOADS + [SHUT]):
            self.assertFalse(check(lines + [AUTH, ACCEPT] + END)["passed"])
        self.assertFalse(check(START + [AUTH] + LOADS + [ACCEPT] + END)["passed"])
        self.assertFalse(check([line.replace("r1=0", "r1=0x1") for line in GOOD])["passed"])

    def test_failure_shutdown(self):
        refused = START[:2] + [START[2].replace("ret=0", "ret=0xffcfffe5")]
        self.assertEqual(check(refused + END)["cleanup"], "not-required")
        for path in (START[:3] + [START[3].replace("r1=0", "r1=0x1")], START + LOADS[:5],
                     START + LOADS + [AUTH.replace("ret=0", "ret=0x1")]):
            for tail, expected in (([], "missing"), ([SHUT], "succeeded"),
                                   ([SHUT.replace("r1=0", "r1=0x1")], "failed"),
                                   ([SHUT, SHUT], "order-or-reset-unverified")):
                result = check(path + tail + END)
                self.assertFalse(result["passed"])
                self.assertEqual(result["cleanup"], expected)

    def test_safety_and_return(self):
        for fault in ("XPU violation", "XPU_ERROR", "Data Abort", "apps_smmu: CB fault", "panic(cpu 1)"):
            self.assertFalse(check([fault] + GOOD)["passed"])
        for lines in (GOOD[:-1], GOOD + END[-1:], GOOD + ["after reset"]):
            self.assertFalse(check(lines)["passed"])
        self.assertTrue(check(GOOD, "device")["passed"])
        result = check(GOOD, "unknown")
        self.assertTrue(result["ring_passed"])
        self.assertFalse(result["passed"])


if __name__ == "__main__":
    unittest.main()
