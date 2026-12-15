#!/usr/bin/env python3
"""Compile the patched PE parser and UFS witness on the host. No device I/O."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

STUB = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#undef __x86_64__
typedef int boolean_t;
#define TRUE 1
#define FALSE 0
static char *line;
static char *PE_boot_args(void) { return line; }
static char ring[240];
static void marble_log_append(const char *s, int n) {
    assert(n > 0 && n < (int)sizeof(ring) && s[n-1] == '\n');
    memcpy(ring, s, n);
    ring[n] = '\0';
}
typedef int thread_t;
#define MARBLE_LOG_BLOCKS 1024
#define MARBLE_LOG_SECS 10
#define KERN_SUCCESS 0
static struct { int writable, nblocks; } su = {1, 4096};
static uint32_t marble_log_secs = MARBLE_LOG_SECS;
static void marble_log_thread(void) {}
static int kernel_thread_start(void (*fn)(void), void *arg, thread_t *thread) {
    assert(fn == marble_log_thread && !arg); *thread = 1; return 0;
}
static void thread_deallocate(thread_t thread) { assert(thread == 1); }
'''

CHECKS = r'''
static void expect(const char *name, int wanted) {
    int v = -5;
    int64_t wide = -5;
    char text[16], expected[16];
    assert(PE_parse_boot_argn(name, NULL, 0));
    assert(PE_parse_boot_argn(name, &v, sizeof(v)) && v == wanted);
    assert(PE_parse_boot_argn(name, &wide, sizeof(wide)) && wide == wanted);
    snprintf(expected, sizeof(expected), "%d", wanted);
    assert(PE_parse_boot_arg_str(name, text, sizeof(text)) && !strcmp(text, expected));
}
static void absent(const char *name) {
    int v = 23;
    char text[] = "unchanged";
    assert(!PE_parse_boot_argn(name, NULL, 0));
    assert(!PE_parse_boot_argn(name, &v, sizeof(v)) && v == 23);
    assert(!PE_parse_boot_arg_str(name, text, sizeof(text)) && !strcmp(text, "unchanged"));
}
int main(int argc, char **argv) {
    char *invalid[] = {"", "marblecfg", "marblecfg=", "marblecfg=m10", "marblecfg=m2",
        "marblecfg=1", "notmarblecfg=m1", "other=marblecfg=m1", "marblecfg=m1extra"};
    for (size_t i = 0; i < sizeof(invalid)/sizeof(invalid[0]); ++i) {
        line = invalid[i]; absent("marble_touch"); absent("marblebatt");
    }
    line = "marblebatt=1 marbleglink=1";
    expect("marblebatt", 1); expect("marbleglink", 1); absent("marblei2c");
    marble_log_start(); assert(!ring[0]);
    line = "marblecfg=m1";
    absent("marble"); absent("marbletouchx"); absent("marblegpu"); absent("marbleusb");
    absent("marbleamp"); absent("marblebufs"); absent("marblesample"); absent("rd");
#ifdef ARM64_BOARD_CONFIG_MARBLE
    expect("marbletouch", 0); expect("marble_touch", 1); expect("marblefb_noconsole", 1);
    expect("marblebatt", 0); expect("marbleglink", 0); expect("marblei2c", 0);
    expect("ufslogsecs", 1); expect("sweetwpa", 0);
    line = "marbletouch=1 marblebatt=1\tmarblecfg=m1 marbletime=1797304270 marble_touch=0 ufslogsecs=3";
    expect("marbletouch", 1); expect("marble_touch", 0); expect("marblebatt", 1); expect("ufslogsecs", 3);
    marble_log_start();
    assert(marble_log_secs == 3 && !strcmp(ring, "MARBLE CFG1: marbletime=1797304270 cfg=m1 touch=1/0 noconsole=1 batt=1 glink=0 i2c=0 logsecs=3 wpa=0\n"));
    line = "marblecfg=m1 marbleglink=1 marblei2c=1 sweetwpa=2 marblefb_noconsole=0";
    expect("marbleglink", 1); expect("marblei2c", 1); expect("sweetwpa", 2); expect("marblefb_noconsole", 0);
    for (int i = 1; i < argc; ++i) {
        line = argv[i]; ring[0] = 0;
        marble_log_start();
        char target[128] = {0};
        assert(PE_parse_boot_argn("marblesample", target, sizeof(target)));
        assert(!strcmp(target, strstr(line, " marblesample=lockdownd ") ? "lockdownd" : "-"));
        expect("marbletouch", 0); expect("marble_touch", 1); expect("marblefb_noconsole", 1);
        expect("marblebatt", 0); expect("marbleglink", 0); expect("marblei2c", 0);
        expect("ufslogsecs", 1); expect("sweetwpa", 0);
        expect("marbleusb", 3); expect("marbleamp", 0); expect("marblebufs", 30);
        assert(marble_log_secs == 1);
        if (strstr(line, "marblecfg=m1")) {
            assert(strstr(ring, " cfg=m1 touch=0/1 noconsole=1 batt=0 glink=0 i2c=0 logsecs=1 wpa=0\n"));
            assert(strstr(line, " marbletime=") && strstr(ring, strstr(line, " marbletime=")));
            fputs(ring, stdout);
        } else { assert(!ring[0]); }
    }
#else
    (void)argc; (void)argv;
    absent("marbletouch"); absent("ufslogsecs"); absent("sweetwpa");
#endif
    return 0;
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, required=True, help='XNU tree after applying 0380')
    ap.add_argument('--image', type=Path, action='append', default=[], help='also parse a 0379/0380 image')
    args = ap.parse_args()
    pe = (args.source / 'pexpert/gen/bootargs.c').read_text()
    ufs = (args.source / 'bsd/dev/marble_ufs.c').read_text()
    code = (STUB + pe[pe.index('typedef boolean_t (*argsep_func_t)'):pe.index('boolean_t\nPE_imgsrc_mount_supported')]
            + pe[pe.index('boolean_t\nget_range_bounds('):]
            + ufs[ufs.index('static void\nmarble_log_config('):ufs.index('/* Root device for rd=ufsroot0')]
            + CHECKS)
    lines = []
    if args.image:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from verify_native_metal import boot_header
        lines = [boot_header(path.read_bytes())[1] for path in args.image]
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'profile'
        for define in ([], ['-DARM64_BOARD_CONFIG_MARBLE']):
            cc = ['clang', '-std=c11', '-Wall', '-Wextra', '-Wformat=2', '-Werror', *define, '-x', 'c', '-']
            subprocess.run([*cc, '-fsyntax-only'], input=code, text=True, check=True)
            subprocess.run([*cc, '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-o', exe],
                           input=code, text=True, check=True)
            subprocess.run([exe, *lines], check=True)
    print('PASS: PE defaults, overrides, board isolation, CFG1, ASan/UBSan, image count', len(lines))


if __name__ == '__main__':
    main()
