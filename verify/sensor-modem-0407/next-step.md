# 下一步 · 最小主动 SMP2P 握手

0407 的证据已经把问题边界缩小到 AP 侧 SMP2P 初始化。只读观测在
`0x80900000 + 0x200000` 找到了 AP↔MPSS 分区和 item 435。AUTH 后 item 435
的 header 是合法的 `SMP2P$`，但 counts 为 `0x10`，其中 populated count 为
零。0407 没有创建 AP 侧 item 428，也没有向 MPSS 发 SMP2P doorbell，所以
这轮不能区分 MPSS 还没发布 `slave-kernel` 和 AP 没有完成握手。

## 离线先做的事情

1. 用 `marble_qcom_ipc.c` 的真实 codec 写 host harness，模拟 item 428 的
   bounded allocation、`master-kernel` entry、版本/feature 写入和 item 435
   的空 header到有 `slave-kernel` entry 的变化。把 allocation、SMEM mutex
   竞争、IPCC send 编号和 15 秒轮询顺序做成失败分支测试。
2. 对照两份同板参考实现冻结常量。`refs/FoXLinne-UniXNU_marble/package/MarbleAdsp.cpp`
   使用 SMEM `0x80900000 + 0x200000`、TCSR mutex
   `0x1f40000 + 3*0x1000`、IPCC `0xed18000`、MPSS client 2、SMP2P signal 2、
   item 435 inbound 和 item 428 outbound。设备 FDT 也把 IPCC 节点列为
   `qcom,ipcc@ed18000`，远端 PID 为 1。
3. 保留 0407 的 PAS4 生命周期和自动复位窗口。新补丁只加入最小的 item 428
   初始化与一次 IPCC send，不加入 GLINK、RMTFS、QMI、IPA item 497、射频或
   网络路径。所有主动写入都要有独立 marker 和失败原因。

## 下一轮候选应满足的条件

- 使用新的 boot flag 和新的 `marbletime`，避免把 0407 ring 当作本轮结果。
- 在 PAS4 INIT 之前完成 SMP2P 准备。参考实现先映射 SMEM、TCSR mutex 和
  IPCC/APCS，完成 RMTFS/host-service 准备，注册 MPSS doorbell，再在有界
  mutex 循环内创建或复用 item 428。
- 以 SMP2P codec 初始化 item 428，写入 `master-kernel`，确认 readback 后向
  `IPCC_SEND` (`0x0c`) 写入 `2<<16 | 2`，然后只轮询 item 435。
- 之后才进入 rail vote、PAS INIT、MEM_SETUP、30 段加载、GLINK prepare、AUTH
  和 ready wait。AUTH 之后的轮询是握手的观察阶段，不是握手的初始化阶段。
- 记录 outbound item offset/size、header readback、IPCC send result、inbound
  header/counts、`slave-kernel` index/value 和最终 summary。
- 失败时保留自动复位路径。不能把 item allocation 失败、IPCC MMIO 失败、
  inbound entry 缺失和 MPSS fatal 混为一个结论。

0407 本身不重跑。下一轮需要单独冻结判据、重新做完整镜像静态门和设备前检，
再决定是否执行一次新的 `fastboot boot`。
