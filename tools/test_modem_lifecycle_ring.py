#!/usr/bin/env python3
"""Offline controls for the 0405 scorer using the committed MDT preflight."""

import json
from pathlib import Path
import unittest

from check_modem_lifecycle_ring import score


REPORT = json.loads((Path(__file__).resolve().parents[1] /
                     "verify/sensor-modem-0405/static-preflight.json").read_text())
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


def check(lines, state="recovery"):
    return score("\r\n".join(lines), REPORT, STAMP, state)


class RingTest(unittest.TestCase):
    def test_ordered_success(self):
        result = check(GOOD)
        self.assertTrue(result["passed"], result["errors"])
        self.assertEqual(result["loaded_segments"], 30)
        self.assertTrue(check([line.replace("r2=0", "r2=0x1") for line in GOOD])["passed"])

    def test_identity_and_selectors(self):
        for lines in ([f"marbletime={STAMP}0"] + GOOD, GOOD[:-3] + END[-1:],
                      [f"marbletime={STAMP}0"] + GOOD[:-3] + END[-1:], ["marbleadsp=1"] + GOOD):
            self.assertFalse(check(lines)["passed"])
        with self.assertRaises(ValueError):
            score("\n".join(GOOD), REPORT, "0", "recovery")
        self.assertEqual(check(START + END[-1:])["cleanup"], "unverified-identity")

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
