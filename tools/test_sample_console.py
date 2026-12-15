#!/usr/bin/env python3
"""Reproduce 0380's long-line loss with this tree's console formatter."""
import argparse
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    console = parser.parse_args().source / 'osfmk/console'
    header = (console / 'serial_protos.h').read_text()
    serial = (console / 'serial_general.c').read_text()
    code = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
static int serialmode = 3;
static char received[512];
static int used;
static void console_write(char *s, int n) {
    assert(n > 0 && used + n < (int)sizeof(received));
    memcpy(received + used, s, n);
    used += n;
}
'''
    code += next(line for line in header.splitlines() if line.startswith('#define SERIALMODE_SYNCDRAIN ')) + '\n'
    code += header[header.index('#define SERIAL_CONS_BUF_SIZE'):header.index('extern int console_printbuf_drain_initialized')]
    start = serial.index('void\nconsole_printbuf_state_init(')
    end = serial.index('\n}', serial.index('void\nconsole_printbuf_clear(')) + 2
    code += serial[start:end] + r'''
int main(void) {
    char line[400];
    struct console_printbuf_state pb;
    int n = snprintf(line, sizeof(line), "SMP lockdownd t0 pc 0x%llx lr 0x%llx sp 0x%llx bt",
                     0x181234560ULL, 0x100022094ULL, 0x16aae4ba0ULL);
    for (int i = 0; i < 16; ++i)
        n += snprintf(line+n, sizeof(line)-n, " 0x%llx", 0x10000ddf4ULL + 4*i);
    assert(n+1 < (int)sizeof(line));
    line[n++] = '\n';
    for (int sync = 0; sync <= 1; ++sync) {
        used = 0;
        if (sync) serialmode |= SERIALMODE_SYNCDRAIN;
        console_printbuf_state_init(&pb, 1, 1);
        for (int i = 0; i < n; ++i) console_printbuf_putc(line[i], &pb);
        console_printbuf_clear(&pb);
        printf("serial=%d formatted=%d written=%d newline=%d\n", serialmode, n, used, received[used-1]=='\n');
        assert(used == (sync ? n : 255) && (received[used-1]=='\n') == sync);
        assert(!memcmp(line, received, used));
    }
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'console'
        cmd = ['clang', '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-std=gnu11', '-x', 'c', '-']
        subprocess.run([*cmd, '-fsyntax-only'], input=code, text=True, check=True)
        subprocess.run([*cmd, '-fsanitize=address,undefined', '-o', exe], input=code, text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    main()
