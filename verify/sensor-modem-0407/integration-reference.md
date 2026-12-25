# 基带整链路参考核对

用户给出的 `shenli99/UniXNU-mh2lm` 是 LG G8X ThinQ `mh2lm`、SM8150
的完整 iOS 16.7.16 移植。它和 marble 使用同一 XNU 8796.141.3 与同一
iPhone X 用户态，但 SoC、内存 carveout、IPCC/APCS 中断编号、PAS 内存布局
和 IPA 硬件不同。代码可以拿来对照协议和启动顺序，硬件常量不能直接复制。

参考仓库的主线 commit 是 `bd3ee7e04512827ff7da3980a5f0923db47832f4`。
与基带直接相关的分层补丁是

- `0501-ipc-scm-tcsr-smem-apcs-qmp.patch`
- `0502-ipc-smp2p-glink-qrtr-qmi.patch`
- `0503-pil-and-modem-services.patch`
- `0603-baseband-ipa-gsi-volte-pdp.patch`

它的公开 README 声称基带已经完成 LTE、VoLTE、IMS 和 `CommCenter` 联调。
同一账户的 `ios-mh2lm` 活跃仓库 README 在 2026-11-15 仍把蜂窝列为未验收，
所以应把 `UniXNU-mh2lm` 的表格当作参考项目声明，逐条寻找 ring、构建和设备
记录再引用。它最有价值的内容是代码中的硬件抽象边界和整链路顺序。

## 对 marble 直接有用的部分

`0502` 的 `IOQcomSMP2P` 对 MPSS edge 使用以下协议常量

- remote PID `1`
- inbound item `435`
- outbound item `428`
- outbound entry `master-kernel`
- inbound entry `slave-kernel`
- SMP2P version `1`
- feature negotiation 后再写 version/feature word
- outbound header和 entry 可见后才发布 version
- SMEM 写入后用 write barrier，再发送 APCS/IPCC doorbell

这个 item、PID 和 entry 名称与 marble 的 FDT、`UniXNU_marble/package/MarbleModem.cpp`
和 0407 ring 都一致。参考代码的 `initEdgeOutboundLocked()` 还有一个重要顺序

1. 先只读探测 item 428 是否已经存在
2. `sweetsmp2p=1` 时保持只读并退出
3. live mode 下通过 `IOQcomSMEM::allocItem()` 在 TCSR mutex 保护下创建 item 428
4. 清零完整 340 字节对象
5. 写入 magic、local PID 0、remote PID 1、16 个 entry 的容量和 `master-kernel`
6. 写 barrier
7. 最后发布 version 1 和 feature bit
8. 读回 inbound item 435 后才允许 ready wait

`0503` 的 `IOQcomPIL::bootSubsystem()` 明确把 SMP2P reload fence 放在 PAS
操作之前。它在 AUTH 之前准备 GLINK edge，在 `PAS_AUTH_AND_RESET` 后等待
`slave-kernel` 的 ready、handover 或 fatal，并在 timeout 时同时打印 outbound
和 inbound 的完整 header。这正是 marble 0407 缺少的主动阶段。

## marble 上不能直接照抄的部分

- mh2lm 的 MPSS PAS carveout 是 `0x8e000000 + 0x0a000000`，marble 已验证的
  carveout 是 `0x8bc00000 + 0x13200000`
- mh2lm 的 SMP2P/APCS 中断配置来自 SM8150 DTS，marble FDT 的 modem edge 是
  `qcom,ipcc@ed18000`、mailbox client 2、signal 2，APCS bit 和 GIC SPI 必须
  从 marble 自己的路径确认
- mh2lm 的 GLINK edge、RMTFS LUN、IPA v4.1/GSI v2.0、SMMU SID、RPMh resource
  和 firmware 文件布局都属于 SM8150
- `0603` 的 IPA、QMAP、VoLTE、IMS 和 `pdp_ip0..3` 只能在 marble 的 IPA
  硬件、SMMU、firmware 和用户态服务逐层通过后再移植

## 0408 的正确工程顺序

0408 应从 marble 已有的 `UniXNU_marble/package/MarbleModem.cpp` 结构和
0407 的 XNU PAS worker 合并出一条受控链路

1. 建立 SMEM/TCSR/IPCC/APCS controller，并记录 `map`、mutex 和 doorbell 状态
2. 读取 AP↔MPSS 分区，执行 RMTFS/host-service 的最小准备
3. 创建或复用 item 428，写入并读回 `master-kernel`
4. 发送 MPSS SMP2P doorbell，记录 send 前后状态
5. 才执行 rail vote、PAS INIT、MEM_SETUP 和 30 段加载
6. 准备 GLINK item 478/479/480 和 MPSS edge
7. 执行 AUTH，等待 item 435 的 `slave-kernel` ready/handover/fatal
8. ready 后才进入 QRTR/QMI 和用户态 `CommCenter` 依赖
9. 失败时保留 PAS shutdown 或自动复位，并把 item allocation、doorbell、SMP2P、
   GLINK、QRTR、QMI 分开记账

0407 已完成第 5 步中的 PAS lifecycle 和第 7 步的被动观察，但没有完成第 1–4
步以及第 6 步。因此 0407 的 `no_valid_smp2p_observation` 不能被解释成 MPSS
拒绝 ready。下一轮应做整链路的主动 handshake 候选，仍然只执行一次新的
`fastboot boot`。
