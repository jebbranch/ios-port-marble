#!/usr/bin/env python3
"""Synthetic 0407 scorer controls and a real 0406 negative control."""
import copy
import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_modem_ready_ring import score
import test_modem_lifecycle_ring as lifecycle_test


ROOT = Path(__file__).resolve().parents[1]
STAMP = "1798060007"
REPORT = copy.deepcopy(lifecycle_test.WORKER)
REPORT["boot_line"] = REPORT["boot_line"].replace(lifecycle_test.WORKER_STAMP, STAMP) + " marblemodemready=1"
REPORT["modem_ready_observation"] = dict(smem_pa="0x80900000", smem_bytes=0x200000,
                                         pid=[0, 1], inbound_item=435,
                                         window_ms=15000, interval_ms=100, readonly=True)
OBS = f"MARBLE MODEM OBS0407: smem=0x80900000 size=0x200000 pid=0/1 in=435 readonly=1 map_rc=0 marbletime={STAMP}"
ARM = lifecycle_test.ARM.replace(lifecycle_test.WORKER_STAMP, STAMP)
RESET = lifecycle_test.RESET.replace(lifecycle_test.WORKER_STAMP, STAMP)


def snapshot(phase, seq, value=0, rc=0):
    if rc:
        return [f"MARBLE MODEM LOC0407: phase={phase} seq={seq} rc={rc} part=0/0 cl=0 free=0/0 item=0/0",
                f"MARBLE MODEM SMP2P0407: phase={phase} seq={seq} hdr=0/0/0/0/0 index=-1 value={value:#x}"]
    return [f"MARBLE MODEM LOC0407: phase={phase} seq={seq} rc=0 part=0x100/0x1000 cl=32 free=0x188/0x1000 item=0x130/344",
            f"MARBLE MODEM SMP2P0407: phase={phase} seq={seq} hdr=0x504d5324/0x101/0x1/0x10010/0 index=0 value={value:#x}"]


def summary(valid=151, clear=1, fresh=1, fatal=0):
    return (f"MARBLE MODEM READY0407: samples=151 valid={valid} clear={clear} "
            f"fresh={fresh} fatal={fatal} auth=1 interval_ms=100 window_ms=15000")


def fixture(pre=0, post=2, pre_rc=0, post_rc=0, transitions=None, end=None):
    return (["boot-args = " + REPORT["boot_line"]] + lifecycle_test.START[:2]
            + [OBS] + snapshot(0, 0, pre, pre_rc) + lifecycle_test.START[2:]
            + lifecycle_test.LOADS + snapshot(1, 1, pre, pre_rc)
            + [lifecycle_test.AUTH, lifecycle_test.ACCEPT] + snapshot(2, 2, post, post_rc)
            + [ARM] + (transitions or []) + [end or summary(), RESET])


def capture(lines, state="device"):
    data = "\r\n".join(lines).encode()
    size = 4 << 20
    raw = struct.pack("<8sIIQQ", b"SWEETLOG", 1, size, len(data), 42).ljust(4096, b"\0")
    raw += data.ljust(size, b"\0")
    post = dict(lifecycle_test.POST, state=state, pre_ring_total=len(data), pre_ring_sequence=42)
    return dict(postcheck=post, raw=raw)


def check(lines, state="device", mode="unaided", report=REPORT):
    return score("\r\n".join(lines), report, STAMP, state, return_mode=mode,
                 **capture(lines, state))


