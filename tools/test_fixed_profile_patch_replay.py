#!/usr/bin/env python3
"""Replay the ADSP, firmware-slot, and fixed-profile patch gates offline."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "xnu/patches"
REPLAY_PATHS = (
    "bsd/dev/marble_adsp.c",
    "bsd/dev/marble_kernel_firmware.c",
    "bsd/dev/marble_mdt.c",
    "bsd/dev/marble_mdt.h",
    "bsd/dev/LICENSE.marble-qcom",
    "bsd/dev/marble_qcom_ipc.c",
    "bsd/dev/marble_qcom_ipc.h",
    "bsd/dev/QcomGlink.c",
    "bsd/dev/QcomGlink.h",
    "bsd/dev/QcomQrtr.c",
    "bsd/dev/QcomQrtr.h",
)
PROFILE_PATHS = (
    "bsd/dev/marble_ufs.c",
    "pexpert/gen/bootargs.c",
    "pexpert/pexpert/arm64/Makefile",
    "pexpert/pexpert/arm64/marble_fixed_profile.h",
)


def run(args, cwd, *, check=True):
    return subprocess.run(
        args, cwd=cwd, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, check=check,
    )


def touches(patch, path):
    text = patch.read_text(errors="replace")
    return f"+++ b/{path}\n" in text or f"--- a/{path}\n" in text


def replay_new_files(work, output):
    for relpath in REPLAY_PATHS:
        applied = []
        for patch in sorted(PATCHES.glob("*.patch")):
            if not touches(patch, relpath):
                continue
            command = ["git", "apply", "-p1", f"--include={relpath}"]
            checked = run([*command, "--check", str(patch)], work, check=False)
            if checked.returncode:
                raise AssertionError(
                    f"{patch.name} cannot replay on {relpath}:\n{checked.stdout}"
                )
            run([*command, str(patch)], work)
            applied.append(patch.name)
        target = work / relpath
        if not target.is_file():
            raise AssertionError(f"patch series did not create {relpath}")
        if relpath.endswith("marble_adsp.c"):
            assert b"PASQ1 BEGIN" in target.read_bytes()
            assert b"sa_pas_reset_after_query" in target.read_bytes()
        elif relpath.endswith("marble_kernel_firmware.c"):
            assert b'{"libvulkan.bin"' in target.read_bytes()
        elif relpath.endswith("marble_mdt.h"):
            assert b"marble_mdt_parse" in target.read_bytes()
        elif relpath.endswith("marble_qcom_ipc.c"):
            data = target.read_bytes()
            assert b"marble_smem_partition" in data
            assert b"MARBLE QCOMIPC0400" in data
        elif relpath.endswith("marble_qcom_ipc.h"):
            assert b"marble_smp2p_service" in target.read_bytes()
        elif relpath.endswith("QcomGlink.c"):
            assert b"qcom_glink_poll" in target.read_bytes()
            assert b"MARBLE GLINK0401" in target.read_bytes()
        elif relpath.endswith("QcomGlink.h"):
            assert b"QcomGlinkChannel" in target.read_bytes()
        elif relpath.endswith("QcomQrtr.c"):
            assert b"qcom_qrtr_receive" in target.read_bytes()
            assert b"MARBLE QRTR0401" in target.read_bytes()
        elif relpath.endswith("QcomQrtr.h"):
            assert b"QcomQmiMessage" in target.read_bytes()
        else:
            assert b"BSD-2-Clause-Patent" in target.read_bytes()
        output.append(f"PASS {relpath}: " + ", ".join(applied))


def replay_profile(work, source, output):
    copied = []
    for relpath in PROFILE_PATHS:
        src = source / relpath
        if src.is_file():
            dst = work / relpath
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied.append(relpath)
    required = set(PROFILE_PATHS)
    if set(copied) != required:
        raise AssertionError(
            f"profile source missing files: {sorted(required - set(copied))}"
        )

    patch = PATCHES / "0398-marble-compile-time-fixed-profile.patch"
    reverse = run(
        ["git", "apply", "--reverse", "--check", "-p1", str(patch)],
        work, check=False,
    )
    if reverse.returncode:
        raise AssertionError(
            "0398 cannot be cleanly removed from the supplied integrated source:\n"
            + reverse.stdout
        )
    run(["git", "apply", "--reverse", "-p1", str(patch)], work)
    run(["git", "apply", "--check", "-p1", str(patch)], work)
    run(["git", "apply", "-p1", str(patch)], work)
    for relpath in PROFILE_PATHS:
        if (work / relpath).read_bytes() != (source / relpath).read_bytes():
            raise AssertionError(f"0398 replay differs from supplied source: {relpath}")
    output.append("PASS 0398 forward replay equals supplied integrated source")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--profile-source", type=Path,
        help="integrated XNU source after applying 0398; checks reversible replay",
    )
    args = ap.parse_args()
    lines = []
    with tempfile.TemporaryDirectory(prefix="marble-fixed-profile-replay-") as tmp:
        work = Path(tmp)
        replay_new_files(work, lines)
        if args.profile_source:
            replay_profile(work, args.profile_source, lines)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
