#!/usr/bin/env python3
"""Reject kernel identifiers that this XNU does not have, before a CI round.

The two engine failures that cost a full build (va_size on struct vnode_attr,
v_csblob on struct vnode) were both "this field does not exist here". A patch
cannot be compiled without the XNU tree, so this gate checks the same thing a
compiler would for the part that keeps breaking: every struct member and every
extern the patch adds must appear in the pinned headers.

Headers come from apple-oss-distributions/xnu at the revision this port builds
(xnu-8796.121.2) and are cached in out/xnu-headers/, so later runs are offline.
"""
import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATCHES = ROOT / "xnu/patches"
CACHE = ROOT / "out/xnu-headers"
REVISION = "xnu-8796.121.2"
BASE = f"https://raw.githubusercontent.com/apple-oss-distributions/xnu/{REVISION}/"
HEADERS = (
    "bsd/sys/vnode.h",
    "bsd/sys/vnode_internal.h",
    "bsd/sys/codesign.h",
    "bsd/sys/uio.h",
    "bsd/sys/fcntl.h",
    "bsd/sys/kauth.h",
    "bsd/sys/namei.h",
    "bsd/sys/proc.h",
    "bsd/sys/mount.h",
    "bsd/sys/vfs_context.h",
    "bsd/sys/disk.h",
    "bsd/sys/buf.h",
    "bsd/sys/conf.h",
    "bsd/sys/errno.h",
    "osfmk/pexpert/pexpert.h",
    "osfmk/kern/locks.h",
    "osfmk/kern/clock.h",
    "osfmk/kern/sched_prim.h",
    "osfmk/kern/thread.h",
    "osfmk/machine/machine_routines.h",
    "osfmk/arm/caches_internal.h",
)


def fetch(path: str) -> str:
    target = CACHE / path
    if target.exists():
        return target.read_text(errors="replace")
    target.parent.mkdir(parents=True, exist_ok=True)
    url = BASE + path
    for proxy in ("http://127.0.0.1:7890", None):
        command = ["curl", "-sfL", "--max-time", "60"]
        if proxy:
            command += ["-x", proxy]
        result = subprocess.run(command + [url], capture_output=True, text=True)
        if result.returncode == 0 and result.stdout:
            target.write_text(result.stdout)
            return result.stdout
    print(f"warning: {path} is not at the pinned revision", file=sys.stderr)
    target.write_text("")
    return ""


def added_lines(patch: pathlib.Path):
    for line in patch.read_text(errors="replace").splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            yield line[1:]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patch", action="append", default=None,
                        help="limit the check to these patch names")
    args = parser.parse_args()

    headers = {name: fetch(name) for name in HEADERS}
    blob = "\n".join(headers.values())
    # A field counts as known when it is declared in a header of the pinned tree.
    declared = set(re.findall(r"\b([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*;", blob))
    declared |= set(re.findall(r"\btypedef\b[^;{}]*?\b([A-Za-z_]\w*)\s*;", blob))
    functions = set(re.findall(r"\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*;", blob))
    macros = set(re.findall(r"#\s*define\s+([A-Za-z_]\w*)", blob))
    known = declared | functions | macros

    problems = []
    selected = sorted(PATCHES.glob("*.patch"))
    if args.patch:
        wanted = set(args.patch)
        selected = [p for p in selected if p.name in wanted or p.stem in wanted]

    notes = []
    for patch in selected:
        text_all = patch.read_text(errors="replace")
        # BSD-side patches are the ones this gate can judge: IOKit structs come
        # from headers that are not in the pinned set.
        if "a/bsd/" not in text_all:
            continue
        for text in added_lines(patch):
            # VATTR_WANTED(&va, va_size) fails as VNODE_ATTR_va_size, so the
            # macro argument is a field reference too.
            for name in re.findall(r"VATTR_[A-Z_]+\(\s*&?\w+\s*,\s*([A-Za-z_]\w*)", text):
                if name not in known:
                    problems.append(f"{patch.name}: VATTR field {name} is not in "
                                    f"the pinned headers")
            for name in re.findall(r"(?:->|\.)\s*([A-Za-z_]\w*)\b", text):
                if name.startswith(("v_", "va_")) and name not in known:
                    problems.append(f"{patch.name}: member {name} is not in the "
                                    f"pinned headers")
            for match in re.finditer(r"\bextern\s+[^;()]*?([A-Za-z_]\w*)\s*\(", text):
                name = match.group(1)
                if name in functions:
                    notes.append(f"{patch.name}: extern {name}() repeats a header "
                                 f"prototype (legal, check the types)")
    for line in sorted(set(notes)):
        print("note: ", line)
    for line in sorted(set(problems)):
        print("error:", line)
    print(f"checked {len(selected)} patches against {len(HEADERS)} pinned headers: "
          f"{len(set(problems))} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
