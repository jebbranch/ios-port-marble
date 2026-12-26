#!/usr/bin/env python3
"""Strict host gate for the pure MP_ASSIGN argument codec."""
import argparse
from pathlib import Path
import subprocess
import tempfile

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True,
                        help="XNU source tree containing bsd/dev/marble_modem_mp_assign.c")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    dev = args.source / "bsd/dev"
    with tempfile.TemporaryDirectory(prefix="marble-mp-assign-") as tmp:
        exe = Path(tmp) / "mp-assign"
        cc = ["clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
              "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-I", str(dev)]
        subprocess.run(cc + [str(dev / "marble_modem_mp_assign.c"),
                             str(root / "tools/tests/marble_modem_mp_assign_host.c"),
                             "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
    print("PASS: strict MP_ASSIGN host test (ASan/UBSan)")

if __name__ == "__main__":
    main()
