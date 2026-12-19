# Touch IRQ + GPU/Metal + Wi-Fi + audio · 0387 launch record

## Launch

- Date: 2026-12-19.
- Frozen criteria: [`criteria.md`](criteria.md), commit `44fbf5c`.
- Immediate read-only device preflight: [`preflight-launch.json`](preflight-launch.json),
  commit `2a64700`.
- Image:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0387-20261219/touch-gpu-wifi-audio-0387-20261219.img`
- Image size / SHA-256: 122,892,288 bytes /
  `5508b2685defa0b60e93bc9dcd0235f109f138d1f3366702dd2fbe41b0b7304d`.
- `marbletime=1797617160`; command line 588 bytes; KEEPALIVE; eight CPUs.
- Immediate preflight matched product `marble`, Recovery, partition geometry,
  HFSX `HX` / 4096-byte blocks / 4,194,304 total blocks, and the frozen image
  hash. Free blocks were 398,332; pre-ring was `total=411398`, `seq=1688`.
- Exactly one invocation:

  ```bash
  SERIAL="$SERIAL" bash scripts/boot_interactive.sh \
    /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0387-20261219/touch-gpu-wifi-audio-0387-20261219.img
  ```

- The boot script transitioned from Recovery to bootloader and used the
  RAM-only `fastboot boot` operation. `Sending 'boot.img' (120012 KB)` returned
  `OKAY` in 2.875 s; `Booting` returned `OKAY` in 0.109 s; total 3.063 s.
  No flash, erase, format, slot, partition or modem-storage command was issued.
- The script reported the image handed over as a KEEPALIVE boot. At this
  record, the operator's on-device test is pending and no new ring has been
  collected. Handoff is not proof of a completed iOS userland boot or Wi-Fi
  readiness.

## Operator report and ring result

After the one-shot launch, the operator reported “WiFi打不开，还有panic” and
provided `IMG_2830.HEIC`. The device was in Recovery when checked read-only via
ADB. The 0387 ring was collected with `scripts/pull_logs.sh`; its identity is
`marbletime=1797617160`, matching this image, and its counters advanced from
the preflight `total=411398 / seq=1688` to `total=1166874 / seq=5752`.
The raw and decoded host-side captures were SHA-256
`0232146d7a4a872f040b7345d9aa60090ac02d673551e83c8603354c485b3ecf` and
`1031ad600905d9840475bfc618b2624cccda166a76a7282d462aef4dd0de21f0`.
The full ring is kept locally under `logs/` and is not committed because it
contains device logs beyond the minimal evidence recorded here.

### Wi-Fi

- The signed shim, WPA configuration and supplicant were staged. `wpa_supplicant
  v2.12` initialized and attempted to open `en0`; the ring records
  `sheng: control endpoint not ready attempt 1/60 errno=2` (`ENOENT`).
- PCI Command safety checks passed twice:
  `before=0x100002 after=0x100002 action=0 errno=0`. This is memory decode on
  with bus mastering off, so the 0386 PCI Command failure did not recur.
- SMMU selection still failed closed: `smmu-rejected a=0x10 b=0x1` and
  `runtime exit errno=16 milestone=5`. Here `0x10` is `EBUSY` and step `1` is
  the SMMU snapshot stage. The checkpoint identifies candidate bank 74 with
  slot 128 still unset; no context-bank check or route installation occurred.
- In the 0387 source, the route planner is called with `sctlr=0`; its remaining
  `EBUSY` path is an active stream mapping that overlaps the requested Wi-Fi
  stream ID or selected bank. The endpoint-blocked callback logged a successful
  PCI Command check immediately before this rejection. Together, the logged
  step/error and this source path identify an active SMR/S2CR overlap as the
  route-planner rejection; the ring does not include the offending slot or raw
  register pair, so the conflicting route and its owner remain unidentified.
- No `en0` control endpoint-ready, interface-up, scan, association, WPA
  handshake, DHCP or connectivity evidence was recorded. Wi-Fi did not pass.
  The driver did not reach firmware/MHI startup, and this path did not enable
  PCI bus mastering.
- The ring continues into SpringBoard/UI activity and records framebuffer copy
  progress through `MARBLE FB COST1 ok=3480`; it does not contain the panic
  text itself.

### Panic

The operator photo shows the primary panic:
`shared_region_pager_data_return: should never get called`, with a caller
address of `0xfffffe0007535c78`. The exact 0387 `wifi-symbols.txt` maps
`_shared_region_pager_data_return` to `0xfffffe0007535c50` and
`_shared_region_pager_data_initialize` to `0xfffffe0007535c78`. Disassembly
shows the `data_return` function calls `_panic` at `0xfffffe0007535c74`, making
`0xfffffe0007535c78` the return address immediately after that call; it does
not mean `data_initialize` was the panic source. The matching source at
`work/xnu/osfmk/vm/vm_shared_region_pager.c:444` deliberately panics because
shared-region pager pages are not expected to be paged out dirty.

The following `handshake structure not initialized` text is a secondary KDP
panic-reporting message, not the primary panic cause; this matches the prior
analysis in `docs/status/status-log.md`. The ring contains two earlier
`launchd` `vm_shared_region_start_address() failed` messages, which are a
potentially related lead but not proof of causation. The photo and ring do not
provide a full panic backtrace, the page/object identity, or the process that
caused the pageout. The available evidence does not establish that the Wi-Fi
failure caused this pager panic.

### Decision and next evidence needed

0387 is consumed and must not be retried. No further device operation was
performed after read-only log collection. Wi-Fi/GPU budgets are **87/120** and
**245/300**.

Before any new boot, prepare a new candidate that reports the exact conflicting
SMR index and its raw SMR/S2CR values before the fail-closed return; do not
overwrite or bypass an existing mapping without an explicit ownership proof.
The panic remains a separate unresolved issue. A full panic report/backtrace
or an additional bounded panic-path witness is needed before attributing it to
the pager, GPU, Wi-Fi or a particular process. Any new device boot requires a
fresh explicit operator authorization and a new frozen criteria record.
