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
    "bsd/dev/QcomRmtfs.c",
    "bsd/dev/QcomRmtfs.h",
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
            assert b"MARBLE MODEM PASQ0404" in target.read_bytes()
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
        elif relpath.endswith("QcomRmtfs.c"):
            data = target.read_bytes()
            assert b"qcom_rmtfs_handle" in data
            assert b"MARBLE RMTFS0403" in data
        elif relpath.endswith("QcomRmtfs.h"):
            assert b"QcomRmtfsStore" in target.read_bytes()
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
    patches = sorted(PATCHES.glob("*.patch"))
    later = []
    for candidate in patches[patches.index(patch) + 1:]:
        paths = tuple(path for path in PROFILE_PATHS if touches(candidate, path))
        if paths:
            later.append((candidate, paths))

    def apply_paths(candidate, paths, *, reverse=False):
        for relpath in paths:
            command = ["git", "apply"]
            if reverse:
                command.append("--reverse")
            command += ["-p1", f"--include={relpath}", str(candidate)]
            checked = run([*command, "--check"], work, check=False)
            if checked.returncode:
                return False, checked.stdout
            run(command, work)
        return True, ""

    # CI supplies the final tree after the whole patch series.  Later patches
    # may edit the same files as 0398 (notably marble_ufs.c), so peel those
    # hunks off in reverse order before checking 0398 itself.  A local source
    # snapshot that ends at 0398 remains supported as well.
    later_applied = True
    for candidate, paths in reversed(later):
        ok, _ = apply_paths(candidate, paths, reverse=True)
        if not ok:
            later_applied = False
            break
    if not later_applied:
        for relpath in PROFILE_PATHS:
            shutil.copy2(source / relpath, work / relpath)

    ok, details = apply_paths(patch, PROFILE_PATHS, reverse=True)
    if not ok:
        raise AssertionError(
            "0398 cannot be cleanly removed from the supplied integrated source:\n"
            + details
        )
    ok, details = apply_paths(patch, PROFILE_PATHS)
    if not ok:
        raise AssertionError(
            "0398 cannot be reapplied to the supplied integrated source:\n"
            + details
        )

    if later_applied:
        for candidate, paths in later:
            ok, details = apply_paths(candidate, paths)
            if not ok:
                raise AssertionError(
                    f"{candidate.name} cannot be replayed after 0398:\n" + details
                )

    for relpath in PROFILE_PATHS:
        if (work / relpath).read_bytes() != (source / relpath).read_bytes():
            raise AssertionError(f"0398 replay differs from supplied source: {relpath}")

    # 0404 must run on the path reached by ring-producing boots.  Keep the
    # PAS call outside marble_log_config(), whose marblecfg guard can return
    # before producing CFG1 on diagnostics that do not request a fixed profile.
    ufs_text = (source / "bsd/dev/marble_ufs.c").read_text()
    config_start = ufs_text.index("marble_log_config(void)")
    start_start = ufs_text.index("marble_log_start(void)", config_start)
    config_body = ufs_text[config_start:start_start]
    start_end = ufs_text.index("/* Root device for rd=ufsroot0", start_start)
    start_body = ufs_text[start_start:start_end]
    probe_call = "marble_modem_pas_probe();"
    if probe_call in config_body:
        raise AssertionError("0404 PAS probe is after marblecfg early-return inside marble_log_config")
    if start_body.count(probe_call) != 1:
        raise AssertionError("0404 PAS probe must be called exactly once from marble_log_start")
    if not (start_body.index("marble_log_config();") < start_body.index(probe_call)
            < start_body.index("kernel_thread_start(marble_log_thread")):
        raise AssertionError("0404 PAS probe is outside the reachable pre-ring log-start window")
    adsp_text = (source / "bsd/dev/marble_adsp.c").read_text()
    for marker in (
        "MARBLE MODEM PASQ0404: init ret=%#llx r1=%#llx r2=%#llx",
        "MARBLE MODEM MEMSETUP0405: ret=%#llx r1=%#llx r2=%#llx",
        "MARBLE MODEM LOAD0405: seg=%u paddr=%#x dst=%#llx filesz=%u memsz=%u",
        "MARBLE MODEM AUTH0405: ret=%#llx r1=%#llx r2=%#llx",
        "MARBLE MODEM FAILSHUT0405: ret=%#llx r1=%#llx r2=%#llx",
        "MARBLE MODEM LIFECYCLE0405: auth accepted, MPSS remains running",
    ):
        if adsp_text.count(marker) != 1:
            raise AssertionError(f"0405 lifecycle marker is missing or duplicated: {marker}")
    if "sa_scm_retry64(0x02, 0x02, 0x03" not in adsp_text:
        raise AssertionError("0405 PAS_MEM_SETUP call is missing")
    if "sa_scm_retry64(0x02, 0x05, 0x01" not in adsp_text:
        raise AssertionError("0405 PAS_AUTH_AND_RESET call is missing")
    suffix = f" plus {len(later)} later profile patches" if later_applied and later else ""
    output.append(
        "PASS 0398 forward replay equals supplied integrated source" + suffix
    )
    output.append("PASS 0404 PAS probe is called once from the pre-ring log-start path")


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
            adsp = "bsd/dev/marble_adsp.c"
            if (work / adsp).read_bytes() != (args.profile_source / adsp).read_bytes():
                raise AssertionError("integrated ADSP differs from clean PAS patch replay")
            lines.append("PASS integrated ADSP matches the complete patch replay")
            replay_profile(work, args.profile_source, lines)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
