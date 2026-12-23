#!/usr/bin/env python3
"""Offline controls for PAS lifecycle and both reset paths."""

import json
from pathlib import Path
import unittest

from check_modem_lifecycle_ring import score


ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "verify/sensor-modem-0405/static-preflight.json").read_text())
REAL = ROOT / "logs/ring-modem-pas-0405-ci541.txt"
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
WORKER = dict(REPORT, modem_reset_path="pas4-worker-0406")
ARM = f"MARBLE MODEM ARM0406: pas=4 adsp=0 reboot=1 marbletime={STAMP} wait_ms=15000"
RESET = f"MARBLE MODEM RESET0406: PSCI SYSTEM_RESET marbletime={STAMP}"


def check(lines, state="recovery", report=REPORT):
    return score("\r\n".join(lines), report, STAMP, state)


class RingTest(unittest.TestCase):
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

    def test_worker_reset(self):
        lifecycle = START + LOADS + [AUTH, ACCEPT]
        valid = lifecycle + [ARM, "other log", RESET, "another log"]
        self.assertTrue(check(valid, report=WORKER)["passed"])
        self.assertFalse(check(valid)["passed"])
        self.assertFalse(check(GOOD, report=WORKER)["passed"])
        self.assertFalse(check(GOOD[:-1] + [ARM, RESET, END[-1]])["passed"])
        for tail in ([ARM], [RESET], [RESET, ARM], [ARM, ARM, RESET], [ARM, RESET, RESET],
                     [ARM, RESET, END[-1]], [ARM, RESET, "OTHER: PSCI SYSTEM_RESET"],
                     [ARM.replace("15000", "1500"), RESET], [ARM.replace("pas=4", "pas=99"), RESET]):
            result = check(lifecycle + END[:2] + tail, report=WORKER)
            self.assertTrue(result["lifecycle_passed"])
            self.assertFalse(result["automatic_reset"])
            self.assertFalse(result["passed"])
        self.assertFalse(check(lifecycle[:-1] + [ARM, ACCEPT, RESET], report=WORKER)["passed"])
        stale = check(lifecycle + [ARM, RESET + "0"], report=WORKER)
        self.assertFalse(stale["identity_match"])
        self.assertFalse(stale["passed"])

    def test_worker_failure_cleanup(self):
        interrupted = check(START + LOADS[:5] + [ARM, RESET], report=WORKER)
        self.assertFalse(interrupted["automatic_reset"])
        self.assertEqual(interrupted["cleanup"], "missing")
        refused = START[:2] + [START[2].replace("ret=0", "ret=0x1"), ARM, RESET]
        self.assertTrue(check(refused, report=WORKER)["automatic_reset"])
        failed = START + LOADS[:5] + [SHUT, ARM]
        for tail in ([], [RESET]):
            result = check(failed + tail, report=WORKER)
            self.assertEqual(result["cleanup"], "succeeded")
            self.assertFalse(result["lifecycle_passed"])
            self.assertEqual(result["automatic_reset"], bool(tail))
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
        for state in ("device", "unknown"):
            result = check(GOOD, state)
            self.assertTrue(result["ring_passed"])
            self.assertFalse(result["passed"])


if __name__ == "__main__":
    unittest.main()
