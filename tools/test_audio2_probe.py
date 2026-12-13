#!/usr/bin/env python3
"""Replay the changed XNU files and host-test the actual IOAudio2 probe methods."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / 'xnu/patches'
AUDIO = Path('iokit/Kernel/arm/hid/MarbleAudioProbe.cpp')
GLINK = Path('bsd/dev/marble_glink.c')
IOUC = Path('iokit/Kernel/IOUserClient.cpp')


def replay(src, temp):
    for path in (GLINK, IOUC):
        file = temp / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(subprocess.check_output(['git', '-C', src, 'show', '44dae34:' + str(path)]))
    for patch in sorted(PATCHES.glob('*.patch')):
        # The dxb tree has local GLINK overlays. Rebuild the probe from its
        # first patch and apply the new diagnostics to the built dxb baseline.
        if patch.name < '0368' and ('+++ b/' + str(AUDIO)).encode() not in patch.read_bytes():
            continue
        if not any(('+++ b/' + str(p)).encode() in patch.read_bytes() for p in (GLINK, IOUC, AUDIO)):
            continue
        args = ['git', 'apply', '-p1', *['--include=' + str(p) for p in (GLINK, IOUC, AUDIO)]]
        subprocess.run([*args, '--check', patch], cwd=temp, check=True)
        subprocess.run([*args, patch], cwd=temp, check=True)
        print('replay', patch.name, patch.read_bytes().count(b'\n@@ '), 'hunks')
    for path in (GLINK, IOUC, AUDIO):
        subprocess.run(['diff', '-q', src / path, temp / path], check=True)


def check(temp, name, program, compiler='clang++'):
    path = temp / name
    args = [compiler, '-std=c++17' if compiler.endswith('++') else '-std=c11',
            '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-x', 'c++' if compiler.endswith('++') else 'c', '-']
    subprocess.run([*args, '-fsyntax-only'], input=program, text=True, check=True)
    subprocess.run([*args, '-fsanitize=address,undefined', '-o', path], input=program, text=True, check=True)
    subprocess.run([path], check=True)


def reset_test(temp):
    source = (temp / GLINK).read_text()
    start = source.index('\t(void)PE_parse_boot_argn("marbleglink"', source.index('\nmarble_glink_probe(void)'))
    stop = source.index('\tprintf("MARBLE GLINK: ===== minimal', start)
    check(temp, 'isolation', r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
static int glink, audio2, rb;
static int PE_parse_boot_argn(const char *key, int *out, int length) {
    assert(length == sizeof(*out));
    if (!strcmp(key, "marbleglink")) *out = glink;
    else if (!strcmp(key, "marbleaudioprobe")) *out = audio2;
    else if (!strcmp(key, "marblereboot")) *out = rb;
    else assert(0);
    return 1;
}
static int result;
static void run(void) {
    int enabled = 0;
''' + source[start:stop] + r'''
    result = 1; return;
out: result = 2;
}
int main(void) {
    for (glink=0;glink<=1;glink++) for (audio2=0;audio2<=2;audio2++) for (rb=0;rb<=2;rb++) {
        result = 0; run();
        assert(result == (glink ? 1 : (audio2==1 && rb==1 ? 2 : 0)));
    }
    puts("PASS: 18 isolation combinations");
}
''', 'clang')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='marble-audio2-') as dirname:
        temp = Path(dirname)
        replay(args.source.resolve(), temp)
        reset_test(temp)


if __name__ == '__main__':
    main()
