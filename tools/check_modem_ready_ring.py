#!/usr/bin/env python3
"""Score the 0407 read-only MPSS observations and independent reset evidence."""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_modem_lifecycle_ring import args_for, score as score_lifecycle


NUMBER = r"(?:0x[0-9a-fA-F]+|[0-9]+)"
PREFIX = "MARBLE MODEM "
MARBLE_MODEM_READY_BIT = 1 << 1
MARBLE_MODEM_FATAL_BIT = 1 << 0
FORMATS = {
    "OBS0407": rf"smem=({NUMBER}) size=({NUMBER}) pid=0/1 in=435 readonly=1 map_rc=(-?[0-9]+) marbletime=([0-9]+)",
    "OBS0408": rf"smem=({NUMBER}) size=({NUMBER}) pid=0/1 in=435 active=([0-9]+) readonly=([0-9]+) map_rc=(-?[0-9]+) marbletime=([0-9]+)",
    "LOC0407": rf"phase=([0-9]+) seq=([0-9]+) rc=(-?[0-9]+) part=({NUMBER})/({NUMBER}) cl=([0-9]+) free=({NUMBER})/({NUMBER}) item=({NUMBER})/([0-9]+)",
    "SMP2P0407": rf"phase=([0-9]+) seq=([0-9]+) hdr=({NUMBER})/({NUMBER})/({NUMBER})/({NUMBER})/({NUMBER}) index=(-?[0-9]+) value=({NUMBER})",
    "READY0407": r"samples=([0-9]+) valid=([0-9]+) clear=([0-9]+) fresh=([0-9]+) fatal=([0-9]+) auth=([0-9]+) interval_ms=([0-9]+) window_ms=([0-9]+)",
    "ACTIVE0408": rf"rc=(-?[0-9]+) out=({NUMBER})/([0-9]+) in=({NUMBER})/([0-9]+) existed=([0-9]+) entry=(-?[0-9]+) ring=(-?[0-9]+) mutex=({NUMBER}) ipcc=({NUMBER})",
}


def number(token):
    return int(token, 16 if token.startswith("0x") else 10)


def valid_snapshot(location, state):
    _, _, rc, part, part_size, cacheline, uncached, cached, item, size = location
    _, _, magic, version, pids, counts, flags, index, value = state
    del flags
    if rc:
        return True
    maximum, populated = counts & 0xffff, counts >> 16
    return (all(0 <= word < 2**32 for word in state[2:7])
            and part % 8 == 0 and 0 <= part <= 0x1ff000
            and 64 <= part_size <= 0x1ff000 - part
            and cacheline > 0 and cacheline & (cacheline - 1) == 0
            and 32 <= uncached <= cached <= part_size
            and item % 4 == 0 and part <= item <= part + part_size
            and 340 <= size <= part + part_size - item
            and magic == 0x504d5324 and version & 0xff == 1 and pids == 1
            and 0 <= index < populated <= maximum <= 16 and 0 <= value < 2**32)


