#!/usr/bin/env python3
"""Synthetic launchd job and boot identity regression tests. No phone access."""
import struct
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read_lockdown_jobs import summarize

STAMP = '1797318352'
BOOT = f'1969-12-31 16:00:57.924367 <Notice>: boot-args = serial=3 marbletime={STAMP}\n'.encode()
DATA = BOOT + b'MARBLE PROCS: 75 lockdownd\n'
RAW = struct.pack('<8sIIQQ', b'SWEETLOG', 1, 4 << 20, len(DATA), 1).ljust(4096, b'\0') + DATA.ljust(4 << 20, b'\0')


def job(pid, start, name, label):
    prefix = f'1969-12-31 16:01:{start:02d}.000000 (user/501/com.apple.{label} [{pid}]) <Notice>: '
    return (prefix + 'service state: running\n' + prefix + f'Successfully spawned {name}[{pid}] because speculative\n').encode()


CLIENT = job(75, 0, 'lockdownd', 'mobile.lockdown')
START = job(89, 0, 'fairplayd.H2', 'fairplayd.H2')
END = b'1969-12-31 16:01:00.022658 (user/501/com.apple.fairplayd.H2 [89]) <Notice>: exited due to exit(0)\n'
LOG = BOOT + CLIENT + START + END


class Jobs(unittest.TestCase):
    def test_pair(self):
        log = LOG + job(99, 10, 'fairplayd.H2', 'fairplayd.H2')
        result = summarize(log, RAW, STAMP)
        self.assertEqual(result['first_us'], 22658)
        self.assertEqual(result['exits'], {'exit(0)': 1})
        self.assertEqual(result['fairplayd_running_without_exit'], 1)
        self.assertTrue(result['lockdownd_without_exit'])

    def test_signal_and_failure(self):
        for reason, status in [(b'signal(9)', 'other'), (b'exit(1)', 'exit(1)')]:
            result = summarize(LOG.replace(b'exit(0)', reason), RAW, STAMP)
            self.assertEqual(result['exits'], {status: 1})

    def test_invalid(self):
        for log in [BOOT + LOG, LOG[:-1], LOG + END, LOG + START, LOG.replace(b'serial=3', b'serial=1'),
                    LOG.replace(b'75', b'76'), LOG.replace(b'fairplayd.H2[89]', b'fairplayd.H2[92]'),
                    LOG.replace(b'00.022658', b'00.0'), LOG.replace(b'01:00.022658', b'00:59.000000'),
                    LOG.replace(START, b''), LOG + b'marbletime=1797304270\n']:
            with self.assertRaises(ValueError):
                summarize(log, RAW, STAMP)


if __name__ == '__main__':
    unittest.main()
