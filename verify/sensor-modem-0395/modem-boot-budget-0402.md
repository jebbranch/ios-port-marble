# Modem boot budget 0402

Date: 2026-12-21 (+08:00)

User authorization received in chat: during modem-specific testing, RAM-only
image boots may be repeated without a per-round count limit, subject to a hard
aggregate cap of **500 modem test boots**. The starting count for this
authorization is **0/500**.

The authorization does not change the existing device safety rules:

- only `fastboot boot`;
- no `flash`, `erase`, `format`, `set_active`, `oem`, GPT, modemst or persist
  writes;
- one device session at a time;
- local image/marker/ring/storage preflight before every boot;
- no PAS policy bypass, signature bypass or unowned-memory use.

Current state:

```text
modem boots used: 0/500
device present in fastboot: no (17:18 +08:00 check)
modem-enabled image from 0399–0401: not built yet
```

Each future modem boot will record:

```text
round, image SHA-256, marbletime, fastboot result, ring identity,
PAS/MPSS/SMEM/SMP2P/GLINK/QRTR markers, reset/recovery result
```

At 500/500, testing stops and progress is reported before any further boot.
