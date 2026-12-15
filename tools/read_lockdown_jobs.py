#!/usr/bin/env python3
"""Pair 20H392 launchd service lifetimes with a single SWEETLOG window."""
import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read_sample_ring import require, window

JOB = re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{6}) '
                 r'\(user/501/com\.apple\.(fairplayd\.H2|mobile\.lockdown) \[(\d+)\]\) <\w+>: (.*)$')
NAMES = {'fairplayd.H2': 'fairplayd.H2', 'mobile.lockdown': 'lockdownd'}


def summarize(log, raw, stamp):
    data, total, seq = window(raw)
    require(re.fullmatch(r'[1-9][0-9]{9}', stamp), 'invalid expected boot identity')
    require(log.endswith(b'\n'), 'unfinished log line')
    for buf in (log, data):
        require(set(re.findall(rb'marbletime=(\d+)', buf)) == {stamp.encode()}, 'missing or mixed boots')
    args = re.findall(rb'<Notice>: boot-args = ([^\r\n]+)', log)
    require(len(args) == 1 and args[0].endswith(b' marbletime=' + stamp.encode()), 'invalid launchd header')
    require(re.findall(rb'<Notice>: boot-args = ([^\r\n]+)', data) == args, 'boot arguments differ')
    snapshots = set(re.findall(rb'MARBLE PROCS: (\d+) lockdownd\r?\n', data))
    active, seen, closed, clients = {}, set(), [], set()
    throttles = Counter()
    for line_no, line in enumerate(log.decode('utf-8', 'replace').splitlines(), 1):
        if 'com.apple.fairplayd.H2' not in line and 'com.apple.mobile.lockdown' not in line:
            continue
        delay = re.search(r'\(user/501/com\.apple\.fairplayd\.H2\) <Notice>: service throttled by (\d+) seconds?$', line)
        if delay:
            throttles[int(delay[1])] += 1
        event = JOB.fullmatch(line)
        if not event:
            require(not re.search(r'com\.apple\.(?:fairplayd\.H2|mobile\.lockdown) \[', line),
                    f'line {line_no}: unknown job format')
            continue
        clock, label, pid, message = event.groups()
        now = datetime.strptime(clock, '%Y-%m-%d %H:%M:%S.%f')
        key = label, pid
        if message == 'service state: running':
            require(key not in seen, f'line {line_no}: duplicate running or PID reuse')
            active[key] = (now, line_no, False)
            seen.add(key)
        elif message.startswith('Successfully spawned '):
            require(key in active and not active[key][2] and
                    message.startswith(f'Successfully spawned {NAMES[label]}[{pid}] because '),
                    f'line {line_no}: mismatched spawn')
            start, first, _ = active[key]
            active[key] = (start, first, True)
            if label == 'mobile.lockdown':
                clients.add(pid.encode())
        elif message.startswith('exited due to '):
            require(key in active and active[key][2], f'line {line_no}: unmatched exit')
            start, first, _ = active.pop(key)
            require(now >= start, f'line {line_no}: clock went backwards')
            if label == 'fairplayd.H2':
                code = re.fullmatch(r'exited due to exit\((\d+)\)', message)
                status = 'exit(' + code[1] + ')' if code else 'other'
                closed.append((first, line_no, status, round((now - start).total_seconds() * 1e6)))
        elif message == 'service state: exited':
            require(key in seen and key not in active, f'line {line_no}: missing exit reason')
    require(len(clients) == 1 and snapshots == clients, 'lockdownd missing or inconsistent with ring')
    require(all(spawned for _, _, spawned in active.values()), 'running without confirmed spawn')
    require(closed, 'no complete lifetimes')
    later = [row[3] for row in closed[1:]]
    return dict(marbletime=stamp, sha256=sha256(log).hexdigest(), bytes=len(log), total=total, seq=seq,
                lockdownd_pid=int(next(iter(clients))),
                lockdownd_without_exit=any(k[0] == 'mobile.lockdown' for k in active),
                fairplayd_running_without_exit=sum(k[0] == 'fairplayd.H2' for k in active),
                completed=len(closed), exits=dict(Counter(row[2] for row in closed)), throttle_s=dict(throttles),
                first_lines=closed[0][:2], last_lines=closed[-1][:2], first_us=closed[0][3],
                later_us=[min(later), median(later), max(later)] if later else None)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('launchd', type=Path)
    ap.add_argument('raw', type=Path)
    ap.add_argument('marbletime')
    args = ap.parse_args()
    try:
        print(json.dumps(summarize(args.launchd.read_bytes(), args.raw.read_bytes(), args.marbletime), indent=2))
    except ValueError as exc:
        ap.error(str(exc))
