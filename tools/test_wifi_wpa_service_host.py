#!/usr/bin/env python3
"""Host check for the station daemon payload the kernel installs at boot.

Compiles the real xnu/nw_wpa_service.c against the real assembly blob (which
embeds src/nw_supplicant_ios.bin) and asserts the bytes and the launchd job the
kernel will write. Nothing here boots anything.
"""
import argparse
import pathlib
import plistlib
import re
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "vendor/foxlinne-wifi"
SERVICE = BUNDLE / "xnu" / "nw_wpa_service.c"
BINARY = BUNDLE / "Ath12kWifi" / "src" / "nw_supplicant_ios.bin"

MAIN = r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>

extern const void *nw_wpa_binary_image(size_t *);
extern const char *nw_wpa_job_description(size_t *);
extern void nw_wpa_set_staged(int);
extern int nw_wpa_is_staged(void);

int main(void) {
  size_t length = 0;
  const void *image = nw_wpa_binary_image(&length);
  const char *job = nw_wpa_job_description(&length);
  if (!image || !job) return 1;
  if (nw_wpa_is_staged()) return 2;
  nw_wpa_set_staged(1);
  if (!nw_wpa_is_staged()) return 3;
  nw_wpa_set_staged(0);
  if (nw_wpa_is_staged()) return 4;
  {
    size_t image_length = 0;
    nw_wpa_binary_image(&image_length);
    printf("%zu\n", image_length);
  }
  return 0;
}
"""


def plist_literal(source: str) -> bytes:
    """Rebuild the job plist from the C string literal that describes it."""
    block = re.search(r"nw_wpa_job_text\[\] =\n(.*?);\n\n", source, re.S)
    if not block:
        raise SystemExit("job description literal not found")
    pieces = re.findall(r'"((?:[^"\\]|\\.)*)"', block.group(1))
    if not pieces:
        raise SystemExit("job description literal has no strings")
    text = "".join(pieces)
    return text.encode().decode("unicode_escape").encode("latin-1")


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(f"{' '.join(command)}\n{result.stderr[-2000:]}")
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true")
    parser.parse_args()
    payload = BINARY.read_bytes()
    checks = []
    if payload[:4] != b"\xcf\xfa\xed\xfe":
        raise SystemExit("payload is not a 64-bit Mach-O")
    checks.append("the payload is a 64-bit Mach-O")

    work = pathlib.Path(tempfile.mkdtemp(prefix="wpa-service."))
    try:
        asm = work / "blob.S"
        asm.write_text(
            ".section __DATA,__const\n.p2align 3\n"
            ".globl _nw_supplicant_image\n_nw_supplicant_image:\n"
            f'.incbin "{BINARY}"\n'
            ".globl _nw_supplicant_image_end\n_nw_supplicant_image_end:\n")
        run(["clang", "-target", "arm64-apple-macosx13.5", "-c", str(asm),
             "-o", str(work / "blob.o")])
        sizes = run(["xcrun", "size", "-m", str(work / "blob.o")])
        embedded = sum(int(line.split(":")[1].strip()) for line in sizes.splitlines()
                       if "(__TEXT, __text)" in line or "(__DATA, __const)" in line)
        if embedded != len(payload):
            raise SystemExit(f"blob is {embedded} bytes, payload is {len(payload)}")
        checks.append("the assembly blob carries every payload byte")

        (work / "main.c").write_text(MAIN)
        run(["clang", "-std=c11", "-Wall", "-Wextra", "-Werror",
             "-I", str(BUNDLE / "Ath12kWifi" / "include"),
             str(work / "main.c"), str(SERVICE), str(work / "blob.o"),
             "-o", str(work / "probe")])
        out = run([str(work / "probe")]).strip()
        if out != str(len(payload)):
            raise SystemExit(f"probe reported {out}, payload is {len(payload)}")
        checks.append("nw_wpa_binary_image() returns the payload and its length")
        checks.append("nw_wpa_set_staged()/nw_wpa_is_staged() round-trip")

        job = plist_literal(SERVICE.read_text())
        parsed = plistlib.loads(job)
        if parsed.get("Label") != "org.sweet.sweetwpa":
            raise SystemExit("unexpected job label")
        if parsed.get("ProgramArguments", [None])[0] != "/usr/libexec/sweetwpa":
            raise SystemExit("job does not point at the installed daemon")
        if parsed.get("RunAtLoad") is not True or parsed.get("KeepAlive") is not True:
            raise SystemExit("job would not start on load and stay up")
        arguments = parsed["ProgramArguments"]
        for expected in ("-D", "sheng", "-i", "wlan0"):
            if expected not in arguments:
                raise SystemExit(f"job is missing {expected}")
        checks.append("the job is a valid plist that starts the daemon on wlan0")
    finally:
        if not parser_keep:
            shutil.rmtree(work, ignore_errors=True)
    print('{"passed":true,"scenarios":%d}' % len(checks))
    for check in checks:
        print("  -", check)
    return 0


parser_keep = "--keep" in __import__("sys").argv
if __name__ == "__main__":
    raise SystemExit(main())
