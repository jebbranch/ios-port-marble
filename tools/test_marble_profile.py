#!/usr/bin/env python3
"""Compile the patched PE parser and UFS witness on the host. No device I/O."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from marble_profile import (
    CFG1, FIXED_PROFILE, FIXED_PROFILE_MARKER, M1, compose, key,
    normalize_fixed_args,
)

STUB = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#undef __x86_64__
typedef int boolean_t;
#define TRUE 1
#define FALSE 0
static char *line;
static char *PE_boot_args(void) { return line; }
static char ring[240];
static unsigned fixed_seen;
static void marble_log_append(const char *s, int n) {
    assert(n > 0 && n < (int)sizeof(ring) && s[n-1] == '\n');
    if (strstr(s, "MARBLE FIXED1: profile=m1-fixed")) fixed_seen++;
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
/* 0404 PAS-init probe is opt-in and must stay hardware-free in this host
 * harness.  The integrated UFS witness still calls the symbol so compile and
 * link coverage sees the same call graph as the kernel build. */
static void marble_modem_pas_probe(void) {}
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
    if (!PE_parse_boot_argn(name, NULL, 0)) {
        fprintf(stderr, "fixed/profile numeric name not found: %s\n", name);
        abort();
    }
    if (!PE_parse_boot_argn(name, &v, sizeof(v)) || v != wanted) {
        fprintf(stderr, "profile numeric mismatch: %s wanted=%d got=%d line=%s\n",
            name, wanted, v, line);
        abort();
    }
    assert(PE_parse_boot_argn(name, &wide, sizeof(wide)) && wide == wanted);
    snprintf(expected, sizeof(expected), "%d", wanted);
    if (!PE_parse_boot_arg_str(name, text, sizeof(text)) || strcmp(text, expected)) {
        fprintf(stderr, "fixed/profile text mismatch: %s wanted=%s got=%s\n",
            name, expected, text);
        abort();
    }
}
#ifdef ARM64_BOARD_CONFIG_MARBLE
static void expect_text(const char *name, const char *wanted) {
    char text[96];
    assert(PE_parse_boot_arg_str(name, text, sizeof(text)));
    assert(!strcmp(text, wanted));
}
#endif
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
    marble_log_start();
#ifdef ARM64_BOARD_CONFIG_MARBLE
    assert(fixed_seen == 1);
#else
    assert(!ring[0]);
#endif
    line = "marblecfg=m1";
    absent("marble"); absent("marbletouchx"); absent("marblegpu"); absent("marbleusb");
    absent("marbleamp"); absent("marblebufs"); absent("marblesample");
#ifdef ARM64_BOARD_CONFIG_MARBLE
    /*
     * The fixed profile must be available without a cmdline and must win over
     * conflicting cmdline values.  cpus=8 is a kernel constant; the remaining
     * values are the selected compile-time profile.
     */
    line = "";
    expect("serial", 3); expect("cpus", 8);
    expect("wdt", -1);
    expect("ufsroot_blocks", 5243387); expect("ufsrw", 1); expect("rootrw", 1);
    expect("marbleaudioinstall", 1); expect("marblewififw", 3);
    expect("marblewifimhi", 30); expect("marblewifidrv", 4);
    expect_text("gicrstride", "0x40000");
    expect_text("ufsroot_lba", "0x3603600");
    expect_text("rd", "ufsroot0"); expect_text("ufsroot", "userdata");
    line = "serial=1 cpus=1 gicrstride=0x20000 wdt=0 rd=md0 "
        "ufsroot=other ufsroot_lba=1 ufsroot_blocks=2 ufsrw=0 rootrw=0 "
        "marbleaudioinstall=0 marblewififw=0 marblewifimhi=1 marblewifidrv=7";
    expect("serial", 3); expect("cpus", 8);
    expect("wdt", -1);
    expect("ufsroot_blocks", 5243387); expect("ufsrw", 1); expect("rootrw", 1);
    expect("marbleaudioinstall", 1); expect("marblewififw", 3);
    expect("marblewifimhi", 30); expect("marblewifidrv", 4);
    expect_text("gicrstride", "0x40000");
    expect_text("ufsroot_lba", "0x3603600");
    expect_text("rd", "ufsroot0"); expect_text("ufsroot", "userdata");
    absent("cpumask");
    line = "marblecfg=m1";
    expect("marbletouch", 0); expect("marble_touch", 1); expect("marblefb_noconsole", 1);
    expect("marblebatt", 1); expect("marbleglink", 0); expect("marblei2c", 0);
    expect("ufslogsecs", 1); expect("sweetwpa", 0);
    line = "marbletouch=1 marblebatt=1\tmarblecfg=m1 marbletime=1797304270 marble_touch=0 ufslogsecs=3";
    expect("marbletouch", 1); expect("marble_touch", 0); expect("marblebatt", 1); expect("ufslogsecs", 3);
    marble_log_start();
    if (!(marble_log_secs == 3 && fixed_seen >= 2 &&
        strstr(ring, "MARBLE CFG1: marbletime=1797304270 cfg=m1 touch=1/0 noconsole=1 batt=1 glink=0 i2c=0 logsecs=3 wpa=0\n"))) {
        fprintf(stderr, "profile ring mismatch: secs=%u ring=%s\n", marble_log_secs, ring);
        abort();
    }
    line = "marblecfg=m1 marbleglink=1 marblei2c=1 sweetwpa=2 marblefb_noconsole=0";
    expect("marbleglink", 1); expect("marblei2c", 1); expect("sweetwpa", 2); expect("marblefb_noconsole", 0);
    for (int i = 1; i < argc; ++i) {
        line = argv[i]; ring[0] = 0;
        marble_log_start();
        char target[128] = {0};
        assert(PE_parse_boot_argn("marblesample", target, sizeof(target)));
        assert(!strcmp(target, strstr(line, " marblesample=lockdownd ") ? "lockdownd" : "-"));
        expect("marbletouch", 0); expect("marble_touch", 1); expect("marblefb_noconsole", 1);
        expect("marblebatt", 1); expect("marbleglink", 0); expect("marblei2c", 0);
        expect("ufslogsecs", 1); expect("sweetwpa", 0);
        expect("marbleusb", 3); expect("marbleamp", 0); expect("marblebufs", 30);
        assert(marble_log_secs == 1);
        if (strstr(line, "marblecfg=m1")) {
            assert(strstr(ring, " cfg=m1 touch=0/1 noconsole=1 batt=1 glink=0 i2c=0 logsecs=1 wpa=0\n"));
            assert(strstr(line, " marbletime=") && strstr(ring, strstr(line, " marbletime=")));
            fputs(ring, stdout);
        } else { assert(fixed_seen > 2); }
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
    ap.add_argument('--source', type=Path, required=True, help='XNU tree after applying 0398')
    ap.add_argument('--image', type=Path, action='append', default=[], help='also parse a 0379/0380 image')
    args = ap.parse_args()
    profile = (args.source / 'pexpert/pexpert/arm64/marble_fixed_profile.h').read_text()
    pe = (args.source / 'pexpert/gen/bootargs.c').read_text()
    ufs = (args.source / 'bsd/dev/marble_ufs.c').read_text()
    codecs = [name for name in (
        'marble_mdt', 'marble_qcom_ipc', 'QcomGlink', 'QcomQrtr', 'QcomRmtfs'
    ) if (
        f'{name}_witness(' in ufs or
        f'qcom_{name[4:].lower()}_witness(' in ufs
    )]
    declarations = ''.join(
        f'#include "{name}.h"\n' for name in codecs
    )
    code = (STUB + declarations + profile
            + pe[pe.index('typedef boolean_t (*argsep_func_t)'):pe.index('boolean_t\nPE_imgsrc_mount_supported')]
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
            cc = ['clang', '-std=c11', '-Wall', '-Wextra', '-Wformat=2', '-Werror',
                  *define, '-I', str(args.source / 'bsd/dev'),
                  *[str(args.source / f'bsd/dev/{name}.c') for name in codecs],
                  '-x', 'c', '-']
            subprocess.run([*cc, '-fsyntax-only'], input=code, text=True, check=True)
            subprocess.run([*cc, '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-o', exe],
                           input=code, text=True, check=True)
            subprocess.run([exe, *lines], check=True)
    fake_kernel = (
        b'marblecfg\0' + M1.encode('ascii') + b'\0' + CFG1 + b'\n\0'
        + FIXED_PROFILE_MARKER.encode('ascii')
    )
    legacy_base = (
        'debug=0xc serial=3 cpus=8 keepsyms=1 -noprogress rd=ufsroot0 '
        'ufsroot=userdata ufsroot_lba=0x3603600 ufsroot_blocks=5243387 '
        'ufsrw=1 rootrw=1 wdt=-1 marbleusb=2 marblesample=- '
        'cs_enforcement_disable=1 unentitled_ios_sim_launch=1 marbletouch=0 '
        'marble_touch=1 marblefb_noconsole=1 marbleiolog=- marbleadsp=1 '
        'gicrstride=0x40000 marblecfg=m1 marbleglink=1 marblei2c=1'
    )
    profile_args = [
        'marblecfg=m1', 'marblebufs=30', 'marbleprelink=1', 'marblegpu=2',
        'marblegpudelay=20000', 'marblemetal=1', 'marblefb_hz=30',
        'marble-audio=1', 'marbleaudioinstall=1', 'marblewifi=3',
        'marblewififw=3', 'marblewifimhi=30', 'marblewifidrv=4',
        'marblewifinet=1', 'marblewifitouch=1', 'sweetwpa=1',
        'marbleadspdelay=3000',
    ]
    compact = compose(legacy_base, profile_args, fake_kernel,
                      {'CPUS': '8', 'KEEPALIVE': '0', 'QUIET': '0'})
    fixed_keys = set(FIXED_PROFILE)
    assert not ({key(word) for word in compact.split()} & fixed_keys)
    assert len(compact.encode('ascii')) < 590
    for fixed_key, fixed_value in FIXED_PROFILE.items():
        try:
            compose('debug=0xc', [f'{fixed_key}=conflict'], fake_kernel, {})
        except ValueError:
            pass
        else:
            raise AssertionError(f'accepted mutable {fixed_key} override')
        assert fixed_key not in {key(word) for word in compose(
            'debug=0xc', [f'{fixed_key}={fixed_value}'], fake_kernel, {}).split()}
    try:
        compose('debug=0xc', [], fake_kernel, {'CPUS': '4'})
    except ValueError:
        pass
    else:
        raise AssertionError('accepted CPUS=4 without a kernel rebuild')
    legacy_kernel = b'old-kernel-no-fixed-profile'
    legacy_cmdline = 'debug=0xc cpus=4 serial=3 ufsroot=userdata'
    assert normalize_fixed_args(legacy_cmdline, legacy_kernel) == legacy_cmdline
    legacy_composed = compose(
        legacy_cmdline.replace('cpus=4', 'cpus=8'), [], legacy_kernel,
        {'CPUS': '4', 'KEEPALIVE': '0', 'QUIET': '0'})
    assert {'cpus=4', 'serial=3', 'ufsroot=userdata'} <= set(legacy_composed.split())
    assert 'cpus=8' not in legacy_composed.split()
    fixed_wire = (
        'debug=0xc serial=3 cpus=8 gicrstride=0x40000 wdt=-1 rd=ufsroot0 '
        'ufsroot=userdata ufsroot_lba=0x3603600 ufsroot_blocks=5243387 '
        'ufsrw=1 rootrw=1 marbleaudioinstall=1 marblewififw=3 '
        'marblewifimhi=30 marblewifidrv=4'
    )
    assert normalize_fixed_args(fixed_wire, fake_kernel) == 'debug=0xc'
    try:
        normalize_fixed_args(fixed_wire.replace('cpus=8', 'cpus=4'), fake_kernel)
    except ValueError:
        pass
    else:
        raise AssertionError('payload packer accepted a conflicting fixed profile value')
    print('PASS: PE defaults, fixed profile, board isolation, CFG1, ASan/UBSan, image count', len(lines))
    print('PASS: compile-time args removed from cmdline; fixed overrides require a kernel rebuild')


if __name__ == '__main__':
    main()
