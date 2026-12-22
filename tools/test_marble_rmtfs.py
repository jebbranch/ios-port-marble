#!/usr/bin/env python3
"""Strict host gate for the pure QMI RMTFS codec."""
from pathlib import Path
import argparse
import subprocess
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path,
                    default=root / "verify/modem-codecs-0399-0400/trees/replay-0401")
    source = ap.parse_args().source
    with tempfile.TemporaryDirectory(prefix="marble-rmtfs-") as tmp:
        exe = Path(tmp) / "rmtfs"
        subprocess.run([
            "clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            "-I", str(source / "bsd/dev"),
            str(source / "bsd/dev/QcomQrtr.c"),
            str(source / "bsd/dev/QcomRmtfs.c"),
            str(root / "tools/tests/marble_rmtfs_host.c"), "-o", str(exe),
        ], check=True)
        subprocess.run([exe], check=True)
    print("PASS: strict RMTFS host tests (ASan/UBSan)")


if __name__ == "__main__":
    main()
