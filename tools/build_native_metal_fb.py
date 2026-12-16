#!/usr/bin/env python3
"""Package a pinned framebuffer kernel with E's userspace and a fresh prelink."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_native_metal import (ROOT, RAW_KERNELS, KERNELS, FAST_KERNELS, MUX_KERNELS, FB_ARGS_SHA256,
                                 M1_ARGS_SHA256, M1_KERNELS, LD1_KERNELS, REBOOT_90M_KERNELS, boot_header, check_fb_markers, sha)

FLAGS = ('marblebatt=0 marbleglink=0 marbleprelink=1 marblegpu=2 marblegpudelay=2000 '
         'marblemetal=1 sweetwpa=0 marbleaudioinstall=0 marblebringup=0 marblelisten=0 '
         'marblebufs=30 marbleamp=0 marblei2c=0 marbleadspdelay=90000 marblefb_hz={fb_hz}')


def boot_flags(version, hz, sample):
    flags = FLAGS.format(fb_hz=hz).split()
    if version in MUX_KERNELS:
        flags.append('marbleusb=3')
    if version in REBOOT_90M_KERNELS:
        # marble_bringup_profile() defaults to 0. Keep explicit quiet audio limits.
        flags.remove('marblebringup=0')
        flags[flags.index('marbleadspdelay=90000')] = 'marbleadspdelay=5400000'
    if version in M1_KERNELS:
        # Keep the reference values in FLAGS. mkimage elides exact matches only.
        flags.insert(0, 'marblecfg=m1')
        flags.append('marblesample=' + sample)
    if version in LD1_KERNELS:
        flags.append('marblelddiag=1')
    return flags


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw_kernel', type=Path)
    ap.add_argument('label')
    ap.add_argument('--kernel', choices=RAW_KERNELS, default='0371')
    ap.add_argument('--reboot-90m', action='store_true', help='reset after the 90-minute ADSP delay')
    ap.add_argument('--sample', choices=M1_ARGS_SHA256, default='-', help='m1 process sampler target')
    ap.add_argument('--fb-hz', type=int, choices=FB_ARGS_SHA256, default=30)
    args = ap.parse_args()
    if not __debug__ or not re.fullmatch(r'[a-z0-9-]+', args.label):
        ap.error('requires assertions and a simple output label')
    if args.fb_hz == 120 and args.kernel not in FAST_KERNELS:
        ap.error('120 Hz requires the 8333 us framebuffer timer')
    if args.kernel in MUX_KERNELS and args.fb_hz != 120:
        ap.error('USB mux tests keep the 120 Hz baseline')
    if args.reboot_90m != (args.kernel in REBOOT_90M_KERNELS):
        ap.error('--reboot-90m is required only for ' + ', '.join(sorted(REBOOT_90M_KERNELS)))
    if args.sample != '-' and args.kernel not in M1_KERNELS:
        ap.error('--sample requires an m1 kernel')
    out = ROOT / 'out' / args.label
    dest = ROOT / 'images' / (args.label + '.img')
    if dest.exists() or out.exists():
        ap.error('choose an unused label, previous outputs are retained')
    raw = args.raw_kernel.read_bytes()
    cntp = bytes.fromhex('28e21bd5')
    assert sha(raw) == RAW_KERNELS[args.kernel] and raw.count(cntp) == 1
    kernel = raw.replace(cntp, bytes.fromhex('1f2003d5'))
    assert sha(kernel) == KERNELS[args.kernel] and cntp not in kernel
    check_fb_markers(kernel, args.kernel)
    closure = json.loads((ROOT / 'verify/audio-hang-repair-20261212/check2-manifest.json').read_text())['closure_ids']
    out.mkdir()
    kernel_path = out / 'kernel.adsp'
    kernel_path.write_bytes(kernel)
    prelink = out / 'prelink'
    env = os.environ.copy()
    for key in ('WIFI_FW_DIR', 'RINGTONE_FILE', 'MUSIC_FILE', 'MARBLEIOLOG', 'QUIET'):
        env.pop(key, None)
    env.update(KERNEL=str(kernel_path), CPUS='8', KEEPALIVE='0' if args.reboot_90m else '1', PRELINK_DIR=str(prelink),
               GPU_FW=str(ROOT.parent / 'gpu-fw/gmu_gen70000.bin'),
               D22AP_ADT=str(ROOT.parent / 'xnu/research/ipsw-x/d22ap.adt'),
               ADSP_FW_DIR=str(ROOT.parent / 'adsp-fw'))

    def run(cmd, log):
        with (out / log).open('x') as f:
            subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, env=env, check=True)

    run([sys.executable, '-I', 'tools/prelink_build.py', ROOT.parent / 'iphone-x-recon/artifacts/kernelcache-20H392.macho',
         kernel_path, '--closure-of', ','.join(closure), '--out-dir', prelink], 'prelink.log')
    flags = boot_flags(args.kernel, args.fb_hz, args.sample)
    run(['bash', 'scripts/mkimage.sh', *flags], 'image.log')
    image = (ROOT / 'images/shim-iosroot-adsp.img').read_bytes()
    _, cmdline = boot_header(image)
    assert 'cmdline: ' + cmdline + '\n' in (out / 'image.log').read_text()
    stamp = re.search(r' marbletime=([1-9][0-9]{9})$', cmdline).group(1)
    manifest = dict(raw_kernel_sha256=sha(raw), kernel_sha256=sha(kernel), cntp_offset=raw.index(cntp),
                    image_sha256=sha(image), marbletime=stamp, cmdline=cmdline, closure_ids=closure,
                    prelink_sha256={n: sha((prelink / n).read_bytes()) for n in
                                    ('prelink.bin', 'prelink.rel', 'prelink.plist')})
    (out / 'verification.json').write_text(json.dumps(manifest, indent=2) + '\n')
    staged = out / (args.label + '.img')
    with staged.open('xb') as f:
        f.write(image)
    run([sys.executable, '-I', 'tools/verify_native_metal.py', staged, stamp, '--kernel', args.kernel,
         '--base', out, *([] if args.reboot_90m else ['--keepalive']), '--fb-hz', str(args.fb_hz),
         '--sample', args.sample], 'verified.json')
    os.link(staged, dest)
    staged.unlink()
    print((out / 'verified.json').read_text())


if __name__ == '__main__':
    main()
