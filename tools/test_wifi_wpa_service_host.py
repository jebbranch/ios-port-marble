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
SHIM = BUNDLE / "Ath12kWifi" / "src" / "nw_station_shim_ios.bin"

MAIN = r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>

extern const void *nw_wpa_binary_image(size_t *);
extern const void *nw_wpa_shim_image(size_t *);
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
    printf("%zu ", image_length);
  }
  {
    size_t shim_length = 0;
    if (!nw_wpa_shim_image(&shim_length)) return 5;
    printf("%zu\n", shim_length);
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
    for marker in (
        b"sheng: control endpoint not ready attempt",
        b"sheng: native control ready after",
        b"native control open failed after",
    ):
        if marker not in payload:
            raise SystemExit(f"station daemon is missing retry marker: {marker!r}")
    signature = subprocess.run(
        ["codesign", "-d", "--verbose=4", str(SHIM)],
        capture_output=True, text=True,
    )
    signature_text = signature.stdout + signature.stderr
    if signature.returncode != 0 or \
            "Identifier=com.apple.launchd_cache_loader" not in signature_text:
        raise SystemExit("shim is not signed as com.apple.launchd_cache_loader")
    run(["codesign", "--verify", "--strict", str(SHIM)])
    checks = []
    for name, blob in (("daemon", payload), ("shim", SHIM.read_bytes())):
        if blob[:4] != b"\xcf\xfa\xed\xfe":
            raise SystemExit(f"{name} payload is not a 64-bit Mach-O")
    checks.append("both payloads are 64-bit Mach-O files")
    checks.append("the boot shim has the launchd_cache_loader signing identity")

    work = pathlib.Path(tempfile.mkdtemp(prefix="wpa-service."))
    try:
        objects = []
        for stem, source in (("nw_supplicant_ios", BINARY),
                             ("nw_station_shim_ios", SHIM)):
            asm = work / (stem + ".S")
            asm.write_text(
                ".section __DATA,__const\n.p2align 3\n"
                f".globl _{stem}_image\n_{stem}_image:\n"
                f'.incbin "{source}"\n'
                f".globl _{stem}_image_end\n_{stem}_image_end:\n")
            obj = work / (stem + ".o")
            run(["clang", "-target", "arm64-apple-macosx13.5", "-c", str(asm),
                 "-o", str(obj)])
            sizes = run(["xcrun", "size", "-m", str(obj)])
            embedded = sum(int(line.split(":")[1].strip())
                           for line in sizes.splitlines()
                           if "(__TEXT, __text)" in line or
                              "(__DATA, __const)" in line)
            if embedded != len(source.read_bytes()):
                raise SystemExit(f"{stem} blob carries {embedded} bytes, "
                                 f"payload is {len(source.read_bytes())}")
            objects.append(str(obj))
        checks.append("both assembly blobs carry every payload byte")

        (work / "main.c").write_text(MAIN)
        run(["clang", "-std=c11", "-Wall", "-Wextra", "-Werror",
             "-I", str(BUNDLE / "Ath12kWifi" / "include"),
             str(work / "main.c"), str(SERVICE), *objects,
             "-o", str(work / "probe")])
        out = run([str(work / "probe")]).strip().split()
        expected = [str(len(payload)), str(len(SHIM.read_bytes()))]
        if out != expected:
            raise SystemExit(f"probe reported {out}, expected {expected}")
        checks.append("the daemon and the boot shim are both reachable by length")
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
        for expected in ("-D", "sheng", "-i", "en0"):
            if expected not in arguments:
                raise SystemExit(f"job is missing {expected}")
        checks.append("the job is a valid plist that starts the daemon on en0")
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
