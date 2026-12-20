#!/usr/bin/env python3
"""Replay the framebuffer fit-to-panel patch and verify edge-preserving scale."""
from pathlib import Path
import subprocess
import tempfile

from test_fb_owner_fence import CLIENT, STUBS, methods

ROOT = Path(__file__).resolve().parents[1]
FILE = Path("iokit/Kernel/arm/MarbleFramebuffer.cpp")


def replay(temp):
    for patch in sorted((ROOT / "xnu/patches").glob("*.patch")):
        data = patch.read_bytes()
        if ("+++ b/" + str(FILE)).encode() not in data:
            continue
        apply = ["git", "apply", "-p1", "--include=" + str(FILE)]
        subprocess.run([*apply, "--check", patch], cwd=temp, check=True)
        subprocess.run([*apply, patch], cwd=temp, check=True)
    return (temp / FILE).read_text()


TESTS = r'''
static void put32(uint8_t *p, int off, uint32_t v) { memcpy(p + off, &v, 4); }

static void queueFull(AppleCLCD &fb, uint32_t id) {
    uint8_t rec[MARBLE_FB_SWAP_REC_SIZE] = {};
    put32(rec, 0x50, 1);
    put32(rec, 0x54, id);
    put32(rec, 0x104, 1);
    put32(rec, 0x64, 0); put32(rec, 0x68, 0);
    put32(rec, 0x6c, 1125); put32(rec, 0x70, 2436);
    put32(rec, 0xc4, 0); put32(rec, 0xc8, 0);
    put32(rec, 0xcc, 1125); put32(rec, 0xd0, 2436);
    fb.swap(rec);
}

static void tick(AppleCLCD &fb) {
    nowUS = fb.fVsync->deadline;
    AppleCLCD::vsyncFired(&fb, fb.fVsync);
}

int main() {
    for (unsigned i = 1; i < 4; i++) {
        auto &s = surfaces[i];
        s.id = i;
        s.pixels.resize(i == 1 ? 1080 * 2400 : (4608 / 4) * 2436, 0);
        s.backing.size = s.pixels.size() * 4;
        if (i != 1) {
            s.width = 1125;
            s.height = 2436;
            /* Match backboardd's padded full-screen IOSurface row stride. */
            s.bytesPerRow = 4608;
        }
    }
    auto &panel = surfaces[1].pixels;
    auto &src = surfaces[2];
    const uint32_t sourceStride = 4608 / 4;
    src.pixels[0] = 0x11;
    src.pixels[1124] = 0x22;
    src.pixels[(2436 - 1) * sourceStride] = 0x33;
    src.pixels[(2436 - 1) * sourceStride + 1124] = 0x44;

    requestedHz = 60;
    metal = false;
    AppleCLCD fb{};
    assert(fb.start(nullptr));
    assert(fb.fScaleToPanel);
    assert(fb.fLogicalW == 1125 && fb.fLogicalH == 2436);
    assert(fb.fWidth == 1080 && fb.fHeight == 2400);
    assert(logText.find("MARBLE FB FIT: logical=1125x2436 panel=1080x2400 mode=scale\n") != std::string::npos);

    queueFull(fb, 2);
    tick(fb);
    assert(panel.front() == 0x11);
    assert(panel[1079] == 0x22);
    assert(panel[(2399 * 1080)] == 0x33);
    assert(panel[(2400 * 1080) - 1] == 0x44);
    assert(!fb.fCopying);
    puts("PASS 1125x2436 logical canvas scaled to full 1080x2400 panel without edge crop");
}
'''


def main():
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        program = STUBS + methods(replay(temp)) + TESTS
        compiler = [
            "clang++", "-std=c++17", "-Wall", "-Wextra", "-Wformat=2",
            "-Werror", "-x", "c++", "-",
        ]
        subprocess.run([*compiler, "-fsyntax-only"], input=program, text=True, check=True)
        subprocess.run(
            [*compiler, "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             "-o", temp / "test"],
            input=program, text=True, check=True,
        )
        subprocess.run([temp / "test"], check=True)


if __name__ == "__main__":
    main()
