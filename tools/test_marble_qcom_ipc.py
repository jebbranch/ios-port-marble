#!/usr/bin/env python3
"""Strict host tests for bounded SMEM/SMP2P codecs."""
from pathlib import Path
import argparse
import subprocess
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--source", type=Path,
        default=root / "verify/modem-codecs-0399-0400/trees/source",
        help="XNU source tree containing bsd/dev/marble_qcom_ipc.c",
    )
    args = ap.parse_args()
    source = args.source / "bsd/dev"
    harness = root / "tools/tests/marble_qcom_ipc_host.c"
    with tempfile.TemporaryDirectory(prefix="marble-qcom-ipc-") as tmp:
        exe = Path(tmp) / "qcom-ipc-test"
        cc = [
            "clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            "-I", str(source), str(source / "marble_qcom_ipc.c"),
            str(harness), "-o", str(exe),
        ]
        subprocess.run(cc, check=True)
        subprocess.run([exe], check=True)
    print("PASS: strict SMEM/SMP2P codec host tests (bounds, corruption, SSR ack)")


if __name__ == "__main__":
    main()
