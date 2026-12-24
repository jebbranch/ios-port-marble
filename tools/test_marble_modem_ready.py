#!/usr/bin/env python3
"""Strict synthetic-only tests for read-only MPSS state observations."""
import argparse
from pathlib import Path
import subprocess
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, required=True,
        help="XNU tree containing bsd/dev/marble_modem_ready.c",
    )
    parser.add_argument(
        "--ipc-source", type=Path,
        help="XNU tree containing the unchanged 0400 SMEM/SMP2P codec",
    )
    args = parser.parse_args()
    source = args.source / "bsd/dev"
    ipc_source = (args.ipc_source or args.source) / "bsd/dev"
    harness = root / "tools/tests/marble_modem_ready_host.c"
    common = [
        "clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
        "-I", str(source), "-I", str(ipc_source),
    ]
    with tempfile.TemporaryDirectory(prefix="marble-modem-ready-") as tmp:
        obj = Path(tmp) / "ready.o"
        exe = Path(tmp) / "ready-test"
        subprocess.run(common + [
            "-Dmarble_smem_find=ready_test_smem_find", "-c",
            str(source / "marble_modem_ready.c"), "-o", str(obj),
        ], check=True)
        subprocess.run(common + [
            str(obj), str(ipc_source / "marble_qcom_ipc.c"), str(harness),
            "-o", str(exe),
        ], check=True)
        subprocess.run([str(exe)], check=True)
    print("PASS: strict ASan/UBSan MPSS read-only snapshot and freshness tests")


if __name__ == "__main__":
    main()
