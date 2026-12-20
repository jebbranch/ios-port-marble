# 0396 read-only PAS query image · local build and preflight

Date: 2026-12-21 (Asia/Taipei). Target remains XNU 8796.141.3 / iOS 16.7.16.
The build/static-preflight record below predates device startup. Subsequent
read-only device preflight is recorded in `boot-criteria.md` and
`preflight-launch.json`; launch/runtime results belong in `result.md`.
No CI push or firmware start is part of this diagnostic.

## Source and host gates

- Isolated DXB/source copy:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/sensor-modem-0396-20261221/`.
- Its source baseline commit is `4e1a6c0` (a committed snapshot of the preserved
  0394 integrated XNU source). The final 0396 source is
  `dxb/xnu/bsd/dev/marble_adsp.c`; it is reconstructed byte-for-byte from the
  project patch `xnu/patches/0396-marble-pas-readonly-query.patch`.
- Patch generation used `git diff 4e1a6c0 -- bsd/dev/marble_adsp.c`.
  `git apply --check -p1` and apply passed in a fresh detached baseline
  worktree; `cmp` against the integrated candidate passed. The original patch
  commit is `e23827a`; the standard-SMC64 correction is `ae2b740` and the
  PASQ-specific auto-reset correction is `80e6170`. Final patch SHA-256:
  `e92aab501d5288c4747e92b1faa5fbee5311bdf64d7cf744a656ca70281a12f1`.
  The prior no-reset patch hash `99eab09e...9a637` is superseded, not booted.
- `tools/test_pas_query_block.py` compiles the exact PASQ C block with strict
  Clang and ASan/UBSan. It covers INFO unavailable/error, PAS supported and
  unsupported, generic transport errors, EBUSY and WAITQ unknown-without-
  retry, standard function IDs, interrupted A6 continuation, the 16-call cap,
  and opt-in-off.
- The scanner, memory, framebuffer, and SSC host suites passed. No output
  from these tests is runtime evidence.

## XNU build

The first isolated full build compiled and linked `marble_adsp.c` but failed in
the kext symbol-set stage because the local invocation omitted the existing
`MARBLE_XNU_IOS_TARGET=1` build variable. The repeated run used the recorded
0394 environment plus that required variable and pinned kernel banner; it
finished with `XNU Build Done!`. The no-reset source compiled to a 52,528-byte
`marble_adsp.o`; the final auto-reset build produced a 53,840-byte object
at `dxb/build/xnu.obj/DEVELOPMENT_ARM64_MARBLE/bsd/DEVELOPMENT/marble_adsp.o`
(2026-12-21 02:00:48 local time), followed by a successful kernel install.
The 20+ MiB combined log, including the failed first attempt
and successful corrected run, is preserved outside the project at
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/sensor-modem-0396-20261221/build-0396.log`.

Toolchain: DXB `663906528d1cd5ea8fde7de6f16de73db9511549`, Xcode Apple Clang,
macOS SDK 14.0, KDK 13.5 (22G74), `DEVELOPMENT ARM64 MARBLE`,
`MARBLE_XNU_IOS_TARGET=1`, `MARBLE_WIFI_EMBEDDED=1`. The local 0394 Wi-Fi
bundle was reused unchanged to reproduce the integrated source; no Wi-Fi
boot-argument or runtime is enabled in this diagnostic image.

The first packaged draft used an older workspace `prelink.rel`. Review of
`docs/status/BUILD-TREES.md` correctly requires rebuilding this table for every
kernel. The final table was regenerated with `tools/prelink_build.py` from the
20H392 kernelcache and the final patched 0396 kernel: 391,107 relocations,
0 uncatchable, 0 missing kernel symbols, 0 targets outside the blob, and
0 extra kmod entries. `prelink.bin` and `prelink.plist` match the retained 0394
files byte-for-byte; only `prelink.rel` is kernel-specific. The final rel SHA
is in the preflight JSON below.

## Final image

Image:
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/sensor-modem-0396-20261221/image/shim/shim-xnu.img`

The earlier 351-byte KEEPALIVE image was superseded after the user requested
automatic reset. Final args are the M1 safe profile, eight CPUs,
`marbleadsp=0 marblepasq=1 marblereboot=1`, prelink enabled, and no
Wi-Fi/GPU/Metal/audio/Torch flags. Boot line is 366 bytes;
`marbletime=1797789826`. Its RAMDisk has 30 entries: stock ADSP split files
and the three prelink objects only. It contains no MPSS/modem firmware, Wi-Fi
firmware, GPU firmware, or audio plugin.

The PASQ-only worker exits before ADSP firmware parsing, amp probing, PAS init,
memory setup, and authentication. After the final result it syncs the ring;
when `marblereboot=1`, the query path itself writes and syncs
`MARBLE PASQ1: PSCI SYSTEM_RESET after query`, then invokes the existing PSCI
SYSTEM_RESET call. Reset does not depend on audio/Wi-Fi/GPU/GLINK workers.

The preserved `out/marble.adt` was used as the prepack ADT input because the
default private `research/ipsw-x/d22ap.adt` path is absent on this host. The
payload records `physBase=0x840000000`, `memSize=4 GiB`; the RAMDisk map is
verified against the actual payload segment. This is a package contract, not
runtime low-PA ownership evidence.

Final static preflight passed:
[`static-preflight.json`](static-preflight.json).
It verifies the unique CNTP_CTL → NOP change at `0x588388`, all ten kernel
segment bytes, the single RAMDisk, its ADT mapping, the Android boot-image-v4
wrapping, the 366-byte boot line, exact asset hashes, and unique PAS result and
auto-reset markers in kernel and image. Image size is 110,161,920 bytes;
SHA-256 is `4b7b72552edb61dbc001268a40fd4530717bc7e5959f7bda2873d42978760ebe`.

The frozen raw kernel is 19,874,544 bytes, SHA-256
`73b9a01e43f7cb32f648a3dade8ad2c25b65a796ec686b5b2e65aa98e897bfaa`;
the CNTP-NOP kernel SHA-256 is
`abeadc7823173099898b3710cad046bc4d56356909c058e13850039acbe86ac6`.
Payload size is 98,514,672 bytes, SHA-256
`2b0ae9625830472f6fe441200d84b5dba6a884744be073574eee62517fa3a29a`.
All hashes and byte-level packaging checks were rerun immediately before
the one-shot launch preflight.

The image is ready for the user-requested one-shot startup and should return
to Recovery automatically. A runtime PAS result is unknown until startup
returns an identity-matched ring. No result here claims modem support or
sensor/CoreMotion support.
