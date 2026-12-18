# 0386 local build record

Date: 2026-12-18. Branch: `touch/foxlinne-interrupt`.

## Build inputs and outcomes

- DXB pin: `663906528d1cd5ea8fde7de6f16de73db9511549`.
- XNU: `xnu-8796.141.3`, commit
  `1b191cb58250d0705d8a51287127505aa4bc0789`.
- Wi-Fi archive: 111 objects; zero missing imports, duplicate definitions or
  XNU collisions. Archive SHA-256:
  `61122427533c06f90b346eda21b949f375329da65759d7eceb24c7440fb4346e`.
- The complete unified patch was generated from the pinned tag to the local
  integrated source, including the current 0384 GPIO/GIC touch implementation.
  It passed `git apply --check` on a clean clone. DXB’s own build-file rewrites
  had to run after that patch; `scripts/build_wifi_dxb.sh` now enforces this
  order and sets `MARBLE_XNU_IOS_TARGET=1`.
- GitHub TLS blocked DXB’s pinned `bootstrap_cmds` download. The build used
  the already-present local bootstrap source and fakeroot snapshot from the
  same DXB pin; the dirty source tree was not modified.
- The first `make install` linked and installed the kernel but ended with
  `config_all` errors because the iOS export-list mode was not enabled. The
  incremental `MARBLE_XNU_IOS_TARGET=1 make install` then exited 0.
- Raw installed kernel SHA-256:
  `4535646779dc1b57cfae7496ad248ed2dffcef38e387376566d3cfb8ba876c6d`.
  `kernel.raw` and the fakeroot-installed kernel were byte-identical.
- The 69,568-byte signed `com.apple.launchd_cache_loader` shim occurs exactly
  once in the final kernel at file offset `0x38b7c0`; the raw CNTP instruction
  occurs exactly once at `0x584388`.
- `tools/verify_wifi_xnu_hook.py` compiled the current patched
  `bsd/dev/marble_wifi.c` in embedded-off/on modes and linked the enabled hook
  with the exact `marble_wifi_bundle.o`: PASS.
- `python3 tools/test_wifi_wpa_service_host.py`: 6/6 PASS.
- `AUDIO_TEST_OUT_DIR=/tmp/marble-wifi-audio-0385.1JcUv8/audio-test bash
  userland/audio/test.sh`: PASS.
- The older `tools/test_wifi_embedded_bundle.py` expects
  `bsd/dev/marble_wifi.c` at chain-tree commit `80e5363`; that file does not
  exist in the current `chain-tree-wifi` history. Its replay check therefore
  cannot validate this branch. The current-source compile/link verification
  above was used instead.

## Image and prelink

- The candidate kernel is a copy of this build with the unique instruction
  `28e21bd5` at `0x584388` changed to NOP `1f2003d5`. Patched SHA-256:
  `6c313dc75ded3aa3501b71e57aa9d64929935710b2425d372c11ffc365dd24d7`.
- Prelink was regenerated against the installed 20H392 kernelcache: 13 kexts,
  391,107 relocations, no uncatchable or unresolved kernel symbols.
- The 0386 candidate RAMDisk has 39 entries, 91,997,932 bytes. It includes
  Wi-Fi firmware, GPU firmware, the matching prelink and the updated audio
  HAL. The duplicate Metal installer payload entries are absent.
- `mkimage.sh` produced Android boot image v4:
  122,892,288 bytes,
  SHA-256 `401ec10bdb53cb5da827f59ea588971ebc02248628a16fbf5cd7ac0c41b0771b`.
- Offline image audit verified the embedded command line (588 bytes),
  all 10 kernel segments, the separate 11th RAMDisk segment, its ADT mapping,
  the exact signed shim bytes, and the touch/Wi-Fi/audio marker strings. No
  device boot has occurred yet.

Build output is under the ignored `out/touch-gpu-wifi-audio-0386-20261218/`;
the one-shot decision and live preflight are frozen separately in
[`criteria.md`](criteria.md) and [`preflight.json`](preflight.json).
