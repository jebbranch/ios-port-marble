#!/usr/bin/env python3
"""Score one 0405/0406 PAS4 lifecycle ring against a frozen static preflight."""

import argparse
from itertools import zip_longest
import json
from pathlib import Path
import re
import struct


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


def postcheck_error(post, raw, decoded, return_state):
    """Bind the postcheck to the observed return state and exact ring bytes."""
    if not isinstance(post, dict) or raw is None:
        return "0406 requires a device postcheck and raw ring"
    free = post.get("hfs_free_blocks")
    if (post.get("passed") is not True or post.get("device_writes") is not False
            or post.get("product") != "marble" or return_state not in ("recovery", "device")
            or post.get("state") != return_state
            or post.get("hfs_signature") != "HX" or post.get("hfs_block_size") != 4096
            or post.get("hfs_total_blocks") != 4194304
            or type(free) is not int or not 0 < free < post["hfs_total_blocks"]):
        return "invalid HFSX postcheck or observed return-state mismatch"
    capacity = 4 << 20
    if len(raw) != 4096 + capacity:
        return "incomplete raw ring region"
    magic, version, size, total, seq = struct.unpack_from("<8sIIQQ", raw)
    if (magic not in (b"SWEETLOG", b"MARBLELO") or version != 1 or size != capacity
            or not total or not seq or total != post.get("pre_ring_total")
            or seq != post.get("pre_ring_sequence")):
        return "raw ring header and device postcheck do not agree"
    data = raw[4096:]
    start = max(0, total - capacity) % capacity
    if (data[start:] + data[:start])[:total] != decoded:
        return "decoded log differs from the raw ring"
    return None


