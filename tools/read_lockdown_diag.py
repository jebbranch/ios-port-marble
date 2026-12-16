#!/usr/bin/env python3
"""Validate one LD1 ring window and report IPC metadata without inferring a service result."""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

LD1_MARKERS = (
    b'MARBLE LD1 arm marbletime=%u actors=%u records=%u misc=%u',
    b'MARBLE LD1 actor a=%u pid=%d uid=%llu who=%u',
    b'MARBLE LD1 msg a=%u n=%u us=%llu tid=%llu ph=%u id=%d sz=%u rc=%x dst=%llx rp=%llx',
    b'MARBLE LD1 exit us=%llu pid=%d uid=%llu who=%u rv=%x self=%u mh=%llx pc=%llx lr=%llx',
    b'MARBLE LD1 counts pid=%d uid=%llu send=%u/%u/%u wait=%u recv=%u/%u req=%u/%u rep=%u/%u err=%u events=%u',
    b'MARBLE LD1 limit records', b'MARBLE LD1 limit actors', b'MARBLE LD1 drop format',
)
PHASES = {1: 'send', 2: 'ready', 3: 'sent', 4: 'wait', 5: 'dequeue', 6: 'copyout', 7: 'wait_error', 8: 'trap'}
FIELD = {'%u': r'([0-9]{1,10})', '%d': r'(-?[0-9]{1,10})', '%llu': r'([0-9]{1,20})',
         '%llx': r'([a-f0-9]{1,16})', '%x': r'([a-f0-9]{1,8})'}
FORMATS = [re.compile(re.sub(r'%ll[ux]|%[udx]', lambda m: FIELD[m[0]], re.escape(fmt.decode())))
           for fmt in LD1_MARKERS]


def decode(raw, stamp, text=None):
    from read_sample_ring import require, window
    data, total, seq = window(raw)
    require(text is None or text == data, 'decoded text differs from raw window')
    require(re.fullmatch(r'[1-9][0-9]{9}', stamp), 'invalid expected marbletime')
    require(set(re.findall(rb'marbletime=(\d+)', data)) == {stamp.encode()}, 'missing or mixed boot identity')
    require(b'MARBLE LD1' not in data.rsplit(b'\n', 1)[-1], 'torn final LD1 record')
    arms, actors, messages, exits, counts = [], {}, [], {}, {}
    for number, line in enumerate(data.split(b'\n'), 1):
        if b'MARBLE LD1' not in line:
            continue
        match = next(((i, m) for i, p in enumerate(FORMATS) if (m := p.fullmatch(line.decode('ascii', 'replace')))), None)
        require(match is not None, f'line {number}: malformed LD1 record')
        kind, fields = match[0], match[1].groups()
        require(kind < 5, f'line {number}: LD1 limit or format drop')
        if kind == 0:
            arms.append(fields)
        elif kind == 1:
            slot, pid, uid, who = map(int, fields)
            require(0 <= slot < 64 and pid > 0 and uid > 0 and who in (1, 2), 'invalid actor')
            require(slot not in actors and uid not in {a['uid'] for a in actors.values()}, 'duplicate actor')
            actors[slot] = dict(pid=pid, uid=uid, who=who, name='lockdownd' if who == 1 else 'fairplayd.H2', messages=[])
        elif kind == 2:
            slot, n, us, tid, phase, ident, size = map(int, fields[:7])
            rc, dst, reply = (int(v, 16) for v in fields[7:])
            require(phase in PHASES and tid > 0, 'invalid message phase or thread')
            messages.append(dict(a=slot, n=n, us=us, tid=tid, phase=PHASES[phase], id=ident,
                                 size=size, rc=rc, dst=dst, reply=reply))
        else:
            if kind == 3:
                us, pid, uid, who = map(int, fields[:4])
                rv, own, mh, pc, lr = (int(fields[4], 16), int(fields[5]), *(int(x, 16) for x in fields[6:]))
                require(own in (0, 1) and (own or not (mh or pc or lr)), 'invalid exit registers')
                value = dict(us=us, pid=pid, uid=uid, who=who, rv=rv, self=own, mh=mh, pc=pc, lr=lr)
                target = exits
            else:
                values = list(map(int, fields))
                pid, uid = values[:2]
                value = dict(zip(('send', 'ready', 'sent', 'wait', 'dequeue', 'copyout',
                                  'txreq', 'rxreq', 'txrep', 'rxrep', 'errors', 'events'), values[2:]))
                target = counts
            key = pid, uid
            require(key not in target, 'duplicate exit or counts')
            target[key] = value
    require(arms == [(stamp, '64', '2048', '32')], 'missing, duplicate or mismatched LD1 arm')
    require(actors, 'no actor positive control')
    for msg in messages:
        require(msg['a'] in actors, 'unknown message actor')
        actors[msg['a']]['messages'].append(msg)
    mapping = {(a['pid'], a['uid']): a for a in actors.values()}
    require(set(exits) == set(counts) and set(exits) <= set(mapping), 'unpaired exit or counts')
    for key, actor in mapping.items():
        rows = sorted(actor['messages'], key=lambda m: m['n'])
        actor['messages'] = rows
        ns = [m['n'] for m in rows]
        require(len(ns) == len(set(ns)), 'duplicate event number')
        # A live actor can be sampled between its atomic sequence reservation and
        # ring append. Reject gaps in its first 32 events instead of declaring absence.
        first = min(32, counts[key]['events'] if key in counts else max(ns, default=-1) + 1)
        require([n for n in ns if n < 32] == list(range(first)), 'missing initial events')
        if key in exits:
            require(exits[key]['who'] == actor['who'], 'exit actor differs')
            actor['exit'] = exits[key]
            actor['counts'] = c = counts[key]
            require(not ns or max(ns) < c['events'], 'counts do not cover messages')
            require(c['ready'] <= c['send'] and c['sent'] <= c['send'] and c['copyout'] >= c['rxreq'] + c['rxrep'],
                    'inconsistent counters')
            for ident, counter in ((1203, 'txreq'), (1303, 'txrep'), (1203, 'rxreq'), (1303, 'rxrep')):
                phase = 'sent' if counter.startswith('tx') else 'copyout'
                require(sum(m['id'] == ident and m['phase'] == phase and m['rc'] == 0 for m in rows) == c[counter],
                        'missing targeted event or inconsistent counters')
    def observed(who, ident, phase):
        return sum(m['id'] == ident and m['phase'] == phase and m['rc'] == 0
                   for a in actors.values() if a['who'] == who for m in a['messages'])
    return dict(marbletime=stamp, total=total, seq=seq, actors=actors,
                observed=dict(client_1203_sent=observed(1, 1203, 'sent'),
                              server_1203_dequeued=observed(2, 1203, 'dequeue'),
                              server_1203_copied=observed(2, 1203, 'copyout'),
                              server_1303_sent=observed(2, 1303, 'sent'),
                              client_1303_copied=observed(1, 1303, 'copyout')),
                interpretation='Counts describe kernel IPC stages. No application reply status or pairing success is inferred.')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw', type=Path)
    ap.add_argument('marbletime')
    ap.add_argument('--text', type=Path)
    args = ap.parse_args()
    try:
        print(json.dumps(decode(args.raw.read_bytes(), args.marbletime,
                                args.text.read_bytes() if args.text else None), indent=2))
    except ValueError as exc:
        ap.error(str(exc))
