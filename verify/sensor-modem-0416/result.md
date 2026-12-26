# 0416 · MP_ASSIGN 硬件授权通过，RMTFS/QMI 仍未开始

按用户同意只执行一次 RAM-only `fastboot boot`。没有使用 `flash`、`erase`、`format`、
`set_active` 或 `oem` 等 bootloader 分区操作；启动中的 XNU 按预期更新了 userdata 尾部
HFSX/ring。没有访问 NV/modemst/persist/fsg 分区内容。

## 已通过

- 冻结候选 `marbletime=1798250394`，镜像 SHA-256
  `49c717c00c5110faa88316231f0fe052bb817671dc11536e28d3adadbbffcc63`。
  Fastboot 显示 Sending OKAY 与 Booting OKAY，总计 3.853 秒。
- shim 交接和 PAS metadata 使用动态 PA `0xa8e10000`，来自 payload 低地址交接。
- 0416 MP_ASSIGN 参数写入及物理读回通过，日志记录
  `FNID=0x42000c16 / ARGINFO=0x1117` 调用返回 `x0=0, x1=0, x2=0`；source 是
  HLOS VMID 3，目标是 HLOS 3 与 MSS_MSA 15 RW。实际获准区间为
  `0xa8e20000..0xa90a0000`，大小 `0x280000`。没有 busy 重试或 continuation。
- 随后 PAS4 INIT、MEM_SETUP、30 个 MDT segments 与 AUTH_AND_RESET 全部返回成功。
- SMP2P phase 3 收到格式有效的 item 435，`slave-kernel` value `0x6`，含 ready 与
  handover 位，无 fatal。QRTR node 0 双向 HELLO 成功；GLINK VERSION_ACK、OPEN_ACK、
  IPCRTR 状态和 FIFO head/tail 对齐正常。
- AP SERVREG_LOC 收到两条目录请求并各回复一次，`bad=0`，没有 pending/refused。
  服务目录仍是 `0x42:0xb401` (node 0, port 2) 与 `0x2b:0x1202` (node 0, port 1)。
- 设备回到 Recovery，ring 中有 `MARBLE MODEM RESET0406` 的 PSCI
  SYSTEM_RESET 见证。启动后没有主机发出的重启命令。HFSX 后检通过。4,198,400-byte
  raw ring 与 81,702-byte decoded text 按循环写入次序逐字节吻合，身份为
  `1798250394`。
- budget 从 `15/500` 更新为 `16/500`。

## 仍未验证

ready scorer 的窗口完整，151 samples、150 valid、fatal 0，但没有记录 clear-to-set
baseline，因此 `fresh_ready=false`、`outcome=stale_or_no_edge`。这与 phase 3 直接读到
有效 `slave-kernel=0x6` 是两种不同证据，不能把直接 ready 值说成已证明 fresh edge。

GLINK 汇总的 unknown OPEN 计数为 1，丢弃 OPEN 为 0。代码将未知远端 channel 名
保存在 `unknown_names`，但本轮 ring 没打印该名称，因此不能据此推定是 RMTFS。其余
GLINK/QRTR 错误、拒绝、丢包计数为 0，两个 SERVREG 服务目录回复成功。MPSS 没有公告 DMS、UIM 或 NAS，本轮 DMS 请求数为 0。没有
RMTFS 服务或 ALLOC_BUFF 数据，也未读取或访问 modemst/persist/fsg 数据。MP_ASSIGN 成功
不等于 RMTFS/QMI、SIM、射频、运营商注册、移动数据或 CommCenter 已可用。

PSCI ring marker 是 XNU 发起系统复位的证据。主机在 `fastboot boot` 后只做了状态轮询、
只读 HFSX/ring preflight 和 ring pull，没有再次发重启命令。Recovery 状态本身无法区分
用户物理按键操作，本机没有记录按键事件，因此这里不把未观测的物理动作写成已验证事实。

本次 fastboot 外层 shell 在成功返回后用 zsh 保留变量 `status` 记录退出码时出错；
fastboot 自身已经报告 Sending 与 Booting OKAY，之后没有重试。完整原始输出保存在
`fastboot-boot.txt`。

证据：`candidate.json`、`criteria.md`、`static-preflight.json`、`device-before.json`、
`device-after.json`、`device-poll.txt`、`device-launch.json`、`ring-verdict.json`、
`ready-verdict.json`、`capture-check.json` 与 `transport.json`。下一阶段的离线重点是
有界记录未知 GLINK OPEN 名称，再决定是否实现该 channel 与 RMTFS QMI 服务。
