# MSI capability refusal — local diagnosis and candidate

2026-12-02, Asia/Taipei. **No device access or boot in this work; budget 77/120.**
Boot77's result remains separately recorded in
[`../wifi-msi-boot77-plan/result.md`](../wifi-msi-boot77-plan/result.md).

## Reference comparison

The locally available FoXLinne reference is pinned at
`7a0d68fff2557f12be9f8c47f618fd332b7a3e67`, verified with `git rev-parse HEAD`.
Its `package/MarbleWifiRuntime.cpp:179–183` locates MSI and PCIe capabilities
without our additional 64-bit-MSI requirement. Our adapter's remaining
ENOTSUP guard additionally rejects duplicates and MSI offsets above `0xf0`.
The difference is real, but boot77 did not log the rejected value, so it does
not prove which operand caused the refusal on this device.

The pinned/generated Linux ath11k input,
`vendor/foxlinne-wifi/Ath12kWifi/out/ath11k-src/pci.c:434–464`, requests the
full vector layout and retries one vector when allocation fails. However,
the imported `Ath12kWifi/src/nw_pci.c:32–46` chooses the requested vector count
without checking the endpoint's MMC field; its config-read/write results are
also not propagated. Thus the earlier statement that removing the board's
32-vector guard would let the backend correctly enforce hardware limits is
not established. The allocator has **not** been changed in this diagnostic
candidate, and it is not the proven cause of boot77: that run refused before
the allocator was entered.

Rejected hypotheses:

- No reference exists → the pinned board walker and ath11k fallback code are
  available locally → compare the actual adapter boundaries rather than
  rebuilding their behavior from assumptions.
- Reference success proves our 64-bit guard is correct → reference walker
  has no such guard → the added requirement needs evidence.
- Boot77 proves 32-bit MSI is the refusal → no raw capability fields were
  retained → keep duplicate/offset/width explanations open.
- Ath11k's retry alone guarantees correct fallback → the imported allocator
  ignores MMC → distinguish the retry caller from allocator implementation.

## Change

`vendor/foxlinne-wifi/xnu/sweet_wifi_runtime.c` now records and syncs this
complete marker before each capability error return:

```text
SWEET WIFI CAPS: reject=%s offset=%#x raw=%#x errno=%d
```

Reasons: `pointer`, `cycle`, `read-all-ones`, `msi-duplicate`, `msi-offset`,
`msi-32bit`, `pcie-duplicate`, `pcie-offset`, `msi-missing`, `pcie-missing`.
No guard or errno is relaxed; no extra config read or write is introduced.
For invalid pointers/cycles, `raw` is the preceding link/header word, not a
read at an invalid pointer. Each message fits in a 128-byte buffer, below the
ring record limit. The error log is synced before returning to the boot hook.

The new host test includes the production runtime C source. It checks 16
fixtures, including one-/32-vector acceptance, reversed capability order,
all rejection classes, exact raw/reason reporting, sync-before-return and
unchanged config bytes. The existing embedded-bundle test runner now runs it.

Local building also gained `WIFI_XNU_SOURCE`: the immutable 8796.141.3 tag is
checked against commit `1b191cb58250d0705d8a51287127505aa4bc0789`, then DXB
shallow-clones that local source. This build used a fresh directory and ran
the non-idempotent staging scripts only once. The local release gate and
the conditional embedded-marker list in the public workflow both include
the exact new diagnostic format; ordinary public kernels remain plain.

The image builder retains the boot77 defaults and additionally accepts an
explicit reviewed input SHA, planned attempt number and raw-kernel CNTP-copy
mode. `--require-capability-diagnostics` refuses old kernels without the
exact new marker. Its manifest distinguishes raw input and patched hashes.

## Validation and artifacts

Passed:

- Runtime `clang -std=c11 -Wall -Wextra -Wformat=2 -Werror -fsyntax-only`.
- 16 production-walker fixtures, including an AddressSanitizer/UBSan run.
- `python3 tools/test_wifi_embedded_bundle.py --build <build09>/bundle
  --xnu <local-pristine-8796.141.3>`: all six host witnesses; 26 SMMU cases,
  DMA ownership/fragmentation, transfer freshness, firmware identity,
  0302/0303 replay/post-image and opt-in staging tests passed.
- `verify_wifi_xnu_hook.py` against captured real XNU BSD headers and the
  new bundle: public/local imports and runtime binding passed. The verifier
  emitted the known macro-redefinition warning for its embedded=0 override.
- Full new DXB/XNU link: 109 wireless objects, zero missing imports,
  duplicate definitions or XNU collisions. Repository skip allowlist
  unchanged: only historical `0172` is tolerated; additional skipped patches
  are DXB's upstream compatibility patches, not repository patches.
- Final raw kernel contains all 93 cumulative ordinary workflow markers and
  exactly one new rejection marker. Staged bundle equals the audited bundle.
- Raw-to-patched kernel differs only by the unique CNTP instruction at
  `0x10be348`: `28e21bd5` → `1f2003d5`. Boot77 raw-to-patched reproduction
  matched the known prior kernel exactly as a positive control.
- New image: 10 kernel segments match linked bytes; Android kernel body
  equals shim Image, which ends in the exact payload; corrected tunable
  present once, typo/duplicate keys absent; cmdline 435/590 bytes; shim GPU=0.
- Negative gates reject wrong hashes, unpatched input without copy mode,
  old kernel without diagnostics, misspelled tunable, duplicate args and
  GPU-on args. Workflow shell syntax, builder ASTs and `git diff --check`
  passed.

Build directory:
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-09-caps`.
Raw kernel `kernel.wifi`, 31,368,696 bytes, SHA-256
`2b59927ecb54202336427281703063ea8ad89bf991df9456169fc536556cf77e`.
Patched kernel SHA-256:
`6fbcc497f46fe8da42254cb511d5f7cf43b9392209d7d9059c064efe71ea567f`.
Bundle SHA-256:
`c8ec46d82d5c1c4334268f7a6059a9841d5256148b44325f44dcb6c181c9fd9b`.
Runtime source SHA-256:
`82ecaf4ecefbf3627557fc454c62acde6cd6c661abdb9c70b824c3784478b477`.

Candidate directory:
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-caps-boot78-candidate-20261202`.
Image `wifi-0303-msi-boot78.img`, 65,122,304 bytes, SHA-256
`79517abdd6e99804e8f411a6f30ffa2c087dea7fae508b0357f7d3ae8211ddad`.
Payload SHA-256:
`f279834a4160d838cdbf8594be8181b36b2544da18fbead36e78e29f1abc30a8`.
Identity `sweettime=1796204471`. Full static result is
`static-preflight.json` in that directory. No binary/firmware was published.

Repackage command (choose a fresh output directory):

```bash
python3 tools/build_wifi_msi_image.py \
  --kernel <build09>/kernel.wifi \
  --kernel-sha256 2b59927ecb54202336427281703063ea8ad89bf991df9456169fc536556cf77e \
  --patch-cntp --attempt 78 --require-capability-diagnostics \
  --adt <verified-input>/marble.adt \
  --firmware-blob <verified-input>/adsp2.fwblob \
  --out-dir <new-absolute-output-directory>
```

Candidate preparation does not consume an attempt. Boot78 has **not** run;
its independent criteria are in
[`../wifi-caps-boot78-plan/criteria.md`](../wifi-caps-boot78-plan/criteria.md).
