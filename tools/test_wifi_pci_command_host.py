#!/usr/bin/env python3
"""Compile and run the PCI Command BME-off safety-gate host cases."""
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools/wifi_pci_command_host.c"


def main() -> None:
    clang = shutil.which("clang")
    if not clang:
        raise SystemExit("clang is required")
    with tempfile.TemporaryDirectory(prefix="wifi-pci-guard.") as temporary:
        binary = Path(temporary) / "wifi-pci-guard"
        subprocess.run(
            [
                clang,
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Wformat=2",
                "-Werror",
                str(SOURCE),
                "-o",
                str(binary),
            ],
            check=True,
        )
        subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    main()
