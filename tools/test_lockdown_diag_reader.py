#!/usr/bin/env python3
"""LD1 reader positive and refusal cases; no device I/O."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read_lockdown_diag import decode

STAMP = '1797318352'
ARM = f'\nMARBLE LD1 arm marbletime={STAMP} actors=64 records=2048 misc=32\n'
ACTOR = '\nMARBLE LD1 actor a=0 pid=75 uid=101 who=1\n'


def msg(n, phase, ident=1203, slot=0):
    return f'\nMARBLE LD1 msg a={slot} n={n} us={n + 100} tid=1234 ph={phase} id={ident} sz=96 rc=0 dst=725 rp=7475\n'


def ring(data):
    data = data.encode()
    header = struct.pack('<8sIIQQ', b'SWEETLOG', 1, 4 << 20, len(data), 3)
    return header.ljust(4096, b'\0') + data.ljust(4 << 20, b'\0')


DATA = ARM + ACTOR + msg(0, 1) + msg(1, 2) + msg(2, 3) + msg(3, 4, 0)
EXIT = '\nMARBLE LD1 exit us=120 pid=75 uid=101 who=1 rv=0 self=1 mh=100000000 pc=18001 lr=10002\n'
COUNTS = '\nMARBLE LD1 counts pid=75 uid=101 send=1/1/1 wait=1 recv=0/0 req=1/0 rep=0/0 err=0 events=4\n'


class Reader(unittest.TestCase):
    def test_live_and_exited(self):
        for data in (DATA, DATA + EXIT + COUNTS):
            result = decode(ring(data), STAMP)
            self.assertEqual(result['observed']['client_1203_sent'], 1)
            self.assertEqual(result['observed']['server_1203_copied'], 0)

    def test_delivery_and_reordered_append(self):
        data = DATA + msg(4, 5, 1303) + msg(5, 6, 1303)
        data += '\nMARBLE LD1 actor a=1 pid=89 uid=102 who=2\n' + msg(0, 5, slot=1) + msg(1, 6, slot=1)
        self.assertEqual(decode(ring(data), STAMP)['observed']['server_1203_copied'], 1)
        reverse = ARM + msg(1, 2) + msg(0, 1) + ACTOR
        self.assertEqual(len(decode(ring(reverse), STAMP)['actors'][0]['messages']), 2)

    def test_refusals(self):
        bad = [DATA + ARM, DATA + ACTOR, DATA + msg(2, 3), DATA.replace(msg(1, 2), ''),
               DATA + EXIT, DATA + COUNTS, DATA + EXIT + COUNTS.replace('req=1/0', 'req=0/0'),
               DATA + '\nMARBLE LD1 limit actors\n', DATA + '\nMARBLE LD1 limit records\n',
               DATA + '\nMARBLE LD1 drop format\n', DATA + msg(4, 9), DATA + msg(0, 1, slot=1),
               DATA[:-1], DATA + 'marbletime=1797304270\n', DATA.replace('rc=0 ', 'rc=no ')]
        for data in bad:
            with self.subTest(data=data[-100:]), self.assertRaises(ValueError):
                decode(ring(data), STAMP)
        with self.assertRaises(ValueError):
            decode(ring(DATA), STAMP, b'wrong text')
        with self.assertRaises(ValueError):
            decode(ring(DATA)[:-1], STAMP)


if __name__ == '__main__':
    unittest.main()
