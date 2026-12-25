# 0407 local kernel and RAM image build

The 0407 source patch is committed in this worktree at `c957e8e` and replayed into
the prepared iOS-target DXB tree. The local XNU source commit is
`65be9da8b2b09d6e0ec6c539121823839dc58a46`, parented by clean through-0406
baseline `629edf1c7586d3d3d59f4668c2ed245aabc89075`.

The full `make install` first compiled and linked the kernel but stopped while
installing LLDB macro files because this host exposes `python3` but not a
`python` command. The local build script now creates a build-directory-only
`python -> python3` shim. The incremental full install then completed and
copied the kernel out of the fakeroot. No source change was needed for this
environment fix.

```sh
bash verify/sensor-modem-0407/build_local.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/modem-0407-local
bash verify/sensor-modem-0407/rebuild.sh
```

The successful raw kernel is 17,698,336 bytes, SHA-256
`2974e54ab8cf1938f3ae5d23a494445fe20b8f04b2e71d3a7d4a6cbb50bd22f8`.
The single `CNTP_CTL_EL0` instruction was replaced at offset `0x494388`; the
patched kernel SHA-256 is
`0e86cafac14c81fd1e56f3b3a3aa87a6e5b32229151bcecad8fe6fbb227f9fd6`.

The payload is 148,889,712 bytes, SHA-256
`b00a051fea0e728e410b649863c6f2326c06e1cbb9a78dc8a272726ff7fa87f3`. It has
10 kernel segments plus the RAMDisk. All four 0407 marker format strings occur
once in both the patched kernel and final image. The firmware table contains
57 local entries; all 30 modem MDT load segments fit the selected
`0x8bc00000 + 0x13200000` range.

The Android boot-v4 image is 160,538,624 bytes, SHA-256
`138ce5e727a095276927944d7f43c08494ada93f07923741d527dbe4a101e31f`.
Its frozen boot line is 302 bytes with `marblemodempas=4`,
`marblemodemready=1`, `marbleadsp=0`, `marblereboot=1`, and
`marbletime=1798110222` exactly once. The offline result is in
[`static-preflight.json`](static-preflight.json); device access was false during
build and static validation.

The ready codec and freshness tracker passed Clang with ASan/UBSan using only
synthetic SMEM; the mapping/reset glue harness passed gate, phase, polling,
unmap and allocation-failure checks. Eleven ring scorer tests and the updated
PAS lifecycle/reset-worker harness (including 36 worker-dispatch cases) passed.
The tests do not access a device. The private firmware blob and boot image stay
local under ignored `out/` paths.
