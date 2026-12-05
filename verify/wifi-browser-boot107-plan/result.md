# boot107 result: privileges granted, checkmark appears, browser still blank (#340, `sweettime=1796479158`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **107/150**.
- Candidate: run `47526602564` (`xnu #340`, commit `dca2035`), image
  `images/shim-iosroot-adsp.img` SHA-256 `fca8fec6…`, CNTP NOP at `0x59e348`,
  `sweettime=1796479158`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-browser-boot107-20261205.bin`, decoded
  `logs/ring-wifi-browser-boot107-20261205.txt` (4,353 lines). Identity matches.

## What happened

1. **The grant works**: `SWEET Sandbox: network privileges granted` once, and no
   `WebKit.Networking` / `mDNSResponder` `privilege 10001 denied` afterwards (the
   remaining denials are 1002/12000/12001 — process-info and identity, not
   networking).
2. **The checkmark appears.** `type 103` (`kCurrentNetwork`) answers `0` with
   1164 bytes; `type 21` answers `1` (`kAssocOk`); `type 13` answers `4` (RUN).
3. **WPA2 joins twice**: `join: layout=592 ssid_len=8 key_len=32 cipher=6` →
   `join finished: result=0`, on both attempts.
4. **Safari still paints nothing** — not even its own error page. The GPU process
   starts once (`exec com.apple.WebKit.GPU`), asks one IOSurface selector
   (`SWEET SURF: com.apple.WebKit.GPU sel 44`, answered `kIOReturnSuccess` by the
   default branch), and never creates a surface: no `create` line for that
   process, while SpringBoard/backboardd/mediaserverd do create surfaces.
   No `IOGPU`/`AGX`/Metal activity appears anywhere in the ring, because
   `sweetgpu=0` — there is no graphics backend for WebKit to composite with.
5. Operator: the network is not remembered across boots and the status bar has no
   Wi-Fi icon even with the checkmark.

## Verdict

- The network privilege fix is **confirmed** (open question closed).
- Safari is **not** a Wi-Fi problem: WebKit needs a graphics backend that does
  not exist yet. Its error page also fails, which is what a missing compositor
  looks like. This belongs to the GPU line, not to this one.
- Two new questions, both unanswerable from this ring: (a) does a userland write
  survive a power cycle; (b) who asks the two ioctl types that still answer
  `102 EOPNOTSUPP` (353 and 386, 28 times each) — SpringBoard (icon) or wifid.

## Next

`#341`: boot canary (`/usr/libexec/.sweetboot`, logged as
`SWEET BOOT: canary previous=<n> next=<n> write=<rc>`) and caller names on every
Apple80211 request (`... by <proc>`). Criteria in
[`../wifi-persist-boot108-plan/criteria.md`](../wifi-persist-boot108-plan/criteria.md).

Budget after this round: **107/150**.
