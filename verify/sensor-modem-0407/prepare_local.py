#!/usr/bin/env python3
"""Prepare a new local iOS-target DXB tree through patch 0406. No device access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

DXB_REV = "663906528d1cd5ea8fde7de6f16de73db9511549"
XNU_REV = "1b191cb58250d0705d8a51287127505aa4bc0789"
ALLOWED = {
    "0172-marble-shm-plain-physical.patch",
    "0361-marble-ioclass-fallback-scope.patch",
    "0362-marble-accel-single-name.patch",
    "0363-marble-accel-scalar-and-type.patch",
}


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dependency-dxb", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--resume", action="store_true", help="retry an interrupted staging step")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[2]
    dep, out = args.dependency_dxb.resolve(), args.out.absolute()
    assert not out.exists() or args.resume, out
    assert shutil.disk_usage(out.parent).free > 5 * 1024**3
    kdk = dep.parents[2] / "kdk-13.5/KDK_13.5_22G74.kdk/KDK.pkg/Payload"
    # The dependency tree is normally .../trees/dev/dxb.
    if not (kdk / "System/Library/KernelSupport").is_dir():
        kdk = Path("/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/kdk-13.5/KDK_13.5_22G74.kdk/KDK.pkg/Payload")
    assert (kdk / "System/Library/KernelSupport").is_dir()
    out.mkdir(exist_ok=args.resume)
    dxb = out / "dxb"
    if not args.resume:
        run("git", "clone", "--local", str(dep), str(dxb))
        run("git", "-C", str(dxb), "checkout", "--detach", DXB_REV)
        run("git", "clone", "--local", "--branch", "xnu-8796.141.3",
            str(dep / "xnu"), str(dxb / "xnu"))
    actual = subprocess.check_output(["git", "-C", str(dxb / "xnu"), "rev-parse", "HEAD"], text=True).strip()
    assert actual == XNU_REV, actual
    # Reuse built public tools and libraries, with no installed kernel or link products.
    def ignore_kernels(path, names):
        return ["Kernels"] if path.endswith("/System/Library") and "Kernels" in names else []
    if not args.resume:
        shutil.copytree(dep / "fakeroot", dxb / "fakeroot", symlinks=True, ignore=ignore_kernels)
    patches = []
    for path in sorted((repo / "xnu/patches").iterdir()):
        if path.suffix not in (".patch", ".sh"):
            continue
        prefix = re.match(r"(\d{4})[a-z]?-", path.name)
        if prefix and int(prefix.group(1)) <= 406:
            shutil.copy2(path, dxb / "patches" / path.name)
            patches.append({"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    script = (dxb / "build.sh").read_text()
    anchor = "    # specify location of mig (bootstrap_cmds)\n"
    assert script.count(anchor) == 1
    ios = "    sed -i '' 's|-DXNU_TARGET_OS_OSX|-DXNU_TARGET_OS_IOS|g' \"${WORK_DIR}/xnu/makedefs/MakeInc.def\"\n"
    script = script.replace(anchor, ios + anchor)
    assert script.count('main "$@"') == 1
    script = script.replace('main "$@"', "patches")
    (dxb / "prepare-patches.sh").write_text(script)
    env = dict(os.environ, MACOS_VERSION="13.5", MACHINE_CONFIG="MARBLE",
               KERNEL_CONFIG="DEVELOPMENT", ARCH_CONFIG="ARM64", KDKROOT=str(kdk),
               MARBLE_XNU_IOS_TARGET="1", CODEQL="0",
               GIT_HTTP_LOW_SPEED_LIMIT="1000", GIT_HTTP_LOW_SPEED_TIME="30",
               GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url.ssh://git@github.com/.insteadOf",
               GIT_CONFIG_VALUE_0="https://github.com/",
               GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=20")
    env["PATH"] = "/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin:/Applications/Xcode.app/Contents/Developer/usr/bin:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"
    with (out / "prepare.log").open("w") as log:
        run("bash", "prepare-patches.sh", cwd=dxb, env=env, stdout=log, stderr=subprocess.STDOUT)
    log = (out / "prepare.log").read_text()
    skipped = re.findall(r"Skipping patch (\S+)", log)
    bad = [Path(p).name for p in skipped if (repo / "xnu/patches" / Path(p).name).exists() and Path(p).name not in ALLOWED]
    assert not bad, bad
    assert "-DXNU_TARGET_OS_IOS" in (dxb / "xnu/makedefs/MakeInc.def").read_text()
    reference = repo / "verify/sensor-modem-0406/trees/check/bsd/dev/marble_adsp.c"
    assert (dxb / "xnu/bsd/dev/marble_adsp.c").read_bytes() == reference.read_bytes()
    run("git", "-C", str(dxb / "xnu"), "add", "--all")
    run("git", "-C", str(dxb / "xnu"), "commit", "-m", "baseline: current numbered series through 0406, iOS target")
    report = {"device_access": False, "dxb_revision": DXB_REV, "xnu_upstream_revision": XNU_REV,
              "source_root": str(dxb / "xnu"), "kdk": str(kdk), "ios_target": True,
              "marble_adsp_matches_0406": True, "repository_skips": [Path(p).name for p in skipped if (repo / "xnu/patches" / Path(p).name).exists()],
              "patch_manifest": patches}
    (out / "baseline-0406.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k:v for k,v in report.items() if k != "patch_manifest"}, indent=2))


if __name__ == "__main__":
    main()
