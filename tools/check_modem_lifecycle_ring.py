#!/usr/bin/env python3
"""Score one 0405/0406 PAS4 lifecycle ring against a frozen static preflight."""

import argparse
from itertools import zip_longest
import json
from pathlib import Path
import re


BEGIN = "PASQ0404: begin pas=4 meta=0xf5000000 load=0x8bc00000+0x13200000"
INIT = "PASQ0404: init"
MEM = "MEMSETUP0405:"
AUTH = "AUTH0405:"
SHUT = "FAILSHUT0405:"
ACCEPTED = "LIFECYCLE0405: auth accepted, MPSS remains running"
RESET = "MARBLE GLINK: PSCI SYSTEM_RESET"
FAULT = re.compile(r"(?<![a-z0-9])(?:xpu|abort|panic)(?![a-z0-9])|smmu(?=[^\n]*?fault)", re.I)


def ok(event, label):
    # The firmware call sites test ret and r1. Preserve r2 as a diagnostic.
    return re.fullmatch(re.escape(label) + r" ret=0 r1=0 r2=(?:0|0x[0-9a-f]+)", event, re.I)


def args_for(text, key):
    # A diagnostic such as "disabled (marbleadsp=1)" is not a boot selector.
    return re.findall(rf"(?<!\S){key}=(\S+)", text)


def score(text, report, marbletime, return_state):
    segments = report.get("modem_pt_loads", [])
    if (report.get("passed") is not True or report.get("candidate_mode") != "pas-lifecycle"
            or len(segments) != 30):
        raise ValueError("expected a passed lifecycle preflight with 30 frozen segments")
    if args_for(report["boot_line"], "marbletime") != [marbletime]:
        raise ValueError("requested marbletime differs from the frozen preflight")

    errors = []
    identity = set(args_for(text, "marbletime")) == {marbletime}
    if not identity:
        errors.append("ring marbletime is missing, stale or mixed")
    for key, value in (("marblemodempas", "4"), ("marbleadsp", "0"), ("marblereboot", "1")):
        if any(v != value for v in args_for(text, key)):
            errors.append(f"ring contradicts {key}={value}")

    markers = list(re.finditer(r"MARBLE MODEM ((?:PASQ0404|\w+0405):[^\r\n]*)", text))
    events = [m.group(1) for m in markers]
    expected = [BEGIN, INIT, MEM]
    for seg in segments:
        expected.append("LOAD0405: seg={index} paddr={paddr} dst={destination} "
                        "filesz={filesz} memsz={memsz}".format(**seg))
    expected.extend([AUTH, ACCEPTED])

    # Compare one complete sequence, so duplicate or out-of-order markers fail.
    for i, (want, got) in enumerate(zip_longest(expected, events, fillvalue=""), 1):
        if want in (INIT, MEM, AUTH):
            match = ok(got, want)
        else:
            match = want == got
        if not match:
            errors.append(f"marker {i}: expected {want or 'end'}, got {got or 'end'}")
            break

    faults = sorted({m.group() for m in FAULT.finditer(text)})
    if faults:
        errors.append(f"safety failure: {', '.join(faults)}")

    lifecycle_passed = not errors
    worker = report.get("modem_reset_path") == "pas4-worker-0406"
    worker_markers = list(re.finditer(r"MARBLE MODEM (?:ARM|RESET)0406:[^\r\n]*", text))
    if worker:
        expected_reset = [
            f"MARBLE MODEM ARM0406: pas=4 adsp=0 reboot=1 marbletime={marbletime} wait_ms=15000",
            f"MARBLE MODEM RESET0406: PSCI SYSTEM_RESET marbletime={marbletime}",
        ]
        # A refused INIT or an early validation error returns without shutdown.
        last = events[-1] if events else ""
        outcome = (last == ACCEPTED or last.startswith((SHUT, "PASQ0405:"))
                   or (last.startswith(INIT + " ret=") and not ok(last, INIT)))
        reset = ([m.group() for m in worker_markers] == expected_reset
                 and outcome and markers[-1].end() < worker_markers[0].start()
                 and text.count("PSCI SYSTEM_RESET") == 1)
        if not reset:
            errors.append("expected one ARM0406 then RESET0406 after the PAS outcome")
    else:
        reset = (not worker_markers and text.count("PSCI SYSTEM_RESET") == 1
                 and text.rstrip().endswith(RESET))
        if not reset:
            errors.append("expected one automatic PSCI reset at end of ring")

    shutdown = [e for e in events if e.startswith(SHUT)]
    cleanup = "not-required"
    if not identity:
        cleanup = "unverified-identity"
    elif any(ok(e, INIT) for e in events) and ACCEPTED not in events:
        if not shutdown:
            cleanup = "missing"
        elif len(shutdown) != 1 or events[-1] != shutdown[0] or (not worker and not reset):
            cleanup = "order-or-reset-unverified"
        elif not ok(shutdown[0], SHUT):
            cleanup = "failed"
        else:
            cleanup = "succeeded"
        if cleanup != "succeeded":
            errors.append(f"failure shutdown {cleanup}")
    elif shutdown:
        cleanup = "unexpected"
        errors.append("unexpected failure shutdown")

    ring_passed = not errors
    if return_state != "recovery":
        errors.append(f"Recovery return not confirmed (observed {return_state})")
    result = {
        "passed": not errors, "ring_passed": ring_passed, "lifecycle_passed": lifecycle_passed,
        "errors": errors,
        "image_sha256": report["image_sha256"], "marbletime": marbletime,
        "identity_match": identity, "loaded_segments": sum(e.startswith("LOAD0405: seg=") for e in events),
        "automatic_reset": reset, "return_state": return_state, "cleanup": cleanup,
        "ownership_status": ("preflight-reported-proven" if report.get("ownership_proven")
                             else "unproven-known-risk"),
    }
    for field, label in (("init", INIT), ("mem_setup", MEM), ("auth", AUTH), ("fail_shutdown", SHUT)):
        result[field] = next(("MARBLE MODEM " + e for e in events if e.startswith(label)), None)
    if BEGIN in events:
        result["pas_id"] = 4
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ring", type=Path)
    parser.add_argument("preflight", type=Path)
    parser.add_argument("--marbletime", required=True)
    parser.add_argument("--return-state", choices=("recovery", "device", "unknown"), default="unknown",
                        help="ADB state observed after this boot, independent of the ring")
    args = parser.parse_args()
    try:
        result = score(args.ring.read_text(errors="replace"), json.loads(args.preflight.read_text()),
                       args.marbletime, args.return_state)
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    result["ring"] = str(args.ring)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
