#!/usr/bin/env python3
"""Strict host gates for the pure GLINK/QRTR/QMI transport codecs."""
from pathlib import Path
import argparse
import subprocess
import tempfile


def build_and_run(source, name, harness):
    with tempfile.TemporaryDirectory(prefix=f"marble-{name}-") as tmp:
        exe = Path(tmp) / name
        cc = [
            "clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            "-I", str(source / "bsd/dev"),
            str(source / "bsd/dev" / f"Qcom{name.title()}.c"),
            str(harness), "-o", str(exe),
        ]
        subprocess.run(cc, check=True)
        subprocess.run([exe], check=True)


def main():
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--source", type=Path,
        default=root / "verify/modem-codecs-0399-0400/trees/source",
        help="XNU source tree containing bsd/dev/QcomGlink.c and QcomQrtr.c",
    )
    args = ap.parse_args()
    build_and_run(args.source, "glink", root / "tools/tests/marble_glink_host.c")
    build_and_run(args.source, "qrtr", root / "tools/tests/marble_qrtr_host.c")
    if (args.source / "bsd/dev/marble_modem_dms.h").exists():
        build_and_run(args.source, "qrtr", root / "tools/tests/marble_modem_dms_host.c")
    print("PASS: strict GLINK/QRTR/QMI transport host tests (ASan/UBSan)")


if __name__ == "__main__":
    main()
