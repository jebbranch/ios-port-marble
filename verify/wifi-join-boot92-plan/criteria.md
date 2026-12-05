# Wi-Fi open-network association (self-join, #321) / boot92 — pre-boot criteria

2026-12-05. Freeze in a local commit before any device boot; record execution and
results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **92**, budget before attempt **91/120**. Operator asked for
the join path to be fixed and confirmed the device is connected (adb `device`).

Attempt 91 (the #320 kernel, `sweettime=1796371166`) is already on the record:
the retained ring holds 33 UI scans and every one finishes
`self-scan-finish a=0` with a growing BSS count (`0x11` .. `0x19`), so leaving and
re-entering Settings -> Wi-Fi lists hotspots again. That fix is the baseline for
this round, not a claim of this one.
Require expected research device serial (`2aa26095`) and product `marble`,
read-only HFSX preflight, and a fresh pre-ring before sending at most one
RAM-only `fastboot boot`. No retry, flash/erase/format/set_active, raw partition
writes, GPU probe, or HFS+ write.

Candidate: `images/shim-iosroot-adsp.img`, built from GitHub Actions run
`47487220510` titled `xnu #321 (workflow_dispatch)`, commit `c5154c4`, plus a
local `CNTP_CTL_EL0` patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 65,200,128 bytes, SHA-256
  `b1c1950bdbf1b9587e977f00baad228f8156210ee00f03ef0e383d524bad4901`.
- Patched `out/kernel.wifi.adsp`: 18,930,816 bytes, SHA-256
  `325e326f57a825dc2cd2b4bfa79a978185cc921ef797adc65fe3284799dd6df9`
  (`CNTP_CTL_EL0` patched once at `0x4d2348`; 0 occurrences in kernel and image).
- Identity: `sweettime=1796451757`; `sweetwifi=3`, `sweetwifitouch=1`,
  `sweetwifinet=1`, `sweetwifireside=0` (keepalive), `sweetwifimhi=30`,
  `sweetwifidrv=6`, `marble_touch=1`, `sweettouch=0`, `sweetadsp=0`,
  `sweetbatt=0`, `sweetglink=0`, `sweethap=0`, `sweetgpu=0`, `cpus=8`,
  `KEEPALIVE=1` (no `sweetreboot=1`), 502-byte cmdline.
- Image grep: each of `self-join-auth`, `self-join-assoc`, `self-join-port`,
  `self-join-up`, `self-join-keyed`, `self-scan-retry` appears exactly once.

Change versus boot90:
- `vendor/foxlinne-wifi/xnu/sweet_wifi_runtime.c`: the self-scan control session
  now answers `NW_CONTROL_JOIN_REQUEST` for open (`key_mgmt NONE`) networks:
  `AUTHENTICATE` (open system, `local_only=0`) -> `ASSOCIATE` (no pairwise/group
  cipher, no AKM, `mfp=0`) -> `SET_PORT(AUTHORIZED=1)`.
- Keyed networks are refused immediately with `REPORT_RESULT(UNSUPPORTED)`
  instead of waiting out the caller's 30 s join deadline.
- A reply carrying an older generation cannot advance the attempt; a silent
  driver turns into `REPORT_RESULT(TIMED_OUT)` after 12 s.
- `JOIN_REQUEST` is received on the wireless worker, so the request is published
  through a two-slot staging buffer and copied by the runtime thread.
- UI scans are held back while an association is in flight.
- No change to `0303`/`0304`/`0305` patches, `Apple80211` ioctls, SMMU/DMA,
  firmware loading, or the `self_scan_sess` scan path.

Local pre-boot gates already passed:
- `tools/test_wifi_join_host.py`: real `sweet_wifi_runtime.c` compiled into the
  test, every emitted request decoded by the real `nw_control_wire.c` codec;
  7 scenarios (open success, keyed refused, stale generation, timeout, assoc
  rejection, no-BSS refusal, BSS chosen from the scan list).
- `clang -mkernel -Wall -Wextra -Wformat=2 -Werror -fsyntax-only` on
  `sweet_wifi_runtime.c` (only the pre-existing `wifi.active` sign warning).
- CI marker gate extended with `self-join-auth`, `self-join-up`, `self-join-keyed`.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` (`device`) before booting; the boot
  script may `adb reboot bootloader` on the research device only.
- Read-only HFSX preflight (as in boot88/boot90) must show `sig=b'HX'`, `ver=5`.
- Save a fresh pre-ring; the post-ring must contain a valid `SWEETLOG` window
  with this round's `sweettime`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime` equals this build's and the post-ring window is fresh. |
| Coexistence | `SWEET MARBLE TOUCH: wifi rpmh settled=1`, `ldoc2 err=0`, `ldoc9 err=0`, touch still responds. |
| Self-scan still works | `self-scan-finish a=0x0`, `SWEET WIFI AP: ...` lines, Settings -> Wi-Fi lists hotspots again after leaving and re-entering the page (#320 regression). |
| Join: open network | `self-join-auth`, `self-join-assoc`, `self-join-port`, `self-join-up` appear in order, all with `a=`/`b=` arguments; `join finished: result=0`; Settings shows the SSID as connected rather than "无法连接". |
| Join: keyed network | Optional second test; expected `self-join-keyed` then `join finished: result=5` (unsupported). This is the designed outcome, not a failure; no 30 s hang. |
| Link / DHCP (secondary) | Record whether `SWEET NET: configd en0 ...` assigns an address and whether any traffic passes. Informational, not a pass gate this round. |
| Stability | No kernel panic (no `SWEET Wi-Fi shim reported a fatal error`, no `Debugger`) until manual reboot. |
| Failure honesty | If `self-join-*` markers stop at a stage, record that stage and the `a=`/`b=` values; do not claim association from configuration read-back alone. |

## Explicit non-claims

This round does not prove WPA2 association, the 4-way handshake, PMF, roaming,
saved-network persistence, throughput, or Bluetooth. Those still need the
userspace `unixnu-wpa_supplicant` (`/usr/libexec` + LaunchDaemon), which requires
a separate operator approval because it writes the HFS+ root.
