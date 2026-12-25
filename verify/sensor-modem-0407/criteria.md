# 0407 SMP2P ready 只读观测判据

本表在本轮唯一一次设备启动前冻结。目标是确认 PAS4 AUTH 后是否出现
**本轮产生的** MPSS `slave-kernel` ready 位；不声称 RMTFS、QRTR、QMI、SIM、射频或入网已通。

## 固定候选

- 标签：`modem-ready-0407-local-1798110222`
- 源码：0407 本地完整内核构建，XNU source commit
  `65be9da8b2b09d6e0ec6c539121823839dc58a46`，基于通过 0406 的 0406 源树。
- 镜像：`out/pas-0407-ready-1798110222/shim-build/shim-xnu.img`
- SHA-256：`138ce5e727a095276927944d7f43c08494ada93f07923741d527dbe4a101e31f`
- 长度：160,538,624 bytes；boot line 为 302 bytes。
- boot line 恰有 `marblemodempas=4`、`marblemodemready=1`、`marbleadsp=0`、
  `marblereboot=1`、`marbletime=1798110222` 各一个。完整字节串见
  [`candidate.json`](candidate.json)，静态核验见 [`static-preflight.json`](static-preflight.json)。
- 本轮启动后 modem 预算为 **7/500**。

## 观测判据

1. 启动前只读核对设备身份、Android/Recovery 状态、HFSX 卷头及 free blocks，
   并记录旧 ring 的 `total/seq`。不得清理或覆盖旧 ring。
2. 只执行一次 `fastboot boot`。不发 `flash`、`erase`、`format`、分区或持久配置写命令。
   操作者不触碰手机；自动回到 Android 或 Recovery 均接受。
3. 新 ring 的 `marbletime` 必须唯一等于 `1798110222`，且 raw ring、解码文本和
   启动前/后 ring header 字节一致，计数前进。身份或字节关系不符则本轮无效。
4. 0405 PAS4 生命周期必须有序：INIT、MEM_SETUP、30 个与 MDT 相符的 load、AUTH
   均成功；不得有 FAILSHUT；ARM0406 与 RESET0406 各一次且在序列正确位置。
   设备必须在无人干预下自动返回 Android 或 Recovery，之后 HFSX 后检通过。
5. 0407 观测配置行唯一且 `map_rc=0`；映射为 `0x80900000` 起的 2 MiB，
   PID 0/1、inbound item 435。phase 0 是 INIT 前继承值，phase 1 紧邻 AUTH 前，
   phase 2 紧邻成功 AUTH 后；后续样本位于 ARM0406 与 READY0407 汇总之间。
   每个快照 LOC/SMP2P 行成对且序号一致。快照需通过分区、SMP2P header、索引和
   item size 校验；摘要必须恰有 151 个观测时点、100 ms 间隔、15,000 ms 窗口，
   且 `samples/valid/clear/fresh/fatal` 与 ring 中基线及变化点重算结果完全一致。
6. `fresh=1` 表示看到有效 clear 后再看到 ready bit。若 `fatal=1`，不得报 ready 成功。
   若诊断完整但无 fresh edge，记录为“ready 未观测”或“旧状态/无新边沿”；若无效
   快照、映射失败或记录不完整，记录为“不完整/不可判定”。这两类结果不混称硬件拒绝。

## 最终判定

- **本轮有效**：第 1–5 条均满足。评分器的 `passed=true` 只代表完整诊断、PAS4
  生命周期、自动返回和证据链通过；它不自动代表 ready。
- **fresh ready PASS**：本轮有效且评分器给出 `fresh_ready=true`、`fatal=0`。
- **fresh ready 未通过**：本轮有效，但 ready 未观测、仅见旧状态或看到 fatal。
  保留诊断结果，不为追求阳性重跑本候选。
- **本轮无效**：前检门失败、启动/自动返回失败、marker/ring 身份不匹配、raw ring
  核对失败或 HFSX 后检失败。按证据定位问题，不把旧 ring 当成本轮结果。