def score(text, report, marbletime, return_state, *, return_mode="unknown", postcheck=None, raw=None):
    lifecycle = score_lifecycle(text, report, marbletime, return_state,
                                return_mode=return_mode, postcheck=postcheck, raw=raw)
    decoded = text.decode(errors="replace") if isinstance(text, bytes) else text
    errors = []
    active_mode = "marblemodemactive=1" in report.get("boot_line", "").split()
    if any(v != "1" for v in args_for(decoded, "marblemodemready")):
        errors.append("ring contradicts marblemodemready=1")
    config = args_for(report["boot_line"], "marblemodemready")
    if config and config != ["1"]:
        errors.append("preflight contradicts marblemodemready=1")
    expected_config = dict(smem_pa="0x80900000", smem_bytes=0x200000, pid=[0, 1],
                           inbound_item=435, window_ms=15000, interval_ms=100, readonly=True)
    if "modem_ready_observation" in report:
        expected_config = dict(expected_config)
        if active_mode:
            expected_config["readonly"] = False
        if report["modem_ready_observation"] != expected_config or config != ["1"]:
            errors.append("preflight observation configuration differs")

    events = []
    by_kind = {kind: [] for kind in FORMATS}
    for match in re.finditer(r"MARBLE MODEM (OBS0407|OBS0408|LOC0407|SMP2P0407|READY0407|ACTIVE0408):([^\r\n]*)", decoded):
        kind = match.group(1)
        parsed = re.fullmatch(FORMATS[kind], match.group(2).strip())
        if parsed is None:
            errors.append(f"malformed {kind} record")
            continue
        event = dict(kind=kind, values=tuple(number(v) for v in parsed.groups()),
                     start=match.start(), end=match.end())
        by_kind[kind].append(event)
        events.append(event)

    obs = by_kind["OBS0408"] if active_mode else by_kind["OBS0407"]
    summaries = by_kind["READY0407"]
    active = by_kind["ACTIVE0408"]
    if len(obs) != 1:
        errors.append("expected one active observation record" if active_mode else "expected one OBS0407 record")
    elif active_mode:
        if obs[0]["values"] != (0x80900000, 0x200000, 1, 0, 0, int(marbletime)):
            errors.append("OBS0408 mapping, identity or fixed configuration differs")
    elif obs[0]["values"] != (0x80900000, 0x200000, 0, int(marbletime)):
        errors.append("OBS0407 mapping, identity or fixed configuration differs")
    if active_mode:
        if len(active) != 1 or active[0]["values"][:3] != (0, 0xe3070, 340) or active[0]["values"][5:8] != (0, 0, 0) or active[0]["values"][8] != 0x1f43000 or active[0]["values"][9] != 0xed18000:
            errors.append("ACTIVE0408 did not prove item 428, master-kernel or MPSS doorbell")
    if len(summaries) != 1:
        errors.append("expected one READY0407 summary")

    locations = by_kind["LOC0407"]
    states = by_kind["SMP2P0407"]
    pairs = []
    if len(locations) != len(states):
        errors.append("LOC0407 and SMP2P0407 record counts differ")
    for loc, state in zip(locations, states):
        if loc["values"][:2] != state["values"][:2] or loc["end"] >= state["start"]:
            errors.append("LOC0407/SMP2P0407 pair identity or order differs")
            continue
        pairs.append((loc, state))
        if not valid_snapshot(loc["values"], state["values"]):
            errors.append("rc=0 snapshot has invalid layout, SMP2P header or entry")

    phases = [loc["values"][0] for loc, _ in pairs]
    sequences = [loc["values"][1] for loc, _ in pairs]
    if phases[:3] != [0, 1, 2] or any(p != 3 for p in phases[3:]):
        errors.append("expected phase 0, 1, 2 once, followed only by phase 3 transitions")
    if sequences[:3] != [0, 1, 2] or any(a >= b for a, b in zip(sequences, sequences[1:])):
        errors.append("snapshot sequence is missing, duplicate or out of order")
    if any(seq > 152 for seq in sequences):
        errors.append("snapshot sequence exceeds the fixed sampling window")
    if any(a[1]["end"] >= b[0]["start"] for a, b in zip(pairs, pairs[1:])):
        errors.append("snapshot pairs overlap or interleave")

    init = re.search(r"MARBLE MODEM PASQ0404: init ret=", decoded)
    auth = re.search(r"MARBLE MODEM AUTH0405: ret=", decoded)
    accepted = re.search(r"MARBLE MODEM LIFECYCLE0405: auth accepted, MPSS remains running", decoded)
    arm = re.search(r"MARBLE MODEM ARM0406:[^\r\n]*", decoded)
    reset = re.search(r"MARBLE MODEM RESET0406:[^\r\n]*", decoded)
    loads = list(re.finditer(r"MARBLE MODEM LOAD0405:[^\r\n]*", decoded))
    ordered = (len(pairs) >= 3 and len(obs) == 1 and len(summaries) == 1
               and init and auth and accepted and arm and reset and loads)
    if ordered:
        ordered = (obs[0]["end"] < pairs[0][0]["start"] < pairs[0][1]["end"] < init.start()
                   and loads[-1].end() < pairs[1][0]["start"] < pairs[1][1]["end"] < auth.start()
                   and accepted.end() < pairs[2][0]["start"] < pairs[2][1]["end"] < arm.start()
                   and arm.end() < summaries[0]["start"] < summaries[0]["end"] < reset.start()
                   and pairs[-1][1]["end"] < summaries[0]["start"]
                   and all(arm.end() < loc["start"] for loc, _ in pairs[3:]))
    if not ordered:
        errors.append("0407 observations do not bracket INIT/AUTH and the reset wait in order")

    calculated = dict(samples=151, valid=0, clear=0, fresh=0, fatal=0)
    summary = None
    if len(pairs) >= 3 and phases[:3] == [0, 1, 2] and sequences[:3] == [0, 1, 2]:
        preloc, prestate = pairs[1]
        if preloc["values"][2] == 0:
            calculated["clear"] = int(not prestate["values"][-1] & 2)
        for i, (loc, state) in enumerate(pairs[2:], 2):
            seq = loc["values"][1]
            stop = pairs[i + 1][0]["values"][1] if i + 1 < len(pairs) else 153
            if not 2 <= seq < stop <= 153:
                continue
            if loc["values"][2] == 0:
                calculated["valid"] += stop - seq
                value = state["values"][-1]
                calculated["fatal"] |= int(bool(value & 1))
                if value & 2:
                    calculated["fresh"] |= calculated["clear"]
                else:
                    calculated["clear"] = 1
    active_ready = False
    if active_mode and len(pairs) >= 5:
        first_active = pairs[3][1]["values"][-1]
        later_active = pairs[4][1]["values"][-1]
        active_ready = (pairs[3][0]["values"][2] == -24
                        and pairs[4][0]["values"][2] == 0
                        and (later_active & MARBLE_MODEM_READY_BIT)
                        and (later_active & (1 << 2))
                        and not (later_active & MARBLE_MODEM_FATAL_BIT)
                        and first_active == 0)
    if len(summaries) == 1:
        values = summaries[0]["values"]
        names = ("samples", "valid", "clear", "fresh", "fatal", "auth", "interval_ms", "window_ms")
        summary = dict(zip(names, values))
        if (summary["samples"] != 151 or not 0 <= summary["valid"] <= 151
                or summary["auth"] != 1 or summary["interval_ms"] != 100
                or summary["window_ms"] != 15000
                or any(summary[key] not in (0, 1) for key in ("clear", "fresh", "fatal"))):
            errors.append("READY0407 summary differs from the fixed observation window")
        if any(summary[key] != calculated[key] for key in calculated):
            errors.append("READY0407 summary does not match the logged observation sequence")

    complete = not errors
    fresh_ready = (lifecycle["passed"] and complete and (bool(calculated["fresh"]) or active_ready)
                   and not calculated["fatal"])
    if not complete:
        outcome = "incomplete_observation"
    elif calculated["fatal"]:
        outcome = "fatal_observed"
    elif active_ready:
        outcome = "active_smp2p_ready_observed"
    elif fresh_ready:
        outcome = "fresh_ready_observed"
    elif not calculated["valid"]:
        outcome = "no_valid_smp2p_observation"
    elif any(state["values"][-1] & 2 for loc, state in pairs[2:] if loc["values"][2] == 0):
        outcome = "stale_or_no_edge"
    else:
        outcome = "ready_not_observed"
    return dict(passed=lifecycle["passed"] and complete, diagnostic_complete=complete,
                fresh_ready=fresh_ready, outcome=outcome, observation_errors=errors,
                summary=summary, calculated=calculated, active_ready=active_ready,
                logged_snapshots=len(pairs),
                lifecycle=lifecycle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ring", type=Path)
    parser.add_argument("preflight", type=Path)
    parser.add_argument("--marbletime", required=True)
    parser.add_argument("--return-state", choices=("recovery", "device", "unknown"), default="unknown")
    parser.add_argument("--return-mode", choices=("unaided", "manual", "unknown"), default="unknown")
    parser.add_argument("--postcheck", type=Path)
    parser.add_argument("--raw-ring", type=Path)
    args = parser.parse_args()
    try:
        result = score(args.ring.read_bytes(), json.loads(args.preflight.read_text()),
                       args.marbletime, args.return_state, return_mode=args.return_mode,
                       postcheck=json.loads(args.postcheck.read_text()) if args.postcheck else None,
                       raw=args.raw_ring.read_bytes() if args.raw_ring else None)
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    result["ring"] = str(args.ring)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
