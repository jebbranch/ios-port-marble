# 0416 · MP_ASSIGN 共享内存授权前置

候选身份为 `1798250394`，XNU patch series source commit `13820c8` with local build identity in candidate.json（基于 `65be9da`），
shim startup-banner change `840c3b4`。这是一轮离线候选，尚未上机，预算 `15/500`，预期单次启动后为 `16/500`。设备启动前必须
先与用户确认，仅允许一次 RAM-only boot。

1. 保留 0415 已验证的动态低地址交接、PAS4 INIT、MEM_SETUP、30 段加载、AUTH、
   SMP2P ready/handover、GLINK IPCRTR OPEN/ACK、QRTR node-0 HELLO、SERVREG_LOC
   目录交互、完整 ring/HFSX/自动回 Android 或 Recovery 判据。
2. `marblemodemassign=1` 只在 active SMP2P 和 GLINK 都准备成功后执行。参数写入
   `low+0x4000`，逐字节读回校验后才发标准 MP_ASSIGN `0x42000c16` / `0x1117`。
3. 目标范围是动态 handoff 的 `low+0x10000`、长度 `0x280000`，目标 VMID 是 HLOS 3
   与 MSS_MSA 15，权限均为 RW。仅 x0=0 且 x1=0 算授权通过。
4. SMC 已发出后，结果无论成功失败都不再访问共享区。参数验证失败、调用失败、
   continuation 耗尽或 active/GLINK 缺失时，必须 fail-closed，不能进入 PAS INIT。
5. 本轮只见证共享内存授权，不提供 RMTFS/QMI ALLOC_BUFF，不读写 NV 或
   modemst/persist/fsg 分区，不宣告 SIM、射频、注册、移动数据或 CommCenter 完成。

详细 ABI、参数块和待设备验证的 QTEE bridge 条件见 [`abi.md`](abi.md)。

Packaging prefix was reviewed and the helper allowlist commit is `5d0b853`.