def score(text, report, marbletime, return_state, *, return_mode="unknown", postcheck=None, raw=None):
    decoded = text if isinstance(text, bytes) else text.encode()
    text = decoded.decode(errors="replace")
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
    worker = report.get("modem_reset_path") == "pas4-worker-0406"
    selectors = {"marblemodempas": "4", "marbleadsp": "0", "marblereboot": "1"}
    if worker:
        # A short capture may omit launchd's boot line. Reject any visible conflicts.
        selectors["ufslogsecs"] = "1"
        if re.search(r"(?<!\S)(?:marblepasq|marblelog)(?:=|(?=\s|$))", text):
            errors.append("ring selects a PAS query or alternate log")
    for key, value in selectors.items():
        if any(v != value for v in args_for(text, key)):
            errors.append(f"ring contradicts {key}={value}")

    markers = list(re.finditer(r"MARBLE MODEM ((?:PASQ0404|\w+0405):[^\r\n]*)", text))
    events = [m.group(1) for m in markers]
    begin = BEGIN
    handoff = None
    if "modem_low" in report:
        config = report["modem_low"]
        records = list(re.finditer(
            r"MARBLE MODEM LOW0415: low=(0x[0-9a-f]+) end=(0x[0-9a-f]+) "
            r"image=(0x[0-9a-f]+)/(0x[0-9a-f]+) seg=(0x[0-9a-f]+)/(0x[0-9a-f]+) "
            r"high=(0x[0-9a-f]+)(?=[\r\n]|$)", text))
        if (len(records) == 1 and text.count("MARBLE MODEM LOW0415:") == 1
                and markers and records[0].end() < markers[0].start()):
            low, end, image, image_end, start, stop, high = map(lambda x: int(x, 16), records[0].groups())
            candidates = [(image + off, image + off + size, dest)
                          for off, size, dest in config["segments"]
                          if ((image + off + 65535) & ~65535) + 0x290000 <= image + off + size]
            if (0xa8000000 <= image < start <= low < end <= stop <= image_end <= 0xb6000000
                    and not (image & 4095) and not (low & 65535) and low - start < 65536
                    and image_end - image == config["image_bytes"] and end - low == 0x290000
                    and candidates and candidates[0] == (start, stop, high)
                    and 0x840000000 <= high <= 0x940000000 - (stop - start)
                    and all(v == hex(low) for v in args_for(text, "marblemodemlow"))):
                handoff = dict(metadata=hex(low), image=hex(image), end=hex(end),
                               shared_memory_assigned=False)
                begin = BEGIN.replace("0xf5000000", hex(low))
        if handoff is None:
            errors.append("missing or invalid relocated Image handoff before PAS")
    mp_assign = None
    if "mp_assign" in report:
        config = report["mp_assign"]
        assign_args = args_for(text, "marblemodemassign")
        prepared = list(re.finditer(
            r"MARBLE MODEM MPASSIGN0416: prepared low=(0x[0-9a-f]+) "
            r"args=(0x[0-9a-f]+) map=(0x[0-9a-f]+) src=(0x[0-9a-f]+) "
            r"dst=(0x[0-9a-f]+) ext=(0x[0-9a-f]+) bytes=(0x[0-9a-f]+)/"
            r"(0x[0-9a-f]+)(?=[\r\n]|$)", text))
        results = list(re.finditer(
            r"MARBLE MODEM MPASSIGN0416: ret=(0x[0-9a-f]+|0) "
            r"r1=(0x[0-9a-f]+|0) r2=(0x[0-9a-f]+|0) resumed=(\d+) "
            r"busy=(\d+) assigned=(\d+)(?=[\r\n]|$)", text))
        refusals = re.findall(r"MARBLE MODEM MPASSIGN0416: (?:refused|PAS start refused)[^\r\n]*", text)
        try:
            low = int(handoff["metadata"], 16) if handoff is not None else -1
            params = int(config["params_offset"], 0)
            shared = int(config["region_offset"], 0)
            values = [int(x, 16) for x in prepared[0].groups()] if len(prepared) == 1 else []
            expected = [low, low + params, low + params + 0x40, low + params,
                        low + params + 0x80, low + params + 0xc0,
                        int(config["region_bytes"], 0), int(config["params_bytes"], 0)]
            active_pos = text.find("MARBLE MODEM ACTIVE0408: rc=0")
            glink_pos = text.find("MARBLE MODEM GLINK0409: rc=0")
            init_pos = next((m.start() for m in markers if m.group(1).startswith(INIT)), -1)
            if (assign_args != ["1"] or handoff is None or len(prepared) != 1 or
                    len(results) != 1 or values != expected or refusals or
                    active_pos < 0 or glink_pos <= active_pos or
                    prepared[0].start() <= glink_pos or
                    results[0].start() <= prepared[0].start() or
                    init_pos <= results[0].end() or
                    tuple(int(x, 16) for x in results[0].groups()[:3]) != (0, 0, 0) or
                    results[0].group(6) != "1"):
                errors.append("MP_ASSIGN log, gate, address layout, ordering or success result is invalid")
            else:
                handoff["shared_memory_assigned"] = True
                mp_assign = {
                    "fnid": config["fnid"], "arginfo": config["arginfo"],
                    "low_pa": hex(low), "args_pa": hex(low + params),
                    "shared_pa": hex(low + shared),
                    "shared_bytes": config["region_bytes"],
                    "ret": 0, "r1": 0, "r2": 0,
                    "resumed": int(results[0].group(4)),
                    "busy_retries": int(results[0].group(5)),
                    "assigned": True,
                }
        except (ValueError, KeyError, IndexError, TypeError):
            errors.append("MP_ASSIGN static config or runtime marker could not be decoded")
    expected = [begin, INIT, MEM]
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
        elif (len(shutdown) != 1 or events[-1] != shutdown[0] or (not worker and not reset)
              or (worker and worker_markers and markers[-1].end() >= worker_markers[0].start())):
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
    if return_state not in ("recovery", "device"):
        errors.append(f"Android/Recovery return not confirmed (observed {return_state})")
    automatic_reset = reset
    if worker:
        # A PSCI marker records intent. ADB alone cannot exclude a power-key restart.
        if return_mode != "unaided":
            errors.append(f"unaided Android/Recovery return not confirmed (observed {return_mode})")
        issue = postcheck_error(postcheck, raw, decoded, return_state)
        if issue:
            errors.append(issue)
        automatic_reset = (reset and identity and return_state in ("recovery", "device")
                           and return_mode == "unaided" and issue is None)
    result = {
        "passed": not errors, "ring_passed": ring_passed, "lifecycle_passed": lifecycle_passed,
        "errors": errors,
        "image_sha256": report["image_sha256"], "marbletime": marbletime,
        "identity_match": identity, "loaded_segments": sum(e.startswith("LOAD0405: seg=") for e in events),
        "automatic_reset": automatic_reset, "return_state": return_state, "cleanup": cleanup,
        "ownership_status": ("preflight-reported-proven" if report.get("ownership_proven")
                             else "unproven-known-risk"),
    }
    if worker:
        result.update(reset_requested=reset, return_mode=return_mode, postcheck_passed=issue is None)
    for field, label in (("init", INIT), ("mem_setup", MEM), ("auth", AUTH), ("fail_shutdown", SHUT)):
        result[field] = next(("MARBLE MODEM " + e for e in events if e.startswith(label)), None)
    if handoff is not None:
        result.update(ownership_status=("relocated-source-handoff-mp-assigned"
                                        if mp_assign is not None else "relocated-source-handoff"),
                      modem_low=handoff)
    if mp_assign is not None:
        result["mp_assign"] = mp_assign
    if begin in events:
        result["pas_id"] = 4
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ring", type=Path)
    parser.add_argument("preflight", type=Path)
    parser.add_argument("--marbletime", required=True)
    parser.add_argument("--return-state", choices=("recovery", "device", "unknown"), default="unknown",
                        help="ADB state observed after this boot, independent of the ring")
    parser.add_argument("--return-mode", choices=("unaided", "manual", "unknown"), default="unknown",
                        help="0406: independently observed restart, never inferred from ADB")
    parser.add_argument("--postcheck", type=Path, help="0406: audio_hang_preflight.py JSON after return")
    parser.add_argument("--raw-ring", type=Path, help="0406: same boot's raw ring from pull_logs.sh")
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
