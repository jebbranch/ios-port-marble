#!/usr/bin/env python3
"""Strict host syntax check for the 0393 battery timing instrumentation."""
import argparse
import os
from pathlib import Path
import subprocess


MARKER = (
    "MARBLE BATT TIME2: t_us=%llu gap_us=%llu poll_us=%llu update_us=%u "
    "usb=%u status=%u ext=%d charging=%d"
)


def exact_range(text, first, last):
    if text.count(first) != 1 or text.count(last) != 1:
        raise ValueError(f"expected unique source anchors: {first!r}, {last!r}")
    start = text.index(first)
    end = text.index(last, start) + len(last)
    return text[start:end]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True,
                        help="integrated XNU source with the 0393 patch applied")
    args = parser.parse_args()
    path = args.source / "iokit/Kernel/arm/MarbleBattery.cpp"
    text = path.read_text()
    if text.count(MARKER) != 1:
        raise ValueError("0393 marker is not unique in MarbleBattery.cpp")
    poll = exact_range(
        text,
        "uint64_t pollStart = mach_absolute_time();",
        "absolutetime_to_nanoseconds(pollStart, &pollStartNs);",
    )
    update = exact_range(
        text,
        "uint64_t updateStart = mach_absolute_time();",
        "fLastUpdateUS = (uint32_t)(updateNs / 1000u);",
    )
    report = exact_range(
        text,
        "uint64_t elapsedNs = 0;",
        "bUsb, bStatus, ext, charging);",
    )
    stub = f"""
#include <stdint.h>
#include <stdio.h>

extern "C" uint64_t mach_absolute_time(void);
extern "C" void absolutetime_to_nanoseconds(uint64_t, uint64_t *);
extern void IOLog(const char *, ...) __attribute__((format(printf, 1, 2)));

class StubBattery {{
public:
    uint64_t fLastPollTime = 0;
    uint32_t fLastUpdateUS = 0;
    void updateStatus(void) {{}}
    void probe(unsigned bUsb, unsigned bStatus, bool ext, bool charging) {{
{poll}
{update}
{report}
    }}
}};
"""
    compiler = os.environ.get("CXX", "clang++")
    command = [compiler, "-std=c++11", "-Wall", "-Wextra", "-Wformat=2",
               "-Werror", "-fsyntax-only", "-x", "c++", "-"]
    result = subprocess.run(command, input=stub, text=True, capture_output=True)
    if result.returncode:
        raise SystemExit(result.stderr)
    print("PASS: monotonic battery timing and format checked with -Werror")


if __name__ == "__main__":
    main()
