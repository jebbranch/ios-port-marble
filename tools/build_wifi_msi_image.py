#!/usr/bin/env python3
"""Build and verify a local-only Wi-Fi MSI diagnostic boot image."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_KERNEL_SHA256 = (
    "b6d9d2f9287afd1973b622e0552d47c9774b2739632bb8c391f6a687278dd370"
)
WRONG_TUNABLE = "unentitled_ios_simulator"
RIGHT_TUNABLE = "unentitled_ios_sim_launch"
CAPABILITY_MARKER = "MARBLE WIFI CAPS: reject=%s offset=%#x raw=%#x errno=%d"
BASE_ARGS = (
    "debug=0xc serial=3 cpus=8 keepsyms=1 -noprogress rd=ufsroot0 "
    "ufsroot=userdata ufsroot_lba=0x3603600 ufsroot_blocks=5243387 "
    "ufsrw=1 rootrw=1 wdt=-1 marbleusb=2 marbleusb=1 ufslogsecs=1 "
    "marblesample=- cs_enforcement_disable=1 unentitled_ios_sim_launch=1 "
    "marbletouch=0 marble_touch=0 marblefb_noconsole=1 marbleiolog=- "
    "marbleadsp=0 gicrstride=0x40000 marblebatt=0 marbleglink=0 "
    "marblegpu=0 marblelog=1 marblewifi=3 marblereboot=1"
)
REQUIRED_MARKERS = (
    "MARBLE MARK: wifi runtime v1 embedded=%d admitted=%d",
    "MARBLE MARK: wifi handoff v1 readonly=1 stage=%d gdsc=%#x halted=%#x wlan=%#x perst=%#x",
    "MARBLE MARK: wifi pcie v2 stage=%d id=%#x subsystem=%#x bar=%#x bytes=%#x soc=%#x sub=%#x",
    "msi-cap",
)
REQUIRED_SYMBOLS = (
    "_marble_wifi_runtime_start", "_nw_wifi_start",
    "_marble_wifi_smmu_commit", "_marble_wifi_init",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*args, cwd=None, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_args(command):
    words = command.split()
    pairs = [word.split("=", 1) for word in words if "=" in word]
    flags = dict(pairs)
    if len(flags) != len(pairs):
        raise ValueError("duplicate boot-argument key")
    if len(command.encode()) > 590:
        raise ValueError("boot-args exceed the 590-byte project budget")
    if words.count("-noprogress") != 1:
        raise ValueError("expected exactly one -noprogress argument")
    if flags.get(RIGHT_TUNABLE) != "1":
        raise ValueError(f"missing required {RIGHT_TUNABLE}=1 boot argument")
    if WRONG_TUNABLE in flags:
        raise ValueError(f"rejected misspelled boot argument: {WRONG_TUNABLE}")
    expected = {
        "cpus": "8", "marblewifi": "3", "marbleadsp": "0",
        "marbleglink": "0", "marblegpu": "0", "marblelog": "1",
        "marblereboot": "1", "marbletouch": "0", "marble_touch": "0",
        "marbleiolog": "-",
    }
    for name, value in expected.items():
        if flags.get(name) != value:
            raise ValueError(f"unexpected {name}: {flags.get(name)!r}")
    if not re.fullmatch(r"\d{10}", flags.get("marbletime", "")):
        raise ValueError("marbletime must be a ten-digit identity")
    if any("=" not in word and word != "-noprogress" for word in words):
        raise ValueError("unexpected bare boot argument")
    allowed = {word.split("=", 1)[0] for word in BASE_ARGS.split() if "=" in word}
    if set(flags) != allowed | {"marbletime"}:
        raise ValueError("boot-argument set differs from the reviewed Wi-Fi profile")
    return flags


def verify_bundle_kernel(kernel, expected_sha=EXPECTED_KERNEL_SHA256, patch_cntp=False):
    data = kernel.read_bytes()
    if sha(data) != expected_sha:
        raise ValueError("kernel SHA-256 differs from the reviewed MSI fallback kernel")
    if patch_cntp:
        original = bytes.fromhex("28e21bd5")
        if data.count(original) != 1:
            raise ValueError("raw kernel must contain exactly one CNTP_CTL instruction")
        data = data.replace(original, bytes.fromhex("1f2003d5"), 1)
    if bytes.fromhex("28e21bd5") in data:
        raise ValueError("kernel still contains the CNTP_CTL instruction")
    if any(marker.encode() not in data for marker in REQUIRED_MARKERS):
        raise ValueError("kernel is missing a required Wi-Fi/MSI marker")
    nm = subprocess.check_output(["xcrun", "nm", "-gU", str(kernel)], text=True)
    found = set(re.findall(r"\b(_(?:marble_wifi_runtime_start|nw_wifi_start|"
                           r"marble_wifi_smmu_commit|marble_wifi_init))$", nm,
                           re.M))
    if found != set(REQUIRED_SYMBOLS):
        raise ValueError(f"Wi-Fi symbols mismatch: found {sorted(found)}")
    return data


def verify_payload_kernel(payload_data, kernel_data, pack):
    kernel_copy = bytearray(kernel_data)
    macho = pack.parse_macho(kernel_copy)
    pack.apply_chained_fixups(kernel_copy, macho)
    segment_count = struct.unpack_from("<I", payload_data, 12)[0]
    segments = [struct.unpack_from("<4Q", payload_data, 0x2A8 + i * 32)
                for i in range(segment_count)]
    checked = 0
    for segment in macho["segs"]:
        if not segment["vmsize"]:
            continue
        matches = [item for item in segments if item[0] == segment["vmaddr"]]
        if len(matches) != 1:
            raise ValueError("payload segment map does not match linked kernel")
        _, size, offset, count = matches[0]
        if (size, count) != (segment["vmsize"], segment["filesize"]):
            raise ValueError("payload segment size differs from linked kernel")
        if payload_data[offset:offset + count] != kernel_copy[
                segment["fileoff"]:segment["fileoff"] + count]:
            raise ValueError("payload segment bytes differ from linked kernel")
        checked += 1
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", type=Path, required=True,
                        help="linked Wi-Fi kernel; raw only with --patch-cntp")
    parser.add_argument("--kernel-sha256", default=EXPECTED_KERNEL_SHA256,
                        help="reviewed input SHA-256; defaults to the boot77 patched kernel")
    parser.add_argument("--patch-cntp", action="store_true",
                        help="NOP the unique CNTP instruction in an output copy of a raw kernel")
    parser.add_argument("--attempt", type=int, default=77,
                        help="planned attempt number, used only for artifact naming and budget metadata")
    parser.add_argument("--require-capability-diagnostics", action="store_true",
                        help="reject kernels without the full capability rejection marker")
    parser.add_argument("--adt", type=Path, required=True,
                        help="verified Marble ADT")
    parser.add_argument("--firmware-blob", type=Path, required=True,
                        help="existing ADSP blob used in the MARBLEXNU payload")
    parser.add_argument("--out-dir", type=Path, required=True,
                        help="new, unused local output directory")
    parser.add_argument("--marbletime", type=int, default=int(time.time()))
    args = parser.parse_args()

    if not args.out_dir.is_absolute() or args.out_dir.exists():
        parser.error("--out-dir must be an absolute, unused path")
    for path in (args.kernel, args.adt, args.firmware_blob):
        if not path.is_absolute() or not path.is_file():
            parser.error(f"input must be an existing absolute file: {path}")
    if not 1_000_000_000 <= args.marbletime <= 9_999_999_999:
        parser.error("--marbletime must be exactly ten decimal digits")
    if not re.fullmatch(r"[0-9a-f]{64}", args.kernel_sha256):
        parser.error("--kernel-sha256 must be 64 lowercase hex characters")
    if not 1 <= args.attempt <= 120:
        parser.error("--attempt must be within the 120-attempt budget")

    kernel_data = verify_bundle_kernel(args.kernel, args.kernel_sha256, args.patch_cntp)
    if args.require_capability_diagnostics and CAPABILITY_MARKER.encode() not in kernel_data:
        raise ValueError("kernel is missing capability rejection diagnostics")
    command = BASE_ARGS + f" marbletime={args.marbletime}"
    flags = parse_args(command)
    args.out_dir.mkdir(parents=True)
    output = args.out_dir.resolve()
    payload = output / "marble-adsp.payload"
    shim = output / "shim"
    image = output / f"wifi-0303-msi-boot{args.attempt}.img"
    kernel_path = args.kernel
    cntp_offset = None
    if args.patch_cntp:
        cntp_offset = args.kernel.read_bytes().index(bytes.fromhex("28e21bd5"))
        kernel_path = output / "kernel.adsp"
        kernel_path.write_bytes(kernel_data)

    run("python3", "-B", "-I", str(ROOT / "scripts/mkpayload.py"),
        str(kernel_path), str(args.adt), str(payload), "--cmdline", command,
        "--ramdisk", str(args.firmware_blob))
    shutil.copytree(ROOT / "shim", shim,
                    ignore=shutil.ignore_patterns("out", "out-xnu", ".git"))
    env = os.environ.copy()
    for name in list(env):
        if name.startswith(("GP_", "PCM_")) or name == "GPU_PROBE_LEVEL":
            env.pop(name)
    env["GPU_PROBE_LEVEL"] = "0"
    run("bash", str(shim / "build_xnu.sh"), str(payload), cwd=shim, env=env)
    shutil.copyfile(shim / "out-xnu/shim-xnu.img", image)

    payload_data = payload.read_bytes()
    actual = payload_data[0x48:0x2A8].split(b"\0", 1)[0].decode()
    if actual != command:
        raise ValueError("built payload cmdline is not the requested full command")
    flags = parse_args(actual)
    boot_body = (shim / "out-xnu/Image").read_bytes()
    image_data = image.read_bytes()
    if image_data[:8] != b"ANDROID!":
        raise ValueError("output is not an Android boot image")
    kernel_size = struct.unpack_from("<I", image_data, 8)[0]
    if image_data[4096:4096 + kernel_size] != boot_body:
        raise ValueError("Android boot kernel body differs from shim Image")
    if not boot_body.endswith(payload_data):
        raise ValueError("shim Image does not end with the exact verified payload")
    pack = load("wifi_mkpayload", ROOT / "scripts/mkpayload.py")
    segments_checked = verify_payload_kernel(payload_data, kernel_data, pack)

    manifest = {
        "passed": True,
        "image": str(image),
        "image_bytes": len(image_data),
        "image_sha256": sha(image_data),
        "kernel_sha256": sha(kernel_data),
        "input_kernel_sha256": args.kernel_sha256,
        "cntp_nop_offset": hex(cntp_offset) if cntp_offset is not None else None,
        "payload_sha256": sha(payload_data),
        "cmdline": actual,
        "cmdline_bytes": len(actual.encode()),
        "required_tunable_present_once": actual.split().count(
            f"{RIGHT_TUNABLE}=1") == 1,
        "misspelled_tunable_absent": WRONG_TUNABLE not in flags,
        "marbletime": flags["marbletime"],
        "payload_rebuilt_from_verified_inputs": True,
        "payload_kernel_segments_verified": segments_checked,
        "android_kernel_body_matches_shim_image": True,
        "shim_image_ends_with_payload": True,
        "required_runtime_markers_present": [
            "wifi runtime", "wifi handoff", "wifi pcie", "msi-cap",
        ] + ([CAPABILITY_MARKER] if args.require_capability_diagnostics else []),
        "wifi_symbols_present": list(REQUIRED_SYMBOLS),
        "gpu_probe_level": 0,
        "device_booted": False,
        "pushed": False,
        "planned_attempt": args.attempt,
        "budget": f"{args.attempt - 1}/120",
    }
    (output / "static-preflight.json").write_text(
        json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
