#!/usr/bin/env python3
"""Score an audio hang repair run against its frozen image manifest."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct


def score(raw, text, manifest):
    if len(raw) < 4096 or raw[:8] not in (b"SWEETLOG", b"MARBLELO"):
        raise ValueError("not a supported 8-byte ring magic")
    version, capacity, total, sequence = struct.unpack_from("<IIQQ", raw, 8)
    if version != 1 or capacity != 4194304 or len(raw) != 4096 + capacity:
        raise ValueError("invalid ring header or region size")
    start = max(0, total - capacity)
    data = raw[4096:]
    cut = start % capacity
    window = (data[cut:] + data[:cut])[:min(total, capacity)]
    flags = dict(word.split("=", 1) for word in manifest["cmdline"].split()
                 if "=" in word)
    control_only = manifest["check"] == 1
    names = ("open", "close", "unmap") if control_only else (
        "open", "prepare", "start", "stop", "close", "unmap")
    controls = {
        name: re.findall(rb"MARBLE MARK: halstream ctrl v1 " + name.encode() +
                         rb" op=(0x[0-9a-f]+) status=(0x[0-9a-f]+|0)\n", window)
        for name in names
    }
    expected_opcodes = {"open": 0x01001000, "prepare": 0x01001001,
                        "start": 0x01001002, "stop": 0x01001003,
                        "close": 0x01001004, "unmap": 0x0100100d}
    gates = {
        "raw_text_window": window == text,
        "identity": set(re.findall(rb"marbletime=(\d+)", window)) ==
            {flags["marbletime"].encode()},
        "guard": window.count(b"MARBLE MARK: halstream guard v2 pass=1 s1ap=3\n") == 1,
        "effective_configuration": window.count(
            ("MARBLE MARK: halcfg v1 profile=2 pass=1 iova=0x1ffe8000 "
             "hi=1 tdm=7 rb=1 check=%d\n" % manifest["check"]).encode()) == 1,
        "amp_bypass": window.count(
            b"MARBLE MARK: halstream amp-bypass v1 before MMIO\n") == 1,
        "s1_permissions": window.count(b"MARBLE MARK: s1ap leaf=0x7c1 req=3\n") == 1,
        "s1_mapping": len(re.findall(
            rb"MARBLE SMMU: s1 cb5 cbar=0x1f000 sctlr=0xc00027 ttbr0=0xa3000000 "
            rb"tcr=0x3560 mair=0xff leaf=0x7c1 attr=0 off=0 smr=0x80001801 s2cr=0x5\n",
            window)) == 1,
        "shared_memory": window.count(b"MARBLE GLINK: shm high word 0x1\n") == 1
            and window.count(b"MARBLE GLINK: shm mapped pa=0xa2fe8000 mode=offset ") == 1,
        "graph": window.count(
            b"MARBLE MARK: halstream graph v1 bytes=856 off=0x4000\n") == 1,
        "controls": all(len(rows) == 1 and int(rows[0][0], 0) == expected_opcodes[name]
                        and int(rows[0][1], 0) == 0 for name, rows in controls.items()),
        "done_and_active_reset": window.count(b"MARBLE GLINK: ===== done =====\n") == 1
            and window.count(b"MARBLE GLINK: PSCI SYSTEM_RESET\n") == 1,
    }
    forbidden = [b"MARBLE MARK: ampwrite", b"MARBLE MARK: ampguard",
                 b"pcm tone start", b"pcm tone done", b"data_buffer send",
                 b"panic(cpu", b"Debugger called:", b"stage-2 programming skipped",
                 b"MARBLE HALSTREAM: ctrl ", b"missing verified S1 mapping",
                 b"invalid configuration; no GLINK or OPEN"]
    if control_only:
        forbidden += [b"MARBLE HALSTREAM: sent=", b"MARBLE HALSTREAM: ready ",
                      b"MARBLE SINE:", b"halstream ctrl v1 prepare ",
                      b"halstream ctrl v1 start ", b"halstream ctrl v1 stop "]
        summary = b"MARBLE MARK: halcheck v1 open=1 close=0 unmap=0\n"
        gates["control_only_summary"] = window.count(summary) == 1
        stream = None
    else:
        summary = (b"MARBLE MARK: halstream teardown v2 open=1 stop=0 close=0 "
                   b"tdmrel=-1 unmap=0\n")
        gates["teardown"] = window.count(summary) == 1
        gates["stream_mode"] = window.count(
            b"MARBLE MARK: halstream v2 periods=4 bytes=4096 divisor=32 ceiling=1024 cap=30 listen=0\n"
        ) == 1
        rows = re.findall(
            rb"MARBLE HALSTREAM: end result=(-?\d+) attempted=(\d+) sent=(\d+) "
            rb"done=(\d+) reject=(\d+) fault=(\d+) source=(\d+) silence=(\d+) "
            rb"peak-in=(\d+) peak-out=(\d+)\n", window)
        keys = ("result", "attempted", "sent", "done", "reject", "fault",
                "source", "silence", "peak_in", "peak_out")
        stream = dict(zip(keys, map(int, rows[0]))) if len(rows) == 1 else None
        gates["stream_ownership"] = stream is not None and all(
            stream[key] == value for key, value in
            {"result": 0, "attempted": 30, "sent": 30, "done": 30,
             "reject": 0, "fault": 0}.items())
        gates["digital_signal_and_limit"] = stream is not None and (
            0 < stream["source"] <= 30720 and
            stream["source"] + stream["silence"] == 30720 and
            0 < stream["peak_in"] <= 32768 and 0 < stream["peak_out"] <= 1024)
        gates["awcfg_bypass"] = window.count(
            b"MARBLE MARK: halstream awcfg-bypass v1\n") == 1
        forbidden += [b"halcheck v1", b"MARBLE HALSTREAM: pre-play"]
    counts = {item.decode(): window.count(item) for item in forbidden}
    gates["no_forbidden_paths"] = not any(counts.values())
    gates["ordered_reset"] = window.find(summary) >= 0 and (
        window.find(summary) < window.find(b"MARBLE GLINK: ===== done =====\n") <
        window.find(b"MARBLE GLINK: PSCI SYSTEM_RESET\n"))
    return {"passed": all(gates.values()), "mode": "control" if control_only else "stream",
            "gates": gates, "total": total, "sequence": sequence,
            "marbletime": flags["marbletime"], "image_sha256": manifest["image_sha256"],
            "raw_sha256": hashlib.sha256(raw).hexdigest(),
            "text_sha256": hashlib.sha256(text).hexdigest(),
            "controls": {key: [[hex(int(op, 0)), int(status, 0)] for op, status in rows]
                         for key, rows in controls.items()},
            "stream": stream, "forbidden_counts": counts,
            "not_claimed": ["speaker output", "audibility", "platform reset source of old failures"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("raw", type=Path)
    ap.add_argument("text", type=Path)
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    result = score(args.raw.read_bytes(), args.text.read_bytes(),
                   json.loads(args.manifest.read_text()))
    encoded = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end="")
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
