#!/usr/bin/env python3
"""Exercise the actual audio boot resolver and guard without device access."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from test_halstream_host import function


SUPPORT = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int boot_argc;
static char **boot_argv;
static unsigned guard_runs;
static void (*g_client_recv)(void *, const uint8_t *, uint32_t);
static int PE_parse_boot_argn(const char *key, void *out, int size) {
    size_t len = strlen(key);
    for (int i = 1; i < boot_argc; i++) {
        if (!strncmp(boot_argv[i], key, len) && boot_argv[i][len] == '=') {
            uint64_t value = strtoull(boot_argv[i] + len + 1, NULL, 0);
            assert(size == 4 || size == 8);
            memcpy(out, &value, (size_t)size);
            return 1;
        }
    }
    return 0;
}
static void marble_log_sync(void) { guard_runs++; }
'''

MAIN = r'''
int main(int argc, char **argv) {
    boot_argc = argc;
    boot_argv = argv;
    int halstream = 0, s1 = 0, iova = 0, hi = 0, bridge = 0;
    uint64_t va = 0;
    marble_audio_boot_argn("marblehalstream", &halstream, sizeof(halstream));
    marble_audio_boot_argn("marbles1", &s1, sizeof(s1));
    marble_audio_boot_argn("marbleiova", &iova, sizeof(iova));
    marble_audio_boot_argn("marbleshmhi", &hi, sizeof(hi));
    marble_audio_boot_argn("marblehalbridge", &bridge, sizeof(bridge));
    marble_audio_boot_argn("marbles1va", &va, sizeof(va));
    int accepted = actual_entry();
    printf("{\"accepted\":%d,\"halstream\":%d,\"s1\":%d,\"iova\":%d,"
        "\"hi\":%d,\"bridge\":%d,\"va\":%llu,\"guard_runs\":%u}\n",
        accepted, halstream, s1, iova, hi, bridge, (unsigned long long)va, guard_runs);
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    source = (args.source / "bsd/dev/marble_glink.c").read_text()
    entry = function(source, "marble_glink_probe")
    entry = entry[entry.index("{") + 1:entry.index("\n\tif (!halstream)")]
    entry = ("static int actual_entry(void) {\n" + entry +
             "\n(void)enabled; (void)rc; return 1;\nout: return 0;\n}\n")
    code = SUPPORT + "\n" + "\n".join(function(source, name) for name in (
        "marble_bringup_profile", "marble_audio_boot_argn", "g_hal_guards")) + entry + MAIN
    cases = [
        ("profile2-complete-defaults", ["marblebringup=2", "marblebatt=0"], True),
        ("profile2-auto-reset", ["marblebringup=2", "marblebatt=0", "marblereboot=1"], True),
        ("profile2-control-only", ["marblebringup=2", "marblebatt=0", "marblehalcheck=1", "marblereboot=1"], True),
        ("old-failing-battery-enabled", ["marblebringup=2", "marblebatt=1"], False),
        ("profile2-explicit-disable", ["marblebringup=2", "marblehalstream=0"], False),
        ("explicit-incomplete-hal", ["marblehalstream=1"], False),
        ("legacy-profile1", ["marblebringup=1"], True),
        ("normal-boot", [], True),
        ("unknown-profile", ["marblebringup=3"], False),
    ]
    for key, value in (
        ("marbles1", "0"), ("marbleiova", "0"), ("marbleshmhi", "0"),
        ("marbles1ap", "1"), ("marbles1va", "0x11ffe8000"),
        ("marbletdmvendor", "0"), ("marblehalbridge", "0"),
        ("marbledescsep", "0"), ("marblepcm", "0"),
        ("marblei2c", "1"), ("marbleamp", "1"), ("marble-audio", "3"),
        ("marbles1off", "1"), ("marbles1empty", "1"),
        ("marblereboot", "2"), ("marblehalcheck", "2"),
    ):
        cases.append(("reject-" + key, ["marblebringup=2", key + "=" + value], False))
    cases.append(("control-only-rejects-listen",
                  ["marblebringup=2", "marblehalcheck=1", "marblelisten=1"], False))
    results = []
    with tempfile.TemporaryDirectory(prefix="audio-config-host-") as folder:
        binary = Path(folder) / "config"
        compiler = ["clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror"]
        subprocess.run(compiler + ["-fsyntax-only", "-x", "c", "-"], input=code,
                       text=True, check=True)
        subprocess.run(compiler + ["-fsanitize=address,undefined", "-x", "c", "-",
                                  "-o", str(binary)], input=code, text=True, check=True)
        for name, flags, accepted in cases:
            run = subprocess.run([str(binary), *flags], capture_output=True,
                                 text=True, check=True)
            value = json.loads(run.stdout.splitlines()[-1])
            assert bool(value["accepted"]) == accepted, (name, value, run.stdout)
            if name.startswith("profile2-") and accepted:
                assert all(value[k] == 1 for k in ("halstream", "s1", "iova", "hi", "bridge"))
                assert value["va"] == 0x1ffe8000 and value["guard_runs"] == 1
            results.append({"name": name, **value})
    result = {"passed": True, "cases": len(results), "device_access": False,
              "compiler": compiler, "results": results}
    text = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
