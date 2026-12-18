# Touch IRQ + GPU/Metal + Wi-Fi + audio · 0386 launch record

## Launch

- Date: 2026-12-18.
- Frozen criteria: [`criteria.md`](criteria.md), commit `d187c29`.
- Immediate read-only preflight: [`preflight-launch.json`](preflight-launch.json),
  commit `160c380`.
- Image: `images/touch-gpu-wifi-audio-0386-20261218.img`, 122,892,288 bytes,
  SHA-256
  `401ec10bdb53cb5da827f59ea588971ebc02248628a16fbf5cd7ac0c41b0771b`.
- `marbletime=1797608617`, 588-byte command line, eight CPUs, KEEPALIVE.
- Preflight still matched the frozen snapshot immediately before launch:
  product `marble`, Recovery, HFSX `HX`, 4096-byte blocks, 4,194,304 total
  blocks, partition geometry unchanged, pre-ring `total=46,599/seq=5`.
- Exactly one invocation:
  `SERIAL=2aa26095 bash scripts/boot_interactive.sh
  images/touch-gpu-wifi-audio-0386-20261218.img`.
- The device transitioned from Recovery to bootloader. The sole bootloader
  operation was `fastboot boot`; `Sending` and `Booting` both returned `OKAY`,
  total 2.975 seconds. No flash/erase/format or partition command was issued.
- The script reported the image handed over. The operator later returned the
  device to Recovery after reporting that Wi-Fi would not turn on.
- Read-only ring collection from Recovery produced a 4 MiB `SWEETLOG` with
  `total=411398`, `seq=1688`; its `marbletime=1797608617` matches this image.
  The ring is therefore valid evidence for 0386.

## Wi-Fi result

**Failed before the station interface became usable.** This is not a WPA
password, association, DHCP, or Metal failure.

- Lines 204 and 500 confirm `wpa=1`, `sweetwpa=1`, and `marblewifi=3`.
- Lines 263–265 show the configuration, signed 69,568-byte shim, and daemon
  installer were staged. The zero values are write-error codes, not proof that
  the runtime network path worked.
- Lines 750–755 show `launchd_cache_loader`'s boot task and the WPA supervisor
  running. At lines 789–797, `wpa_supplicant` starts on `en0`, but
  `driver_sheng` reports `native control open failed: No such file or
  directory`, followed by `Failed to add interface en0`.
- Lines 1445–1453 show the PCIe endpoint, MSI capability, SMMU mapping, one
  allowed bank candidate, and DMA arena setup. Line 1454 then records
  `smmu-rejected a=0x10 b=0x1`: `errno=16` (`EBUSY`) at SMMU step 1,
  `SW_WIFI_SMMU_SNAPSHOT`.
- In `vendor/foxlinne-wifi/xnu/marble_wifi_smmu.c`, step 1 is emitted before
  the `endpoint_blocked` check; a false result returns `EBUSY` before SMMU IDs,
  stream routing, or context-bank inspection. The owner callback in
  `marble_wifi_runtime.c` requires PCI Command `(command & 6) == 2` (memory
  decoding on, bus mastering off). The initial runtime guard passed, while the
  repeated guard at commit did not. This build did not log the raw command word
  at either point, so the changed bit and its writer remain unproven.
- The runtime exits with `errno=16 milestone=5` at line 1455. There is no
  `ctl endpoint registered`, `en0 is up`, firmware borrow, BHI/MHI readiness,
  scan, association, WPA handshake, or DHCP witness. The control socket's
  `ENOENT` is consistent with the kernel Wi-Fi service never reaching startup.

The missed gate was treating successful local packaging/host tests and
successful userland staging as meaningful Wi-Fi readiness. They did not prove
the live PCI-command invariant, kernel control endpoint publication, or
`en0` initialization. The next local investigation should capture the raw PCI
Command value at both guard sites and establish why it changes before altering
the failure-closed SMMU gate. Also investigate why the supervisor log shows no
successful station retry after the first `ENOENT`.

The ring also shows the OS continued through launchd and UI startup; the WPA
shim was not the 0385-style platform-signature panic. The separate 0386 GPU,
touch, and audio results should be scored only against their own frozen
criteria and operator observations.

## Budget

Count this launch once: Wi-Fi **86/120**, GPU **244/300**. Do not retry this
candidate. Any changed candidate requires a new frozen criteria set and
explicit one-shot boot authorization.
