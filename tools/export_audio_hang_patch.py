#!/usr/bin/env python3
"""Preserve/replay the local audio overlay without claiming CI-series parity."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

FILES = ("bsd/dev/marble_glink.c", "bsd/dev/marble_i2c.c",
         "bsd/dev/marble_audio_bridge.c", "bsd/dev/marble_audio_boot.h")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--base", default="e721503")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base = subprocess.check_output(["git", "-C", str(args.source), "rev-parse",
                                    args.base], text=True).strip()
    patch = subprocess.check_output(["git", "-C", str(args.source), "diff",
                                     "--no-ext-diff", base, "--", *FILES])
    assert patch and b"marble_audio_boot.h" in patch
    baseline = []
    results = []
    with tempfile.TemporaryDirectory(prefix="audio-overlay-replay-") as folder:
        replay = Path(folder)
        for name in FILES:
            old = subprocess.run(["git", "-C", str(args.source), "show",
                                  base + ":" + name], capture_output=True)
            target = replay / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if old.returncode == 0:
                target.write_bytes(old.stdout)
                baseline.append("diff --git a/{0} b/{0}\nnew file mode 100644\n".format(name))
                baseline.extend(difflib.unified_diff([], old.stdout.decode().splitlines(True),
                                                    fromfile="/dev/null", tofile="b/" + name))
        subprocess.run(["git", "apply", "--check", "-p1", "-"], cwd=replay,
                       input=patch, check=True)
        subprocess.run(["git", "apply", "-p1", "-"], cwd=replay, input=patch, check=True)
        for name in FILES:
            got = (replay / name).read_bytes()
            assert got == (args.source / name).read_bytes(), name
            results.append({"file": name, "sha256": hashlib.sha256(got).hexdigest()})
    (args.out / "baseline.patch").write_text("".join(baseline))
    (args.out / "source.patch").write_bytes(patch)
    result = {"passed": True, "base": base, "files": results,
              "scope": "local dxb audio overlay; baseline.patch supplies the three pre-existing files",
              "canonical_ci_series": False,
              "source_patch_sha256": hashlib.sha256(patch).hexdigest()}
    (args.out / "source-replay.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