class ReadyRingTest(unittest.TestCase):
    def test_active_smp2p_ready_after_outbound_creation(self):
        report = copy.deepcopy(REPORT)
        report["boot_line"] += " marblemodemactive=1"
        report["modem_ready_observation"]["readonly"] = False
        lines = fixture(pre_rc=-7, post_rc=-7,
                        transitions=(snapshot(3, 3, value=0, rc=-24)
                                     + snapshot(3, 4, value=6)),
                        end=summary(valid=149, clear=0, fresh=0))
        active_obs = f"MARBLE MODEM OBS0408: smem=0x80900000 size=0x200000 pid=0/1 in=435 active=1 readonly=0 map_rc=0 marbletime={STAMP}"
        lines[lines.index(OBS)] = active_obs
        lines.insert(next(i for i, line in enumerate(lines)
                          if "MARBLE MODEM PASQ0404: init ret=" in line),
                     "MARBLE MODEM ACTIVE0408: rc=0 out=0xe3070/340 in=0/0 existed=0 entry=0 ring=0 mutex=0x1f43000 ipcc=0xed18000")
        result = score("\r\n".join(lines), report, STAMP, "device",
                       return_mode="unaided", **capture(lines))
        self.assertTrue(result["passed"], result)
        self.assertTrue(result["fresh_ready"] and result["active_ready"])
        self.assertEqual(result["outcome"], "active_smp2p_ready_observed")

    def test_fresh_ready_both_return_targets(self):
        for state in ("device", "recovery"):
            result = check(fixture(), state)
            self.assertTrue(result["passed"], result)
            self.assertTrue(result["diagnostic_complete"] and result["fresh_ready"])
            self.assertEqual(result["outcome"], "fresh_ready_observed")
            self.assertEqual(result["calculated"], dict(samples=151, valid=151, clear=1, fresh=1, fatal=0))

    def test_negative_observations_complete(self):
        cases = [
            (fixture(post=0, end=summary(fresh=0)), "ready_not_observed"),
            (fixture(pre=2, end=summary(clear=0, fresh=0)), "stale_or_no_edge"),
            (fixture(pre_rc=-7, post_rc=-7, end=summary(valid=0, clear=0, fresh=0)), "no_valid_smp2p_observation"),
            (fixture(pre_rc=-7, end=summary(clear=0, fresh=0)), "stale_or_no_edge"),
        ]
        for lines, outcome in cases:
            with self.subTest(outcome=outcome):
                result = check(lines)
                self.assertTrue(result["passed"] and result["diagnostic_complete"], result)
                self.assertFalse(result["fresh_ready"])
                self.assertEqual(result["outcome"], outcome)

    def test_compressed_transition_counts(self):
        transitions = snapshot(3, 52, value=0, rc=-7) + snapshot(3, 102, value=2)
        result = check(fixture(post=0, transitions=transitions, end=summary(valid=101)))
        self.assertTrue(result["passed"] and result["fresh_ready"], result)
        self.assertEqual(result["calculated"]["valid"], 101)
        transitions = snapshot(3, 51, value=0) + snapshot(3, 152, value=2)
        result = check(fixture(pre=2, transitions=transitions))
        self.assertTrue(result["passed"] and result["fresh_ready"], result)

    def test_fatal_has_no_ready_claim(self):
        result = check(fixture(post=3, end=summary(fatal=1)))
        self.assertTrue(result["passed"] and result["diagnostic_complete"], result)
        self.assertFalse(result["fresh_ready"])
        self.assertEqual(result["outcome"], "fatal_observed")

    def test_value_masks(self):
        for pre, post, clear, fresh, fatal in ((0x100, 0x102, 1, 1, 0),
                                               (0, 4, 1, 0, 0), (4, 5, 1, 0, 1)):
            result = check(fixture(pre=pre, post=post,
                                   end=summary(clear=clear, fresh=fresh, fatal=fatal)))
            self.assertTrue(result["passed"], result)
            self.assertEqual(result["fresh_ready"], bool(fresh and not fatal))

    def test_invalid_baseline_is_not_clear(self):
        result = check(fixture(pre_rc=-7, end=summary()))
        self.assertFalse(result["passed"] or result["fresh_ready"])
        self.assertIn("READY0407 summary does not match the logged observation sequence", result["observation_errors"])

    def test_duplicate_missing_and_order(self):
        good = fixture()
        cases = [good + [OBS], good + [summary()], good + snapshot(3, 2, 2),
                 [line for line in good if "OBS0407:" not in line],
                 [line for line in good if "SMP2P0407: phase=1" not in line],
                 [line.replace("phase=2 seq=2", "phase=1 seq=2") for line in good],
                 [line.replace("phase=2 seq=2", "phase=2 seq=1") for line in good]]
        for lines in cases:
            result = check(lines)
            self.assertFalse(result["passed"] or result["diagnostic_complete"] or result["fresh_ready"], result)
        lines = good[:]
        index = lines.index(ARM)
        lines[index], lines[index + 1] = lines[index + 1], lines[index]
        self.assertFalse(check(lines)["passed"])

    def test_conflicting_config_and_summary(self):
        good = fixture()
        for before, after in (("readonly=1", "readonly=0"), ("map_rc=0", "map_rc=12"),
                              ("size=0x200000", "size=0x100000"),
                              ("samples=151", "samples=150"), ("valid=151", "valid=150"),
                              ("interval_ms=100", "interval_ms=50"), ("auth=1", "auth=0"),
                              ("fresh=1", "fresh=0"), ("clear=1", "clear=0")):
            lines = [line.replace(before, after) for line in good]
            self.assertFalse(check(lines)["passed"], (before, after))
        self.assertFalse(check(good + [" marblemodemready=0"])["passed"])
        report = copy.deepcopy(REPORT)
        report["modem_ready_observation"]["inbound_item"] = 428
        self.assertFalse(check(good, report=report)["passed"])
        report = copy.deepcopy(REPORT)
        report["boot_line"] = report["boot_line"].replace(" marblemodemready=1", "")
        self.assertFalse(check(good, report=report)["passed"])

    def test_bad_valid_snapshot_rejected(self):
        good = fixture()
        for before, after in (("hdr=0x504d5324/0x101/0x1", "hdr=0x504d5324/0x101/0x2"),
                              ("/0x10010/0 index=0", "/0x10010/0 index=16"),
                              ("item=0x130/344", "item=0x130/336"),
                              ("part=0x100/0x1000", "part=0x100/0x200000")):
            self.assertFalse(check([line.replace(before, after) for line in good])["passed"])

    def test_return_and_capture_required(self):
        for mode in ("unknown", "manual"):
            result = check(fixture(), mode=mode)
            self.assertTrue(result["diagnostic_complete"])
            self.assertFalse(result["passed"] or result["fresh_ready"])
        lines = fixture()
        result = score("\r\n".join(lines), REPORT, STAMP, "device", return_mode="unaided")
        self.assertFalse(result["passed"] or result["fresh_ready"])

    @unittest.skipUnless((ROOT / "logs/ring-modem-pas-0406-ci542.txt").is_file(),
                         "private 0406 capture is not checked in")
    def test_real_0406_has_no_0407_observations(self):
        text = (ROOT / "logs/ring-modem-pas-0406-ci542.txt").read_bytes()
        post = json.loads((ROOT / "verify/sensor-modem-0406/device-after.json").read_text())
        raw = (ROOT / "logs/raw/ring-modem-pas-0406-ci542.bin").read_bytes()
        report = lifecycle_test.WORKER
        result = score(text, report, lifecycle_test.WORKER_STAMP, "device",
                       return_mode="unaided", postcheck=post, raw=raw)
        self.assertTrue(result["lifecycle"]["passed"])
        self.assertFalse(result["passed"] or result["diagnostic_complete"] or result["fresh_ready"])


if __name__ == "__main__":
    unittest.main()
