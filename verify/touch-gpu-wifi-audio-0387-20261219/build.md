# 0387 local build record

Date: 2026-12-19. Branch: `touch/foxlinne-interrupt`, source commit
`08d79b0`.

## Build inputs and recovery notes

- DXB pin: `663906528d1cd5ea8fde7de6f16de73db9511549`.
- XNU base: `xnu-8796.141.3`,
  `1b191cb58250d0705d8a51287127505aa4bc0789`.
- Wi-Fi compiler: Clang 19.1.7 from
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/trees/toolchain-llvm19/bin`;
  compiler binary SHA-256
  `572445ec045cc85b4d0948d30acaf9311d78b2731a68ba98bfc3e0cb9d011eb9`.
- XNU build: Xcode Apple Clang, macOS SDK 14.0, KDK 13.5 (22G74).
- The reviewed integrated-XNU patch was generated from the pinned XNU tag to
  the local Marble tree. The tree also referenced `bsd/dev/marble_torch.c`,
  an untracked source file; the initial generated diff therefore failed with
  `No rule to make target ... marble_torch.c`. That 237-line source was added
  to the build patch after checking it against the local integrated tree.
  Combined patch SHA-256:
  `024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`.
- DXB initially attempted to fetch `bootstrap_cmds` over a failing TLS path.
  The build was resumed from the same pinned local bootstrap source
  (`fc3180f320239c85da79fc30a281a8830f1301f1`) and a copied 191 MiB fakeroot
  snapshot. The shared development source tree was not modified.
- The post-link `config_all` phase initially failed because the sanitized DXB
  `PATH` lacked a `python` command. A build-local alias under
  `out/wifi-repair-0387/python-bin/` points to the existing Python 3.14
  executable; no system-wide path or installation was changed. The subsequent
  `make install` exited 0.
- One preliminary 0387 image was rejected before launch: a static comparison
  caught missing `marbleglink=1 marblei2c=1`. The image was rebuilt with those
  0386 audio/touch co-existence settings; only the final image/hash below is
  eligible for testing.

## Wi-Fi bundle and kernel

- Archive report: 111 wireless objects, zero missing imports, duplicate
  definitions or XNU collisions. Archive SHA-256:
  `89eb8eccc07ab52efa894db974eac82ac13fba8f09b35d1bae508368bf053413`.
- Raw kernel: 19,854,272 bytes,
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0387-20261219/kernel.wifi`,
  SHA-256
  `9386e0ada3a096c3c0e43dcb59b9e1fb5598e732f96a045a84f62ca45980af6e`.
  The fakeroot-installed kernel is byte-identical.
- The only raw `CNTP_CTL_EL0` instruction is at file offset `0x584388`;
  `kernel.adsp` replaces it with NOP `1f2003d5`, SHA-256
  `64a67e73d83aee7f17f584fb10968af43debe1aa51263342e9757afc81f2eef9`.
- The embedded station shim is 69,568 bytes, signed as
  `com.apple.launchd_cache_loader`, SHA-256
  `eeb30b616f9adae04bd72aef8a1b0f3b58165a152af920db4515deb419ddc514`.
  The updated iOS supplicant is ad-hoc signed, SHA-256
  `91b2eb752a8d928376af0b2dcebd6441ed5a83ee87d7004e378487ebfab9f2ad`.
  Both exact payloads occur once in the linked kernel.
- Final kernel contains `_marble_wifi_runtime_start`, `_nw_wifi_start`,
  `_marble_wifi_smmu_commit`, `_marble_touch_init`, `_marble_torch_start`,
  plus the PCI Command, touch IRQ, Wi-Fi, and audio installer markers.

## Prelink and image

- Rebuilt against the iPhone X 20H392 kernelcache:
  391,107 relocations; 0 uncatchable relocations; 0 kernel symbols without a
  symbol; 0 extra `kmod_info` entries.
- `prelink.bin`: 48,185,344 bytes, SHA-256
  `0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f`.
- `prelink.rel`: 6,257,744 bytes, SHA-256
  `82e16f2b3de6fc8e65c85a29c72a974050a04087f877ba9216110b64ae45acf3`.
- `prelink.plist`: 2,106,587 bytes, SHA-256
  `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`.
- The final Android boot image v4 is 122,892,288 bytes, SHA-256
  `5508b2685defa0b60e93bc9dcd0235f109f138d1f3366702dd2fbe41b0b7304d`;
  `marbletime=1797617160`. Boot line length is 588 bytes (590-byte budget).
- The RAMDisk contains 39 files / 91,997,932 bytes, including WCN6855
  `amss.bin`, `board-2.bin`, `m3.bin`, `regdb.bin`, GMU/SQE/ZAP firmware,
  matching prelink, and the 87,408-byte audio HAL + 937-byte plist. The
  duplicate Metal installer payload is omitted (`METAL_PAYLOAD=0`).
- Static audit passed: exact shim/kernel and RAMDisk segment relationships,
  10/10 kernel payload segments, ADT RAMDisk address/size, unique CNTP patch,
  command-line uniqueness and budget, exact signed Wi-Fi blob coverage, and
  all required Wi-Fi/touch/audio markers. Full machine-readable report:
  [`static-preflight.json`](static-preflight.json).

## Host verification and current device state

- `python3 tools/test_wifi_pci_command_host.py`: 6/6 PASS.
- `python3 tools/test_wifi_wpa_service_host.py`: 6 checks PASS.
- `python3 tools/test_wifi_join_host.py`: 14 scenarios PASS.
- `python3 tools/verify_wifi_xnu_hook.py` against the exact 0387 XNU build
  tree and bundle: PASS.
- The 0387 image has **not** been started. No device writes or boots have
  occurred for this candidate. The previously observed 0386 ring remains the
  only hardware evidence; this new PCI repair and WPA retry require the
  one-shot test in [`criteria.md`](criteria.md).
