#!/usr/bin/env python3
"""Score one 0405 PAS4 lifecycle ring against a frozen static preflight."""

import argparse
import json
from pathlib import Path
import re


def fail(message):
    raise SystemExit(f"FAIL: {message}")


def one(lines, label):
    if len(lines) != 1:
        fail(f"expected one {label} marker, found {len(lines)}")
    return lines[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ring", type=Path)
    parser.add_argument("preflight", type=Path)
    parser.add_argument("--marbletime", required=True)
    args = parser.parse_args()
    report = json.loads(args.preflight.read_text())
    if not report.get("passed") or report.get("candidate_mode") != "pas-lifecycle":
        fail("static preflight is missing or is not a lifecycle candidate")
    if not report.get("ownership_proven"):
        # The one known-risk lifecycle run is allowed by the standing user
        # authorization. Keep this fact prominent in the score output.
        ownership = "unproven-known-risk"
    else:
        ownership = "preflight-reported-proven"

    text = args.ring.read_text(errors="replace")
    lines = text.splitlines()
    if f"marbletime={args.marbletime}" not in text:
        fail("ring does not contain the frozen marbletime")
    begin = one([line for line in lines if "MARBLE MODEM PASQ0404: begin" in line], "begin")
    if f"pas=4 meta=0xf5000000 load=0x8bc00000+0x13200000" not in begin:
        fail("PAS begin marker does not match PAS4 and MPSS span")
    init = one([line for line in lines if "MARBLE MODEM PASQ0404: init" in line], "INIT")
    if "ret=0 r1=0 r2=0" not in init:
        fail(f"INIT failed: {init}")
    memsetup = one([line for line in lines if "MARBLE MODEM MEMSETUP0405:" in line], "MEM_SETUP")
    if "ret=0 r1=0 r2=0" not in memsetup:
        fail(f"MEM_SETUP failed: {memsetup}")

    actual = [line for line in lines if "MARBLE MODEM LOAD0405: seg=" in line]
    expected = report.get("modem_pt_loads", [])
    if len(expected) != 30 or len(actual) != len(expected):
        fail(f"expected 30 load markers, found {len(actual)} for {len(expected)} frozen segments")
    parsed = []
    pattern = re.compile(
        r"MARBLE MODEM LOAD0405: seg=(\d+) paddr=(0x[0-9a-fA-F]+) "
        r"dst=(0x[0-9a-fA-F]+) filesz=(\d+) memsz=(\d+)"
    )
    for line in actual:
        match = pattern.search(line)
        if not match:
            fail(f"malformed load marker: {line}")
        parsed.append({
            "index": int(match.group(1)), "paddr": match.group(2),
            "destination": match.group(3), "filesz": int(match.group(4)),
            "memsz": int(match.group(5)),
        })
    for wanted, got in zip(expected, parsed):
        for key in ("index", "paddr", "destination", "filesz", "memsz"):
            if str(wanted[key]).lower() != str(got[key]).lower():
                fail(f"segment {wanted['index']} {key} differs. expected {wanted[key]} got {got[key]}")

    auth = one([line for line in lines if "MARBLE MODEM AUTH0405:" in line], "AUTH")
    if "ret=0 r1=0 r2=0" not in auth:
        fail(f"AUTH_AND_RESET failed: {auth}")
    one([line for line in lines if "MARBLE MODEM LIFECYCLE0405: auth accepted" in line],
        "lifecycle success")
    if any("MARBLE MODEM FAILSHUT0405:" in line for line in lines):
        fail("failure shutdown marker appeared in the success path")
    if not text.rstrip().endswith("MARBLE GLINK: PSCI SYSTEM_RESET"):
        fail("ring does not end in automatic PSCI reset")
    for needle in ("XPU violation", "SMMU fault", "Kernel panic", "Data Abort"):
        if needle.lower() in text.lower():
            fail(f"ring contains safety failure {needle!r}")
    print(json.dumps({
        "passed": True, "ring": str(args.ring), "image_sha256": report["image_sha256"],
        "marbletime": args.marbletime, "pas_id": 4,
        "init": init, "mem_setup": memsetup, "auth": auth,
        "loaded_segments": len(parsed), "automatic_reset": True,
        "ownership_status": ownership,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
