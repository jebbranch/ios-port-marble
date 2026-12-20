# 0392 local build record

Date: 2026-12-20. Branch: `interrupt`.

## Source and host validation

- `0392-marble-batt-glink-witness.patch` applies to the already-integrated
  0391 XNU source (`git apply --check` passed).
- The 0391 integrated tree's pre-change raw kernel hash
  `0b59589fbe200c2c79b15b27c8b9d7cd26ecf375a6872f5b883bcbf788484a55`
  matched the independent 0391 copy before the 0392 patch was applied.
- Passed host regressions:
  `tools/test_fb_fit.py`, `tools/test_fb_owner_fence.py`,
  `tools/test_touch_fit.py`, and
  `tools/test_marble_profile.py --source
  /Users/huxiaoshi/Desktop/marble-ios/work/wifi-ui-0385-source`.
- The local Wi-Fi archive contains 111 objects, zero missing imports, duplicate
  definitions, or XNU collisions. Its `marble_wifi_bundle.o` SHA-256 is
  `2653b90da8bf22b57ff7f6eb85ee3e5a591a7770ff32588ef249288f15fedb31`,
  identical to the already-integrated 0391 object.

## Kernel and prelink

- A fresh DXB output first failed while GitHub TLS was fetching pinned
  `libpthread-514.100.2`. Reusing staged dependencies in that partial clone
  then produced missing/already-present source skips during patch replay; that
  incomplete tree was stopped before linking and was not used as a build source.
- A direct `make` attempt in the previous integrated tree lacked DXB-generated
  `MakeInc` prerequisites. The rebuild was therefore re-entered through that
  tree's `build.sh`; its Wi-Fi bundle staging is exclusive-create, so the old
  byte-identical object and the cached kernel symlink were moved aside before
  the incremental rebuild. The successful invocation used `CODEQL=1` solely
  to skip patch replay: the source already contained the complete 0391 patch
  chain and staged dependencies, plus the applied 0392 witness patch. The XNU
  build completed successfully.
- Raw linked kernel: 19,874,080 bytes,
  SHA-256 `6a19edea4fce8d816913a772fd79efe7907617cddaf4ee9482df2ec2822a4088`.
- The raw kernel contains exactly one CNTP control instruction and exactly one
  `MARBLE BATT MAP1` format string. Wi-Fi runtime symbols are present.
- CNTP-NOP kernel: 19,874,080 bytes,
  SHA-256 `8a7b4293054da979c2e28bd76dcfb43dd0cb3fce3d7f661de0c2d61815ea65a1`,
  with the unique instruction at `0x588388`.
- Prelink: 13 kexts / 391,107 relocations; zero uncatchable relocations, zero
  missing kernel symbols, and zero extra `kmod_info` entries.
- `prelink.bin`: 48,185,344 bytes, SHA-256
  `0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f`.
- `prelink.rel`: 6,257,744 bytes, SHA-256
  `4c52ab927a59982b179884df1c453a4bb5eca49f04810ecf97e885ab47678102`.
- `prelink.plist`: 2,106,587 bytes, SHA-256
  `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`.

## Package

`scripts/mkimage.sh` used the 0390 KEEPALIVE profile, eight CPUs, the same
Wi-Fi/GPU/audio assets, and `METAL_PAYLOAD=0` to match the tested 39-entry
RAMDisk baseline (relying on the installed Metal copy as before). The final
image is 122,912,768 bytes with SHA-256
`24ef4e4a89a6caecd6bab9134de1e7d2af15be40635a79ab263e0c21a0de5ffc`.
Its boot line is 588 bytes. The raw kernel, patched kernel, prelink, payload,
shim image, RAMDisk, and final Android image all passed
[`static-preflight.json`](static-preflight.json).

No CI run, push, device write, or device boot occurred during this build.
