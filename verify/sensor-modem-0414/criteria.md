# 0414 · Check MPSS doorbell delivery through the running firmware

Local XNU source at `9367531`. Incremental patches 0408–0414 replayed on the
0407 tree. The resulting 11 files match the build inputs byte for byte.
Host tests include a simulated remote which will only consume TX after an
IPCC SEND_ID write at +0x0c. Only the device can establish MPSS responses.

Use one temporary boot of `out/pas-0414-ipcc-1798189696/shim-build/shim-xnu.img`,
SHA-256 `eddb95eff2714d23de679120959f57998cba8b888f77357f45bd9c1a41bc33a0`.
The boot line is 341 bytes. Firmware and selectors match 0413, except for
the timestamp. Budget becomes 14/500 on boot. No flash, NV, RF control, RMTFS
service, modemst or persist access. The existing 0xf5000000 metadata address
still lacks an explicit ABL ownership record.

| Layer | Evidence required from this boot |
| --- | --- |
| Identity and recovery | Unique timestamp 1798189696, one ARM and PSCI RESET, no host reset after launch, Android or Recovery return, HFSX postcheck and byte-identical decoded ring |
| Firmware | PAS4 INIT, MEM_SETUP, 30 matching MDT loads, successful AUTH, active item 428, fresh slave-kernel ready + handover, no fatal or kernel fault |
| IPC | SEND_ID 0xed1800c, GLINK id 0x20000, tail beyond 8, mapped remote FIFO, version and OPEN acknowledgement, IPCRTR up, unbroken stream |
| Router | Both HELLO directions, remote node 0, service count and valid ports of DMS (2), UIM (11) and NAS (3) reported individually |
| DMS | One accepted read-only GET_OPERATING_MODE after ready, exact source, destination, transaction and result TLVs, success with no error, timeout or stale service |

Keep the outcomes separate. Neither registration, signal, mobile data,
CommCenter nor sustained operation is a success criterion for firmware loading.
