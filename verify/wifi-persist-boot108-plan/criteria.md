# Persistence and Wi-Fi status item, attempt 108 (#341) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Boot 107: the network privilege grant is confirmed and the Settings checkmark now
appears, but (a) the network and its password are not remembered across boots,
(b) the status bar has no Wi-Fi icon, and (c) Safari paints nothing, not even an
error page — no graphics backend exists (`sweetgpu=0`), see
[`../wifi-browser-boot107-plan/result.md`](../wifi-browser-boot107-plan/result.md).

Neither (a) nor (b) can be attributed from the previous ring: every boot rewrites
the files we care about, and the request trace does not say who asked.

## Scope and candidate

Planned total attempt **108**, budget before attempt **107/150**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring.

Candidate: `images/shim-iosroot-adsp.img` from run `47528653677` titled
`xnu #341 (workflow_dispatch)`, commit `8c41349`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 66,056,192 bytes, SHA-256
  `05f3352d764307716106e238ecc3cb595f5cda0dd4d91b9446d043264d96ae10`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `96eddccad4c4874c4dc7b3fb5854dcb7329901dc465382a630f3838a801a4964`
  (`CNTP_CTL_EL0` once at `0x59e348`; 0 in kernel and image).
- Identity `sweettime=1796480416`; `cpus=8`, KEEPALIVE.
- Grep: `SWEET BOOT: canary previous=%d next=%d write=%d` and
  `(len %u val %d) by %s` — each once.
- Pre-ring `logs/raw/ring-wifi-persist-boot108-pre-20261205.bin` holds
  `sweettime=1796479158` (attempt 107). HFSX preflight read-only: `HX`,
  `blk=4096`, `free=0xaa58a`.

Instrumentation only, no behaviour change:
- `0310` writes `/usr/libexec/.sweetboot` once per boot and reads it back on the
  next one: `SWEET BOOT: canary previous=<n> next=<n> write=<rc>`.
- `0311` appends the caller's process name to the request trace:
  `req <n>: type <t> <op> len <l> val <v> -> <rc> (len <l> val <v>) by <proc>`.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Canary first boot | `SWEET BOOT: canary previous=0 next=1 write=0`. |
| Canary second boot | on the boot after this one, `previous=1 next=2` means userland writes survive; `previous=0` (or a read error) means the volume loses them. |
| Caller names | the trace shows `by SpringBoard`, `by wifid`, `by com.apple.WebKit.*`. |
| Icon question | the process behind `type 353` / `type 386` becomes visible; if it is SpringBoard, those two unimplemented types are the icon's gate. |
| Link | the AP still associates (`result=0`) and DHCP still leases an address. |
| Stability | No panic. |

## Recovery

`sweetwpa=0` restores the loader if staging misbehaves.

## Explicit non-claims

No browser claim in this round: WebKit needs the GPU line. No persistence fix
either — this round only decides which half of the problem is real.
