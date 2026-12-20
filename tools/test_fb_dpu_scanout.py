#!/usr/bin/env python3
"""Host-check DPU scanout layout, active-pipe decode and latch bookkeeping."""
import argparse
from pathlib import Path
import subprocess
import tempfile


TEST = r'''
#include <cassert>
#include <cstdint>
#include "MarbleDpuScanout.h"

using namespace marble_dpu_scanout;

int main() {
    Layout layout{};
    assert(makeLayout(kSplashBase, 1080, 2400, 4320, kSplashBytes, &layout));
    assert(layout.frameBytes == 10368000);
    assert(layout.slotBytes == 10371072);
    assert(layout.reservedBytes == 41484288);
    assert(layout.reservedBytes <= kSplashBytes);

    assert(!makeLayout(kSplashBase + 4096, 1080, 2400, 4320, kSplashBytes, &layout));
    assert(!makeLayout(kSplashBase, 1080, 2400, 4352, kSplashBytes, &layout));
    assert(!makeLayout(kSplashBase, 1080, 2400, 4320, 10368000, &layout));

    const uint32_t layers = 1U | (2U << 3) | (1U << 21);
    const uint32_t high = 1U << 4;
    const uint32_t extras = 2U << 4;
    const uint32_t pipes = activePipeMask(layers, high, extras);
    assert(pipes == ((1U << 0) | (1U << 1) | (1U << 2) |
                     (1U << 5) | (1U << 7)));
    assert(flushMask(1U) == 1U);
    assert(flushMask(1U << 3) == (1U << 18));
    assert(flushMask(1U << 7) == (1U << 25));
    assert(flushMask(0) == 0);

    uint32_t regs[8]{};
    regs[0] = (1200U << 16) | 1080U;
    regs[1] = 0;
    regs[2] = static_cast<uint32_t>(kSplashBase);
    regs[3] = 4320;
    uint64_t offset = UINT64_MAX;
    assert(pipeSnapshotValid(0, regs, kSplashBase, &layout,
                             1080, 2400, 4320, &offset));
    assert(offset == 0);
    regs[2] += 4320U * 1200U;
    regs[1] = 1200U << 16;
    assert(pipeSnapshotValid(1, regs, kSplashBase, &layout,
                             1080, 2400, 4320, &offset));
    assert(offset == 4320U * 1200U);
    regs[2] = static_cast<uint32_t>(kSplashBase + layout.frameBytes - 4);
    assert(!pipeSnapshotValid(1, regs, kSplashBase, &layout,
                              1080, 2400, 4320, &offset));
    regs[2] = static_cast<uint32_t>(kSplashBase + 4320U * 1200U);
    regs[1] = 1200U << 16;
    regs[3] = 4608;
    assert(!pipeSnapshotValid(1, regs, kSplashBase, &layout,
                              1080, 2400, 4320, &offset));
    regs[3] = 4320;
    regs[5] = 1;
    assert(!pipeSnapshotValid(1, regs, kSplashBase, &layout,
                              1080, 2400, 4320, &offset));
    regs[5] = 0;
    regs[7] = 1;
    assert(!pipeSnapshotValid(1, regs, kSplashBase, &layout,
                              1080, 2400, 4320, &offset));
    assert(nextSlot(0) == 1 && nextSlot(1) == 2 &&
           nextSlot(2) == 3 && nextSlot(3) == 1);
    uint64_t offsets[kPipeCount]{};
    uint32_t addresses[kPipeCount]{};
    offsets[0] = 64;
    offsets[1] = 4096;
    assert(flipAddresses(&layout, kSplashBase, 2, offsets, 3U, addresses));
    assert(addresses[0] == kSplashBase + 2 * layout.slotBytes + 64);
    assert(addresses[1] == kSplashBase + 2 * layout.slotBytes + 4096);
    assert(!flipAddresses(&layout, kSplashBase, 4, offsets, 3U, addresses));
    offsets[1] = layout.frameBytes;
    assert(!flipAddresses(&layout, kSplashBase, 1, offsets, 3U, addresses));
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True,
                        help="isolated integrated XNU source tree")
    args = parser.parse_args()
    header = args.source / "iokit/Kernel/arm/MarbleDpuScanout.h"
    if not header.is_file():
        parser.error(f"missing DPU scanout header: {header}")
    with tempfile.TemporaryDirectory(prefix="marble-fb-dpu-test-") as tmp:
        output = Path(tmp) / "test"
        subprocess.run(
            ["clang++", "-std=c++17", "-Wall", "-Wextra", "-Wformat=2",
             "-Werror", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=all", "-I", str(header.parent),
             "-x", "c++", "-", "-o", str(output)],
            input=TEST, text=True, check=True)
        subprocess.run([str(output)], check=True)
    print("PASS: DPU region, pipe decode, flush bits and slot sequence")


if __name__ == "__main__":
    main()
