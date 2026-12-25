#!/usr/bin/env python3
import argparse, subprocess, tempfile
from pathlib import Path

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--source',type=Path,required=True); a=ap.parse_args()
    dev=a.source/'bsd/dev'; h=Path(__file__).with_name('tests')/'marble_modem_active_host.c'
    with tempfile.TemporaryDirectory(prefix='marble-active-') as t:
        obj=Path(t)/'active.o'; exe=Path(t)/'active-test'
        cc=['clang','-std=c11','-Wall','-Wextra','-Wformat=2','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',str(dev)]
        subprocess.run(cc+['-c',str(dev/'marble_modem_active.c'),'-o',str(obj)],check=True)
        subprocess.run(cc+[str(obj),str(dev/'marble_qcom_ipc.c'),str(h),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
    print('PASS: active SMP2P host harness')
if __name__=='__main__': main()
