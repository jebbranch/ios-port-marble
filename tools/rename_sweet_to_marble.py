#!/usr/bin/env python3
"""Rename the SWEET namespace to MARBLE across the project.

The port is for marble (Redmi Note 12 Turbo); "sweet" was a namespace that
collides with Xiaomi's own codename for the Redmi Note 10 Pro, which this
project has nothing to do with.

Two strings are deliberately kept: /usr/libexec/sweetwpa, its .conf and
org.sweet.sweetwpa.plist are files the kernel writes onto the device root at
boot and an already-installed Wi-Fi service depends on them.  They are
protected with placeholders for the whole run.

    tools/rename_sweet_to_marble.py [--apply]

Without --apply it only prints what would change.
"""
import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = {".patch", ".md", ".c", ".h", ".cpp", ".py", ".sh", ".js", ".css",
       ".html", ".yml", ".yaml", ".txt", ".json", ".plist", ".mk"}
SKIP_DIRS = {".git", "out", "logs", "images", "__pycache__", ".workbuddy",
             "verify"}  # verify/ holds archived experiment trees; rewriting them
                         # would falsify the record and bury the real diff

PROTECT = [
    ("org.sweet.sweetwpa", "\x00WPAJOB\x00"),
    ("sweetwpa", "\x00WPABIN\x00"),
    # Persisted on-disk format id in the SWEETLOG ring header.  The writer
    # spells it as a char array, so a later rename cannot change it by accident
    # and the decoder must keep accepting it.
    ("SWEETLOG", "\x00RINGID\x00"),
]


def walk():
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.name == "rename_sweet_to_marble.py":
            continue
        if p.suffix.lower() in EXT:
            yield p


def transform(text):
    for lit, mark in PROTECT:
        text = text.replace(lit, mark)
    text = text.replace("SWEET", "MARBLE").replace("Sweet", "Marble").replace("sweet", "marble")
    for lit, mark in PROTECT:
        text = text.replace(mark, lit)
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    files = list(walk())
    changed, hits = [], 0
    for f in files:
        try:
            s = f.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        if "sweet" not in s and "Sweet" not in s and "SWEET" not in s:
            continue
        out = transform(s)
        if out != s:
            n = sum(s.count(x) for x in ("sweet", "Sweet", "SWEET"))
            hits += n
            changed.append((f, n))
            if args.apply:
                f.write_text(out)

    changed.sort(key=lambda x: -x[1])
    print(f"{len(changed)} files, {hits} occurrences")
    for f, n in changed[:12]:
        print(f"  {n:5d}  {f.relative_to(ROOT)}")

    # 文件名/目录名里的 sweet
    names = [p for p in ROOT.rglob("*") if any(part in SKIP_DIRS for part in p.parts)
             is False and ("sweet" in p.name or "Sweet" in p.name or "SWEET" in p.name)]
    names = [p for p in names if not any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts)]
    print(f"\n{len(names)} paths with sweet in the name")
    for p in names[:10]:
        print("  ", p.relative_to(ROOT))

    if args.apply:
        names.sort(key=lambda p: -len(p.parts))
        for p in names:
            new = p.with_name(p.name.replace("SWEET", "MARBLE")
                              .replace("Sweet", "Marble").replace("sweet", "marble"))
            if new != p and not new.exists():
                subprocess.run(["git", "mv", str(p.relative_to(ROOT)), str(new.relative_to(ROOT))],
                               cwd=ROOT, check=False)
        print("renamed paths")


if __name__ == "__main__":
    main()
