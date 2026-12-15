#!/usr/bin/env python3
"""Read complete lockdownd SMP2 rounds from a raw 0381 SWEETLOG capture."""
import argparse
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_native_metal import SMP2_MARKERS


def require(ok, message):
    if not ok:
        raise ValueError(message)


def window(raw):
    size = 4 << 20
    require(len(raw) == 4096 + size, 'incomplete ring region')
    magic, version, capacity, total, seq = struct.unpack_from('<8sIIQQ', raw)
    require((magic, version, capacity) == (b'SWEETLOG', 1, size) and seq and total, 'bad header')
    data = raw[4096:]
    cut = max(0, total - size) % size
    return (data[cut:] + data[:cut])[:total], total, seq


# Use the formats checked against the kernel. Match entire records to catch
# torn writes, even when the last frame happens to end on a hex digit.
FIELDS = {'%u': r'([0-9]{1,10})', '%d': r'(-?[0-9]{1,10})', '%llu': r'([0-9]{1,20})',
          '%llx': r'([a-fA-F0-9]{1,16})', '%s': r'([a-zA-Z0-9_,.-]+)'}
FORMATS = [re.compile(re.sub(r'%ll[ux]|%[dus]', lambda m: FIELDS[m[0]], re.escape(fmt.decode())))
           for fmt in SMP2_MARKERS]


def records(data):
    for i, line in enumerate(data.split(b'\n'), 1):
        if b'MARBLE SMP2' not in line:
            continue
        text = line.decode('ascii', 'replace')
        match = next((m for pat in FORMATS if (m := pat.fullmatch(text))), None)
        require(match, f'line {i}: malformed SMP2 record')
        yield text.split()[2], match.groups(), text


def decode(raw, stamp, decoded=None):
    data, total, seq = window(raw)
    require(decoded is None or decoded == data, 'decoded text differs from raw window')
    require(re.fullmatch(r'[1-9][0-9]{9}', stamp), 'invalid expected marbletime')
    require(set(re.findall(rb'marbletime=(\d+)', data)) == {stamp.encode()}, 'missing or mixed boot identity')
    require(b'MARBLE SMP2' not in data.rsplit(b'\n', 1)[-1], 'torn final record')
    cfg = f'MARBLE CFG1: marbletime={stamp} cfg=m1 touch=0/1 noconsole=1 batt=0 glink=0 i2c=0 logsecs=1 wpa=0\n'
    wrapped = total > len(data)
    result = dict(marbletime=stamp, total=total, seq=seq, wrapped=wrapped,
                  cfg1=data.count(cfg.encode()) == 1, armed=False, rounds=[])
    current = last = None
    for kind, fields, text in records(data):
        if kind == 'arm':
            require(not result['armed'] and current is None and last is None, 'duplicate or late arm')
            require(fields == (stamp, 'lockdownd', '0'), 'wrong target or arm failure')
            result['armed'] = True
            continue
        if kind == 'begin':
            boot, s = fields
            require(boot == stamp and (result['armed'] or wrapped), 'missing arm or wrong boot')
            require(current is None and int(s) < 40, 'missing done or invalid round')
            require((last is None and (wrapped or s == '0')) or
                    (last is not None and int(s) == last + 1), 'missing or repeated round')
            current = dict(s=int(s), tasks={})
            continue
        if wrapped and current is None and last is None:
            # The window can begin in an older sample. Never attach its tail.
            continue
        require(kind != 'drop', 'SMP2 format drop')
        require(current is not None and int(fields[0]) == current['s'], 'unmatched sample index')
        tasks = current['tasks']
        if kind == 'done':
            scanned, matched, sampled = map(int, fields[1:])
            require(scanned >= matched == len(tasks), 'task count mismatch')
            require(sampled == sum(bool(t.get('saved')) for t in tasks.values()), 'sample count mismatch')
            for task in tasks.values():
                threads = task.get('threads', {})
                require(len(threads) == task.get('saved', 0), 'missing thread registers')
                for thread in threads.values():
                    require(len(thread['bt']) == thread['n'], 'incomplete frame groups')
            current.update(scanned=scanned, matched=matched, sampled=sampled)
            result['rounds'].append(current)
            last, current = current['s'], None
            continue
        pid = fields[1]
        if kind in ('task', 'missing', 'fail'):
            require(pid not in tasks, 'duplicate task')
            if kind == 'fail':
                tasks[pid] = dict(error=text.split('why=')[1])
                continue
            require(fields[2] == 'lockdownd', 'unexpected process')
            if kind == 'missing':
                tasks[pid] = dict(error='missing')
                continue
            mh, region, slide, saved, skip, excess = fields[3:]
            require(int(saved) <= 64 and region in ('0', '1'), 'invalid snapshot')
            tasks[pid] = dict(mh=mh, region=int(region), slide=slide, saved=int(saved),
                              skip=int(skip), excess=int(excess), threads={})
            continue
        threads = tasks.get(pid, {}).get('threads')
        require(threads is not None, 'missing task header')
        tid = fields[2]
        if kind == 'regs':
            pc, lr, sp, n, stop = fields[3:]
            require(tid not in threads and int(n) <= 16, 'duplicate thread or impossible depth')
            require(stop in ('nofp', 'end', 'limit', 'read', 'align', 'order'), 'unknown stack stop')
            threads[tid] = dict(pc=pc, lr=lr, sp=sp, n=int(n), stop=stop, bt=[])
        else:
            require(kind == 'bt' and tid in threads, 'missing thread registers')
            thread = threads[tid]
            at, frames = int(fields[3]), fields[4:]
            require(at == len(thread['bt']) < thread['n'], 'missing or repeated frame group')
            count = min(4, thread['n'] - at)
            require(all(x == '0' for x in frames[count:]), 'nonzero padding')
            thread['bt'].extend(frames[:count])
    require(current is None, 'unfinished last round')
    require(result['rounds'], 'no complete SMP2 rounds')
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw', type=Path)
    ap.add_argument('marbletime')
    ap.add_argument('--text', type=Path, help='compare decoded log byte for byte')
    args = ap.parse_args()
    try:
        print(json.dumps(decode(args.raw.read_bytes(), args.marbletime,
                                args.text.read_bytes() if args.text else None), indent=2))
    except ValueError as exc:
        ap.error(str(exc))
