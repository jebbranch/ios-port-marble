#!/usr/bin/env python3
"""Compile and test the panel-pixel to normalized HID-coordinate mapping."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "xnu/patches/0387-marble-touch-panel-normalized.patch"


def main():
    patch = PATCH.read_text()
    start = patch.index("+static IOFixed\n+marble_touch_fit_normalize(")
    end = patch.index("\n+\n", start)
    helper = "\n".join(line[1:] for line in patch[start:end].splitlines())
    assert patch.count("+\t\tnx = marble_touch_fit_normalize(x, 1080);") == 1
    assert patch.count("+\t\tny = marble_touch_fit_normalize(y, 2400);") == 1
    added = "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))
    assert "fLogicalW / 1080" not in added and "fLogicalH / 2400" not in added

    test = r'''
#include <cassert>
#include <cstdint>
using IOFixed = int32_t;
''' + helper + r'''
int main() {
    assert(marble_touch_fit_normalize(0, 1080) == 0);
    assert(marble_touch_fit_normalize(540, 1080) == 32768);
    assert(marble_touch_fit_normalize(1079, 1080) == 65475);
    assert(marble_touch_fit_normalize(0, 2400) == 0);
    assert(marble_touch_fit_normalize(1200, 2400) == 32768);
    assert(marble_touch_fit_normalize(2399, 2400) == 65508);
    assert(marble_touch_fit_normalize(1079, 1080) <= 65536);
    assert(marble_touch_fit_normalize(2399, 2400) <= 65536);
}
'''
    subprocess.run(
        ["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-x", "c++",
         "-fsyntax-only", "-"],
        input=test, text=True, check=True,
    )
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "marble-touch-fit-test"
        subprocess.run(
            ["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-x", "c++",
             "-", "-o", str(binary)],
            input=test, text=True, check=True,
        )
        subprocess.run([binary], check=True)
    print("PASS panel pixels map linearly to normalized HID coordinates")


if __name__ == "__main__":
    main()
