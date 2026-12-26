# 0416 · MP_ASSIGN 离线候选已构建，硬件授权未验证

本记录仅覆盖离线测试、完整 XNU 构建、补丁回放和静态打包门。**没有访问设备，
没有执行 `adb`、`fastboot` 或启动。** modem 预算仍是 15/500。

- XNU source patch commit: `13820c8`，基于 `65be9da` 加 0408–0416 编号补丁
- startup-banner shim change: `840c3b4`
- packaging prefix allowlist helper commit: `5d0b853`
- 候选身份 `marbletime=1798250394`，boot line 387 / 590 bytes
- local XNU `DEVELOPMENT ARM64 MARBLE` 全量构建成功，raw kernel SHA-256
  `c69080c98a905f7bc412edbca3147596305b1d64402c60581f891cc95eafdfa9`
- 静态 preflight `passed=true`，10 个 XNU segments、11 个 payload segments、57 个
  firmware entries、30 个 MPSS load segments 与唯一 CNTP NOP 全部通过
- 候选 boot image SHA-256
  `49c717c00c5110faa88316231f0fe052bb817671dc11536e28d3adadbbffcc63`
- shim Image SHA-256
  `2ae84477a15c68945537c9067d468dfd9f557dd703271b342699b76b74b3cc52`
- modem payload SHA-256
  `3492ce8cae5ea26212e922b621caf93088adfa8f4333b98da39cbf301b6841e9`
- shim handoff normalized prefix SHA-256
  `b11b622825629f4ee67520011f3e67027bd4b654a23add40672f840dc145cef9`
- dynamic handoff area `0x290000` bytes，64 KiB aligned；候选 RMTFS region 为
  `low+0x10000`、`0x280000` bytes；MP_ASSIGN args arena 为 `low+0x4000`、`0x100` bytes
- ABI is pinned to fnid `0x42000c16`, arginfo `0x1117`, source HLOS VMID 3, targets
  HLOS 3 and MSS_MSA 15 with RW permission

Strict host suite passed, including the established modem tests, 731 MP_ASSIGN codec
checks, ASan/UBSan, and the production SMC/physical-memory glue harness. Fresh 0408–0416
patch replay applied every patch and matched all compared source files byte-for-byte.

The remaining hardware unknowns are whether TrustZone accepts this dynamic low range,
whether the direct parameter blocks are visible under the device's QTEE bridge policy,
and the real MP_ASSIGN x0/x1 result. `ownership_proven=false` is intentional. A successful
assignment would still not establish RMTFS, QMI, NV storage, SIM, RF, registration, mobile
data, or CommCenter functionality. Do not use the modem data path before those later gates.

Frozen preflight and host evidence are in `static-preflight.json`, `host-tests.txt`,
`replay.txt`, `abi.md`, and `build.md`. The candidate image is kept in
`out/pas-0416-mp-assign-1798250394/shim-build/shim-xnu.img` for the single next RAM boot.
