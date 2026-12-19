# 0388 local build record

Date: 2026-12-19. Branch: `interrupt`. Production Wi-Fi source commit:
`e630104`; a later test-only fixture correction is `4cece08`.

## Inputs and build recovery

- DXB pin: `663906528d1cd5ea8fde7de6f16de73db9511549`.
- XNU base: `xnu-8796.141.3`,
  `1b191cb58250d0705d8a51287127505aa4bc0789`.
- Wi-Fi compiler: Clang 19.1.7 from
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/trees/toolchain-llvm19/bin`.
- XNU build: Xcode Apple Clang, macOS SDK 14.0, KDK 13.5 (22G74).
- Unified integrated-XNU patch:
  `out/wifi-repair-0387/marble-unified-20261219.complete.patch`,
  SHA-256 `024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`.
- The first `build_wifi_dxb.sh` attempt compiled the Wi-Fi bundle, then DXB's
  HTTPS fetch for `bootstrap_cmds` exited with status 35. Resumed in the new
  0388 scratch tree using the matching pinned local dependency checkouts and
  the 191 MiB fakeroot snapshot from `trees/dev/dxb`; that retained source tree
  was not modified. The resumed XNU build completed.
- The output tree is isolated at
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0388-20261219/`.

## Wi-Fi bundle and linked kernel

- Wi-Fi archive: 111 wireless objects; 0 missing imports, duplicate
  definitions, or XNU collisions. `bundle/report.json` archive SHA-256:
  `5d5a40bde2457e7af480cee89ef439a8a70a58d6f79d53b729b1c9cd2a077c44`.
- Plain audit kernel:
  `work/xnu-gh/out/kernel.development.marble.raw`, 17,895,312 bytes,
  SHA-256 `179b67494056ed7bd52d1bc8b6dbbb86216476b64324086688ad8966beb3cf44`.
  It contains `_marble_wifi_init` but has no embedded Wi-Fi runtime.
- The linked raw `kernel.wifi` is 19,854,272 bytes,
  SHA-256 `375c45d6b2702c9c23b3eafbf4de9ed1e360a2e88b172a075cff95c71d10eaa0`.
  The fakeroot-installed kernel is byte-identical. Required runtime symbols
  and all expected Wi-Fi/touch/audio markers are present; the new SMMU
  conflict marker occurs once. No repository XNU patch was skipped.
- The raw `msr CNTP_CTL_EL0, x8` instruction occurs exactly once at
  `0x584388`; `kernel.adsp` replaces it with NOP `1f2003d5`, SHA-256
  `3c134ac5bf49b6ff567cc055e0c338bb31518fc8f4d2c54fe193b4fd8f5eb6c0`.
- The signed `com.apple.launchd_cache_loader` station shim is 69,568 bytes
  (SHA-256 `eeb30b616f9adae04bd72aef8a1b0f3b58165a152af920db4515deb419ddc514`);
  the supplicant is 780,176 bytes (SHA-256
  `91b2eb752a8d928376af0b2dcebd6441ed5a83ee87d7004e378487ebfab9f2ad`).
  Both exact payloads occur once in the final kernel.
- The patch does not change route selection or admission. It only records the
  conflicting snapshot when the existing fail-closed planner rejects it.

## Prelink and image

- Prelink was rebuilt against
  `work/iphone-x-recon/artifacts/kernelcache-20H392.macho`.
  It contains 13 kexts and 391,107 relocations, with 0 uncatchable
  relocations, 0 kernel symbols without a symbol, and 0 extra `kmod_info`
  entries.
- `prelink.bin`: 48,185,344 bytes,
  SHA-256 `0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f`.
- `prelink.rel`: 6,257,744 bytes,
  SHA-256 `20c4d404ba9535d3c9ea4bf9f4366c9b1087269c8e0c98d5504d65357b1f30d5`.
- `prelink.plist`: 2,106,587 bytes,
  SHA-256 `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`.
- Android boot image: 122,892,288 bytes, SHA-256
  `a3278af6731fd108c4503bfd6635a9ac9fb1bcae2f34f834eefe22a74b063c65`;
  `marbletime=1797668190`. The boot line is 588/590 bytes.
- The RAMDisk is 39 files / 91,997,932 bytes in `MARBLEFW1` format. It carries
  WCN6855 firmware, GMU/SQE/ZAP firmware, the exact new prelink, and the
  87,408-byte audio HAL plus 937-byte plist. The duplicate Metal installer is
  omitted as in 0387.
- The 0388 RAMDisk blob has the same 39 entry names and sizes as 0387; only
  `prelink.rel` differs, as expected for the new linked kernel. The audio
  payload binaries/plist match byte-for-byte.
- Static audit checks the 10 kernel segments against the patched kernel, the
  11th RAMDisk segment against the exact `MARBLEFW1` blob, the ADT RAMDisk
  address/size, the Android boot body against `shim/Image`, unique boot
  identity, the 590-byte budget, and marker presence in the final image.
  Full report: [`static-preflight.json`](static-preflight.json).

## Host verification

- Six host tests linked against the exact 0388 bundle object: firmware
  provider, DMA planner, SMMU transaction, DMA arena, transfer witness, and
  PCI capability walker — all PASS. The firmware test fixture was updated in
  `4cece08` to match the current `MARBLEFW1` header and the full GPU-enabled
  firmware inventory used by this image.
- `tools/test_wifi_pci_command_host.py`: 6/6 PASS.
- `tools/test_wifi_wpa_service_host.py`: 6/6 PASS.
- `tools/test_wifi_join_host.py`: 14/14 PASS.
- `tools/verify_wifi_xnu_hook.py` against the exact 0388 DXB build tree and
  bundle: PASS.
- These are local build/static results only; none proves hardware Wi-Fi.

## Device status

The 0388 image has **not** been booted. No device writes or boots occurred in
this build. The 0387 result remains the latest hardware evidence, and 0387 is
not to be retried. A fresh explicit one-shot authorization and immediate
read-only preflight are required for 0388. See
[`criteria.md`](criteria.md).
