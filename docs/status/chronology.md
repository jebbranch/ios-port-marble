# marble / XNU 编年史 —— 唯一按时间排列的记录

> 本页是项目从立项到当前的**唯一编年史**。其它文档只按主题保留判决与证据，
> 不再各自记日期；要改日期就改这里。
> 10-21 → 10-28 的时刻来自当时的会话记录（逐条带时间戳），10-29 之后来自提交时间戳、CI 构建记录与当时的交接文档。

---

## 2026-12-26 · 0416 MP_ASSIGN 实机通过，RMTFS/QMI 尚未开始

0416 冻结候选 `marbletime=1798250394`，镜像 SHA-256
`49c717c00c5110faa88316231f0fe052bb817671dc11536e28d3adadbbffcc63`。设备只执行一次
RAM-only `fastboot boot`，Sending/Booting 均 OKAY。无 flash、erase、format、set_active、
oem 等 bootloader 分区操作。启动中的 XNU 按预期更新 userdata 尾部 HFSX/ring。
fastboot 后主机没有再发重启命令。

shim 动态低地址交接为 `0xa8e10000`，0416 在 `0xa8e14000` 写入并逐字节读回 MP_ASSIGN
参数，调用 `FNID=0x42000c16 / ARGINFO=0x1117`，将 `0xa8e20000 + 0x280000` 从 source
HLOS VMID 3 授权给 HLOS 3 与 MSS_MSA 15 RW。TZ 返回 `x0=0/x1=0/x2=0`，没有 busy
或 A6 continuation。随后 PAS4 INIT、MEM_SETUP、30 个 MDT segment、AUTH_AND_RESET
全部成功。这次设备证据确认了 MP_ASSIGN 成功，但不代表 RMTFS 数据服务已接通。

MPSS phase 3 的 item 435 header 有一个 populated `slave-kernel` entry，value `0x6`，
ready 与 handover 位均为 1，fatal 为 0。ready scorer 完整记录 151 samples、150 valid、
无 fatal，但未看到 clear-to-set baseline，`fresh_ready=false`。因此保留「观察到
`slave-kernel=0x6`」这一事实，不将它扩写成 fresh edge 判据已通过。

GLINK VERSION_ACK、IPCRTR OPEN_ACK、FIFO drain 与 QRTR HELLO 通过。AP SERVREG_LOC
两条查询各回复一次，MPSS 目录仍只有 `0x42:0xb401` (node 0 / port 2) 与
`0x2b:0x1202` (node 0 / port 1)。没有 DMS/UIM/NAS，也未发 DMS 查询。GLINK 汇总里有
1 个 unknown OPEN、0 个 dropped；本轮 marker 没打印其 channel 名称，不能假定它是
RMTFS。下一步先离线加入有界 channel-name 见证并核对 RMTFS/QMI codec 的未初始化
ALLOC_BUFF fail-closed 行为，再决定新一轮。

PSCI SYSTEM_RESET 见证出现在 ring 中，设备实际回到 Recovery。HFSX pre/post 均为
`HX` / 4096-byte blocks / 4,194,304 total blocks；free blocks `403935 → 403583`。
raw ring 4,198,400 bytes 与 decoded 81,702 bytes 完全匹配，身份及 ring header
`total=81702 / seq=16` 一致。无 host reset 命令；物理按键事件没有被本机单独仪器化。
唯一的工具问题是 fastboot 返回 OKAY 后，zsh 外层记录变量 `status` 时报只读变量错，
没有因此重试或执行第二次 boot。预算从 **15/500** 更新到 **16/500**。

完整结果、ring scores、capture、pre/post check 与 transport 记录见
[0416 result](../../verify/sensor-modem-0416/result.md)。

## 2026-12-25 · 0415 PAS4、SMP2P、GLINK、QRTR 与 SERVREG 实机通过

0415 只执行一次临时 RAM 启动。镜像 SHA-256
`16a1e52c189e5fcf67a0c55bffd16a9bf45a737ba05032c00d960d6ab27a0c4b`，
`marbletime=1798191082`。设备约 142 秒后无人为重启返回 Android；HFSX 后检和
81,610 字节 ring 的 raw/text 比对通过，modem 预算 **15/500**。

重编译后的 shim 验证当前 embedded Image、FDT、载荷和高低拷贝，再发布低地址
交接记录。0415 记录 PAS metadata `0xa8e10000`，动态范围
`0xa8e10000..0xa90a0000`。XNU 验证交接成功，随后 PAS4 INIT、MEM_SETUP、30 个
MDT segment 和 AUTH_AND_RESET 全部成功。item 435 的 `slave-kernel` value `0x6`
同时带 ready/handover，没有 fatal。0404–0415 过程中使用过的静态地址 `0xf5000000`
不再用于这条候选路径。

沿用 0414 修正后的 IPCC SEND_ID `0xed1800c`，GLINK OPEN_ACK 与 IPCRTR up 成功，
QRTR 节点 0 双向 HELLO 完成。AP 公告 SERVREG_LOC `0x40:0x101`，收到两条服务目录
请求并各回复一次。MPSS 公布 `0x42:0xb401`、node 0、port 2（SERVREG_NOTIF）以及
`0x2b:0x1202`、node 0、port 1（SSCTL/SYSMON）。本轮没有 DMS `2`、UIM `11` 或
NAS `3` 公告，因此没有发 DMS QMI 请求。未做 RMTFS secure-memory assignment，也未
测试 SIM、射频、数据注册或 `CommCenter`。

逐项证据见 [0415 result](../../verify/sensor-modem-0415/result.md)、冻结判据、
静态前检、设备前后检、ring verdict、raw/text capture 校验和 transport summary。

## 2026-12-25 · 0414 修正 IPCC doorbell 并建立 GLINK 与 QRTR 链路

0414 ring 确认旧 IPCC 回调将发送写到了 `0xed18000` 基址，导致 MPSS 只消费了首条
8 字节 VERSION。0414 改为 `IPCC_SEND_ID=0x0c` 后，MPSS 进入完整 TX，回了
OPEN_ACK，建立 `IPCRTR`。节点 0 的 QRTR HELLO 双向成功。本轮只记录两个远端
服务，未发现 DMS/UIM/NAS，因而未发 DMS 查询。PAS4、30 段加载、AUTH、ready/handover、
自动复位、HFSX 和原始 ring 全部通过。详见 [0414 result](../../verify/sensor-modem-0414/result.md)。

## 2026-12-25 · 0413 GLINK FIFO 状态证据重审

0413 旧 `GLINK0410 rx=0/0` 是 item 480 晚创建前的 prepare-time 快照。0413 实际
最终日志显示接收数据区存在，RX head/tail `0x40/0x40`，消息计数是 RX/TX `4/5`；
TX head/tail `0x30/0x8` 证明 MPSS 消费了首条 8 字节 VERSION，余下 40 字节没有推进。
同一 ring 仍有 MPSS ready/handover 与 PAS4 生命周期成功。逐项校正见
[0413 result](../../verify/sensor-modem-0413/result.md)。

## 2026-12-25 · 0408 主动 SMP2P 握手实机通过，MPSS ready/handover 出现

0408 本地完整构建镜像只执行一次 `fastboot boot`。新 ring 身份
`marbletime=1798172738`，启动前 ring `80716/16`，本轮 raw ring `80610/16`。
设备约 156 秒后无人干预回到 Android，HFSX 后检和 raw/text ring 字节核对通过，
modem **8/500**。

本轮在 PAS4 INIT 前主动创建 item 428，写入 `master-kernel`，并向 IPCC
`0xed18000` 发送 `0x20002`。`ACTIVE0408 rc=0`、`entry=0`、`ring=0`。
随后 item 435 从缺失变为合法 SMP2P header，populated count 变为 2，
`slave-kernel` index 1 value `0x6`，ready 与 handover 均出现且没有 fatal。
PAS4 INIT、MEM_SETUP、30 段加载和 AUTH 全部成功，评分器结果为
`active_smp2p_ready_observed`。GLINK、QRTR、QMI 和 CommCenter 尚未在本轮声明 ready。
见 [0408 结果](../../verify/sensor-modem-0408/result.md)。

## 2026-12-25 · 0407 PAS4 自动复位通过，未观察到 fresh SMP2P ready

0407 本地完整构建镜像只执行一次 `fastboot boot`。新 ring 身份
`marbletime=1798110222`，计数从 `79267/15` 前进到 `80716/16`。PAS4 INIT、
MEM_SETUP、30 段加载和 AUTH 全部返回零，ARM0406 和 RESET0406 各一次，设备
约 83 秒后无人干预回到 Recovery。HFSX 后检和 raw/text ring 字节核对通过，
modem **7/500**。

0407 的只读观测映射 `0x80900000 + 2 MiB`，配置行通过。phase 0–2 的 item 435
缺失，phase 3 出现 340 字节 SMP2P item，但 header 的 populated count 为 0，
没有 `slave-kernel` entry。15 秒窗口完整采样 151 次，评分器结果为
`diagnostic_complete=true`、`fresh_ready=false`、`no_valid_smp2p_observation`。
这轮没有执行 outbound item 428 分配或 IPCC ring，不能据此判定 MPSS 拒绝 ready。
下一步是离线核对并设计最小的主动 SMP2P 握手候选。见
[0407 结果](../../verify/sensor-modem-0407/result.md)。

## 2026-12-23 · 0406 单次启动完成独立复位，自行回 Android

CI #542 候选仅执行一次 `fastboot boot`，Sending/Booting 均 `OKAY`。
新 ring 身份 `marbletime=1798008600`，`total=79267/seq=15`。
INIT、MEM_SETUP、AUTH 的 ret/r1/r2 全零，30 段逐项匹配，ARM0406 和
RESET0406 各一次且有序，窗口内无 XPU、abort、SMMU fault 或 panic。
设备约 138 秒后回到 Android，操作者确认本轮全程未操作。
HFSX 后检与 raw/text ring 字节核对均通过，modem **6/500**。

助手在 `fb477fa` 中擅自把返回目标限制为 Recovery。操作者明确纠正为自动重启到 Android
或 Recovery 均可，说明此前手动选择 Recovery 是为了较快取日志。已修正守则、
0406 判据和评分器，本轮判通过，不重新启动。原始镜像与日志未改。
MPSS ready、持续运行和入网尚未验证。见 [0406 结果](../../verify/sensor-modem-0406/result.md)。

## 2026-12-23 · 0406 独立复位分支通过 CI #542，未上机

`f0cabea` 在 ADSP 关闭、PAS ID 为 4 且请求复位时，通过原有工作线程独立记录
ARM0406 和 RESET0406，不再依赖 GLINK。PAS 探针本身逐字节未变。
36 组分支测试、8 组本地日志测试、CI、产物反汇编和静态核验通过。
镜像 `marbletime=1798008600`，重复打包哈希一致。设备未再次启动，modem **5/500**。
随后用模拟日志复现评分器仅凭完整日志和 ADB 的 Recovery 状态就能判通过。
本地修正后还须确认无人干预、HFSX 后检正常，且原始 ring 与后检和文本逐项相符。
12 项本地测试通过，0405 判决逐字节不变。这次评分器改动在 #542 之后，未改内核和镜像。
见 [构建记录](../../verify/sensor-modem-0406/build.md) 和
[冻结判据](../../verify/sensor-modem-0406/criteria.md)。

## 2026-12-23 · 0405 实机通过 MPSS 认证，未触发自动复位

CI #541 单次 RAM 启动，`marbletime=1797981600`。INIT、MEM_SETUP、AUTH 都返回零，
30 段与 MDT 逐项一致。ADSP 关闭时没有进入 GLINK，日志没有 PSCI 复位记录，
按冻结判据整轮失败。设备已回 Recovery，HFSX 后检通过。modem 累计 **5/500**。
本轮未验证 MPSS ready 和入网。见 [0405 结果](../../verify/sensor-modem-0405/result.md)。

## 2026-12-23 · 旧镜像与缓存清理后，0405 候选和已验证基线完整

本地工作区和数据盘两处项目目录合计减少约 12.57 GiB。保留了 `images/` 下四个启动镜像、
0394 复用输入、0396 集成基线和 `out/pas-init-0405-ci539/` 下的 CI #541 候选。
四个启动镜像及 0405 的内核、固件包、payload 与启动镜像均已核对 SHA-256。
复跑旧轮次检查时，可从工作区根目录用 `work/archive/cleanup-20261223/restore.py`
按原路径还原已清理的打包中间件。清单和恢复说明仅保存在同一份本地归档内。

## 2026-12-22 · 0405 PAS4 lifecycle candidate staged (awaiting device test)

0405 adds the Linux-referenced PAS4 lifecycle after the already verified INIT-only probe:
`PAS_INIT_IMAGE` → `PAS_MEM_SETUP(0x8bc00000, 0x13200000)` → all 30 MDT PT_LOAD segments
with BSS zeroing → `PAS_AUTH_AND_RESET`. A failure after successful INIT attempts
`PAS_SHUTDOWN`. Success keeps MPSS running for the boot; it does not claim network
registration or cellular signal.

CI #540 built and passed source replay/host gates. Its marker gate failed because the
workflow expected a literal `PASQ0405: init` absent from the source (the retained init
marker is PASQ0404). That marker mapping was corrected in `defe3f6`, and #541
(`51148145639`, attempt 1) completed with Build and gates successful.

0405 static preflight passes. Image SHA-256 is
`55a86ee62c70aab1b6044758227a605015d8cbe738afc97538bb62085041707f`,
raw kernel SHA-256 is
`fa6123dc6f6fa8d43dc4248928758a96529ac68f65297afde5ec187455e0e3b6`,
patched kernel SHA-256 is
`4c9a32e1724906cf85fdf756a80915f91134343c01be260d21634744fbb16506`,
and the unique CNTP patch offset remains `0x490388`. Boot line is 283 bytes.
The payload has 10 kernel segments plus one RAMDisk segment. The private RAMDisk
contains 57 firmware entries, with modem MDT 6,364 bytes and hash piece modem.b31.

The frozen criterion expects 30 PT_LOAD markers in MDT order, matching each
`paddr/filesz/memsz`. Device HFSX and pre-ring preflight are current and pass.
The candidate has not been booted. The next step is one RAM-only device diagnostic.
The low metadata PA ownership remains unproven and is recorded as a known risk.

## 2026-12-22 · MPSS `PAS_INIT_IMAGE` 被 TrustZone 接受（0404 两轮上机）

0404 第一次上机（CI #534，commit `bf660f2`，镜像 `out/pas-init-0404-ci534/shim-build/shim-xnu.img`，
label `modem-pas-0404-ci534`，`marbletime=1797964800`）跑完到 `PSCI SYSTEM_RESET`，
`PASQ0404` 计数 **0**。ring 自己解释了原因：第 161 行有
`MARBLE FIXED1: profile=m1-fixed …`（说明进了 `marble_log_config()`），而 `MARBLE CFG1:` 计数 0
（说明它在 `marblecfg` 守卫处提前返回），探针的调用点当时压在那个 `return` 之后 —— 属实现缺陷，
不是 TrustZone 拒绝。判决存于 [`verify/sensor-modem-0404/result.md`](../../verify/sensor-modem-0404/result.md)。

单变量修正：把 `marble_modem_pas_probe()` 从 `marble_log_config()` 尾部移到
`marble_log_start()` 里 `marble_log_config();` 之后（新位置有下游证明：每份 ring 都由紧随其后的
`kernel_thread_start(marble_log_thread, …)` 写出）。`eec45dc`，CI #535（run 51015305762）全绿。

第二次上机（镜像 SHA `dbb61062…`，raw 内核 `cc0f8761…` 与发布 digest 一致，patched `8f91f267…`，
CNTP `0x490388`，payload 148,857,952 B，RAMDisk 57 entries / `modem.mdt` 6,364 B / `modem.b31`，
boot line 283 B，`marbletime=1797975600`）一次性通过全部判据：

```
MARBLE MODEM PASQ0404: begin pas=4 meta=0xf5000000
MARBLE MODEM PASQ0404: init ret=0 r1=0 r2=0
MARBLE MODEM PASQ0404: shutdown ret=0 r1=0 r2=0
```

即 **MPSS（PAS 4）的 `PAS_INIT_IMAGE` 被 TrustZone 接受**：探针把 6,364 B 的 ehdr+phdrs 与 hash 段
拷到 `0xf5000000`、`dsb sy`、发起标准 SMC64 `0x02/0x01/0x82`，返回 0，随后 `PAS_SHUTDOWN` 也返回 0。
同轮阳性对照是 ADSP：同一内核同一次开机的 `pas_init_image → 0x0`、`pas_mem_setup → 0x0`、
`pas_auth_and_reset → 0x0`，而 ADSP 线确有下文（`adsp2.b01…bNN` 载入、控制面起来），
所以 `ret=0` 在这套约定下就是成功，不是包装函数吞错误的假 0。
判决与反证细节见 [`verify/sensor-modem-0404b/result.md`](../../verify/sensor-modem-0404b/result.md)。

**推翻 12-21 的一条旧结论**：12-21 的只读查询用标准 SMC64 INFO（`0x42000601`）拿到
`x0=0, x1=0`，当时记成「TZ 拒绝 PAS 4 与 12」。那条 INFO 是 version/`PAS_IS_SUPPORTED` 查询，
`x1=0` 只表示不报告版本，不等于 INIT 会被拒。**「TZ 直接拒绝 PAS 4」不再作为前提使用。**

仍然没证明的：无 `PAS_MEM_SETUP`、无 `PAS_AUTH_AND_RESET`、没有载入任何 MPSS segment，
成功 INIT 后立刻 SHUTDOWN，所以 MPSS 核没启动过，没有 SMEM/SMP2P 握手，没有 GLINK/QRTR/QMI；
`0xf5000000` 的 ownership 依旧未证明（本轮只多一条事实：TrustZone 读到的确实是我们写进去的那份 metadata）。
modem 预算计 **2/500**。

## 2026-12-22 · PAS ID 99 阴性对照与 PAS 4 INIT 复现（0404c）

修复 #536 暴露的 UFS hunk 上下文缺陷后，#537（commit `5c8b028`）Build、patch gate
与 host gates 全绿。另将 0404 调用可达性加进固定 profile replay 检查，要求 probe
恰好一次出现在 `marble_log_start()` 的 `marble_log_config()` 之后、ring 线程启动之前。

同一 kernel/ADT/firmware blob 构建两份镜像，仅 PAS ID 和 marbletime 不同。PAS 99
阴性对照一次 RAM-only 启动得到 `init ret=0xffcfffe5 r1=0 r2=0`，无 shutdown；随后
PAS 4 镜像一次启动得到 `init ret=0 r1=0 r2=0` 和 `shutdown ret=0 r1=0 r2=0`。
两条 ring 分别匹配 `1797978000` 与 `1797978001`，均以 `PSCI SYSTEM_RESET` 结束并回 Recovery，
没有 XPU、abort 或 SMMU fault。判决见 [`0404c result`](../../verify/sensor-modem-0404c/result.md)。

这证实 PAS 返回通道可区分无效 PAS ID 与 PAS 4 成功 INIT。仍未做 `PAS_MEM_SETUP`、
`PAS_AUTH_AND_RESET` 或 MPSS segment load，因此没有启动 MPSS，也没有基带信号。
`0xf5000000` 的 low-PA ownership 仍未证明。modem boot 预算更新为 **4/500**。

## 2026-12-22 · 0404 PAS-init-only MPSS probe candidate

Android 对照显示同一物理机的 `remoteproc2` / `qcom,cape-modem-pas` 已用
`modem.mdt` running，且 Linux `qcom_q6v5_pas` 走 SCM lifecycle，不以
`PAS_IS_SUPPORTED` 布尔值作为 remoteproc 是否启动的唯一门。0404 在 XNU 中
加入一个严格的 PAS-init-only 路径：解析已提取的 modem MDT metadata，复制到
Android 实测的 low CMA 候选 `0xf5000000`，以标准 SMC64 调用
`PAS_INIT_IMAGE(PAS4, metadata)`，记录返回值，成功时立即调用 `PAS_SHUTDOWN`。

0404 不加载 MPSS segment、不调用 MEM_SETUP/AUTH/RESET、不映射 SMEM/RMTFS、不 ring
IPCC，也不启动 GLINK/QRTR。它是为下一次单变量上机准备的诊断候选，不是 modem bring-up。
本地 clean replay、MDT placement、标准 SMC64 代码审阅通过。#531 因旧的
`marble_audio_legacy_probe` 上下文跳过 0404，修正后 #533 全绿。随后补上 SIP
owner 字段 `0x42020000 | (svc << 8) | cmd`，并修复 MDT 边界减法，#534
（commit `bf660f2`）全绿并发布 kernel-profile。

0404 静态候选已生成，镜像 SHA-256 为
`e913d4bf4c96e59d10e227fe4011321cb995b7d556547b3313ebe7d8b4eefa9e`，
boot line 283 bytes，CNTP 唯一偏移 `0x490388`，RAMDisk 57 entries，
`modem.mdt` 6364 bytes / hash piece `modem.b31`。静态预检全部通过，且明确记录
`device_access=false`、`device_booted=false`、`device_writes=false`。

低 PA ownership 仍未证明：`0xf5000000` 只是当前 Android CMA 的动态观察值，
不是 ABL → shim → XNU → TrustZone 的交接凭据。因此本候选停在上机前，不执行
`fastboot boot`，也不计入 modem 500 次预算。

## 2026-12-22 · 0403 加入纯 RMTFS/QMI 文件服务 codec

在不碰设备、PAS、MMIO、IPCC、modemst/persist 或固件输入的前提下，新增
`0403-marble-modem-rmtfs-codec.patch`。它把参考实现里最接近下一道协议缺口的
RMTFS 服务拆成纯 caller-owned codec：OPEN 路径 catalog、CLOSE/FORCE_SYNC、
RW_IOVEC 双向有界拷贝、ALLOC_BUFF、GET_DEV_ERROR 和 unsupported response。
所有 sector/byte/window/part 范围和整数溢出边界均 fail closed；没有文件系统读取、
物理映射、PAS ownership 或远端等待。

0403 clean replay、`-Wall -Wextra -Wformat=2 -Werror` syntax check、ASan/UBSan
host gate 全部通过，host gate 覆盖 7 项正负场景。新增 marker：
`MARBLE RMTFS0403: qmi=1 bounded=1 hardware=0`。尚未推送、尚未跑 CI、尚未启动设备；
它不改变当前三道硬门：合法 MPSS 输入、低 PA ownership、PAS 4 正常支持。

随后推送 `8ba960a` 触发 #528。#528 的内核 Build 成功，但 profile host stub
漏掉了 `QcomRmtfs.h/.c`，所以 patch gate 失败；这不是 codec 编译错误。
`9171bc4` 补上测试接线后，#529（run `50968219596`）完整通过 Build、
patch/marker gate、Collect 和 `kernel-profile` 发布。`BUILD-IDENTITY.txt`
匹配 `9171bc4`，kernel asset digest 为
`sha256:1ec5a3d448f4f7169b7eb8c21e207ccda239c4544a2104d5fb22e35a0f356434`。
没有使用该 kernel 上机。

## 2026-12-22 · 设备侧只读提取到 MPSS/IPA/SLPI 固件并通过 MDT 解包

按新规则允许只读读取 `persist`/`modemst` 但禁止写入后，检查 root Android
设备 `2aa26095` 的 `/vendor/firmware_mnt/image`。未读取或复制任何
`modemst`/`persist` 内容；只读列出其分区映射。

设备提供 `modem.mdt` + 完整 `.bNN`、`ipa_fws.mdt` + `.b00–b04`、
`slpi2.mdt` + 完整 `.bNN`，以及 `fw_ipa_gsi_3.0_w.elf`。按 ELF program
header 的 `file_offset` 将分段组装成临时 packed MBN，并用 0399 MDT codec
在 ASan/UBSan 下解析通过：MPSS load range 正好是
`0x8bc00000..0x9ee00000` / `0x13200000`，SLPI 正好是
`0x88000000..0x89900000` / `0x1900000`；IPA ELF 与 packed `ipa_fws.mbn`
逐字节相同。证据见
[`device firmware read-only extraction`](../../verify/sensor-modem-0395/device-firmware-readonly-20261222.md)。

这关闭了“没有 MPSS 输入”的离线门，但没有改变 PAS 4 `x0=0,x1=0` 或低 PA
metadata/RMTFS ownership 两道运行时硬门；没有启动设备。

按用户更新后的只读政策，随后只读复制了 `modemst1`、`modemst2`、`fsg` 和
`persist` 到同一外部临时目录，用于格式识别；没有写回、挂载修改或提交私有内容。
前三者显示 `IMGEFS1/2/IMGEFSG` 头，`persist` 是 ext4；设备数据仍不进入仓库或
公开 artifact。证据文档已同步记录 dump 的大小/hash 和外部目录位置。

同日修正 `tools/ci_replay.sh`：0298 历史链树使用 `sweet_glink.c`，而当前补丁序列
使用 `marble_glink.c`，且链树还含有未落成编号补丁的直接编辑。脚本现在支持显式
历史文件 alias，默认只报告补丁应用审计；只有设置同源 `EXPECTED_ROOT` 才执行
byte-for-byte 比较，不可比较时返回独立退出码 2，避免把旧工作树误报为当前代码失败。

## 2026-12-22 · 0402 把 NativeMetal v2 ABI 纳入补丁序列

12-21 晚的 GPU 成果只存在于集成工作树：`xnu/patches/` 顺序重放产出的
`iokit/Kernel/arm/MarbleGpu/Adreno740/*` 仍是 0312 时代的 stub ABI。证据是
0398 CI 内核里 `MARBLE QUERY` / `MARBLE DEVINFO` / `MARBLE ABI: #%u method=`
字符串 0 命中，实机 ring 只有 `MARBLE ABI: sel=` 标量调用、
`MARBLE GPU LIVE1 calls=0/0`；同一份 payload 换 0396 集成内核即
`native Metal initialization result=0` 与 `calls=7011/7011`。

用纯净上游 `1b191cb` 顺序重放 0001–0401（367 应用 / 7 失败）测出真差距：
序列产出的 `MarbleGpu` 与集成快照差 **16 文件 / +1092 −51**，不是单个文件。
7 个失败里 0361/0362/0363 是畸形补丁（`corrupt patch at line 45/41/4`，与 #522
的 0365 同类），0041/0202 缺 `bsd/marble_hfs/core`（本机没跑
`0026-stage-hfs.sh`，该脚本从 Apple 的 hfs 仓库按固定 commit 拉源码），
0031/0172 上下文不匹配。

`0402-marble-gpu-native-abi-v2.patch` 只搬这 16 个文件，不动 Makefile/INCFLAGS；
在纯净重放上 `git apply --check` 通过，应用后与集成快照 `diff -rq` 无输出；
153 条 CI marker × 51 行删除 = 0 交集。未推送、未跑 CI、未上机；通过判据是
CI `kernel-profile` 内核里出现 `MARBLE QUERY: abi=` 与 `MARBLE ABI: #%u method=`。
证据 [`0402 replay`](../../verify/gpu-native-abi-0402/replay.txt)。

## 2026-12-21 · NativeMetal v2 ABI 实机打通（三次 play boot）

用户当轮宣布为豁免预算的 play boot，三次都是 RAM-only、只 `fastboot boot`：

1. `images/shim-full-0398-20261221.img`（120,647,680 B，`METAL_PAYLOAD=0`）：
   镜像里根本没有 GPU payload，作废，用户重启。
2. `images/shim-full-gpu-0398-20261221.img`（136,794,112 B，SHA-256
   `eb3d16e1…99f0`，`marbletime=1797852274`）：0398 CI 内核 +
   `METAL_PAYLOAD=1`。GMU/HFI/CP、ZAP 硬件起得来，但 ABI 是旧 stub，
   `MARBLE GPU LIVE1 calls=0/0`。
3. `images/shim-full-native-0396-20261221.img`（139,059,200 B，SHA-256
   `b9429ee8…c5646a`，raw kernel `73b9a01e…` / NOP 后 `abeadc78…`，
   boot line 519/590 B，`marbletime=1797852842`，KEEPALIVE）：**GPU 真正跑起来**——
   `MARBLE QUERY` 17、`DEVINFO` 16、`ABI: #n method=` 48、`NMV2` 24、`SUBMIT` 8，
   `native Metal initialization result=0`，`GPU LIVE1 calls=7011/7011
   sub=1731/1731`；设备枚举为 `Marble iOS (USB Ethernet)`（VID `0x1209`、
   PID `0x0001`）。

同一 ring 里音频停在 `MarbleAudio: DMA prepare failed stage 0 (need
marble-audio=2 or 3)`：这一轮 `marble-audio=1` 是为了保住 Wi-Fi 的 CB74/slot 6
SMMU 路由。HAL 台阶段是成功的（`bytes=87408/937`），仍没有一次可听输出。

## 2026-12-21 · CI #525 补丁门失败，修测试后 #526 全绿

推 `interrupt`（`ef8adaa` → `9e4f7cf`，6 个提交）触发 #525（run
`50772663729`）：Build 通过，`Verify our patches applied` 门失败，不发
`kernel-profile`。根因不是内核代码：新加的
`tools/test_fixed_profile_patch_replay.py` 把 0398 反向套在最终集成源码上，
而 0399–0401 后来又往同一处 `bsd/dev/marble_ufs.c` 的 include/证人区加了代码，
反向 hunk 失配。改法是先按序撤回 0399–0401 再重放 0398 及后续、逐字节比对，
只动测试不动内核补丁，提交 `4878eb0`。一次 SSH 重置后重推，**#526（run
`50775177654`）7 分 16 秒全绿**：Build、patch/marker 门、Collect、
`kernel-profile` 发布，`BUILD-IDENTITY.txt` 对应 `4878eb0`、`patch_gate: passed`。
顺带确认 workflow 标题里写死的 `run-name: "xnu #${{ inputs.build_label || '341' }}"`
就是编号一直显示 341 的原因，与真实 run number（#525/#526）无关，未改。


## 2026-12-21 · 0396 PASQ query completes and auto-resets; TZ denies PAS 4/12

在 0395 零开机资源审计后，增加唯一 boot-arg `marblepasq=1`，从 UFS worker
查询标准 SMC64 `INFO_IS_CALL_AVAILABLE(PIL/7)`，随后查询 PAS ID 4（MPSS）
和 12（SLPI），只记录 transport `x0` 与 support result `x1`，不调用
PAS init/mem-setup/auth/reset，不读 metadata 或固件。查询前后证人写入持久 ring；
错误、WAITQ、busy 或超出 16 次 interrupted/A6 续调都保持 unknown。主机模拟测试
严格编译并通过 ASan/UBSan，覆盖可用/不可用、续调与次数上限。

初版主机镜像虽结构核验通过，但进一步核对发现 INFO command 应与 Qualcomm
`qcom_scm_call()` 一样走标准 SMC64；另发现工作区 `prelink.rel` 比 0394 产物旧，
不能复用。两版均未启动且均作废。最终修为 INFO `0x42000601` / target
`0x02000207`、PAS `0x42000207`；在 PASQ 专属路径追加 query-result ring sync 和
`marblereboot=1` 时显式 PSCI reset，避免依赖被关闭的 audio/Wi-Fi/GPU/GLINK
线程。完整 XNU 增量重建成功，并用本轮最终内核重算 prelink：391,107
relocations、0 uncatchable、0 missing、0 outside、0 extra kmod entries。
最终镜像 110,161,920 B，SHA-256
`4b7b72552edb61dbc001268a40fd4530717bc7e5959f7bda2873d42978760ebe`，
boot-args 366 B / `marbletime=1797789826`，唯一 CNTP NOP offset `0x588388`；
payload 10 kernel segments 及 ADSP+prelink-only RAMDisk 逐字节匹配，Android
boot-v4 wrapper、PAS result marker、reset marker 均通过。无 Wi-Fi/GPU/Metal/
audio/Torch 运行 flag，未包含 modem firmware。

Recovery 前检确认 marble、userdata geometry、HFSX `HX`/4096/4194304、
free blocks 367066 与旧 root/ring 布局。用户授权的单次 RAM-only 启动在
02:29:57 +08:00 执行，Sending/Booting 均 `OKAY`，总计 2.660 s；未刷写。
新 SWEETLOG v1 header 为 4 MiB、total/seq 22185/5（计数是 boot-local）。
唯一 `MARBLE CFG1` 身份匹配 `marbletime=1797789826`。INFO 返回
`x0=0 x1=1`；PAS 4 与 12 各返回 `x0=0 x1=0`，最终
`calls=3 supported=0 unknown=0 firmware=0`，之后记录专用 PSCI reset marker。
设备随即在 adb 重新出现为 marble Android（boot_completed=1）；保存 ring 后
用普通 `adb reboot recovery` 回到 Recovery。后检 HFSX geometry/free count
未变（367066）。结论仅是当前 TZ 报两项 PAS unsupported，不表示设备物理
不存在，也不授权绕过；没有启动 MPSS/SLPI 固件或做任何下一次 boot。
设备写入限于已启动 XNU 正常运行时的既有 root/ring 路径；本次主机命令没有
flash/erase/GPT/modem-state 写入。没有 CI push。

0395 的低 PA metadata ownership gate 仍然关闭；镜像只能证明 build/static preflight，
PAS query 不需要 metadata，但后续固件启动仍 blocked。判据、实施修正、构建、
启动与结果证据见
[`0396 criteria`](../../verify/sensor-modem-0396/criteria.md)、
[`protocol correction`](../../verify/sensor-modem-0396/protocol-correction.md)、
[`build`](../../verify/sensor-modem-0396/build.md)、
[`static preflight`](../../verify/sensor-modem-0396/static-preflight.json)、
[`device preflight`](../../verify/sensor-modem-0396/preflight-launch.json)、
[`result`](../../verify/sensor-modem-0396/result.md)。

## 2026-12-21 · 0398 缩短 boot-args 并固化 Marble 内核 profile

按用户选择 B，`cpus=8` 作为独立内核常量；其余
`serial=3 gicrstride=0x40000 wdt=-1 rd=ufsroot0 ufsroot=userdata`
`ufsroot_lba=0x3603600 ufsroot_blocks=5243387 ufsrw=1 rootrw=1`
`marbleaudioinstall=1 marblewififw=3 marblewifimhi=30 marblewifidrv=4`
集中到 marble 编译期 profile。PE parser 在 cmdline 之前解析 profile，
因此不能被 stale token 覆盖；`cpumask` 也忽略，以免和固定 cpus 冲突。
`mkimage.sh` 同值旧参数会剥离，错值立即拒绝，改变配置必须重新编译。
profile 进入持久 ring 的 `MARBLE FIXED1` 唯一 marker，并加入 CI/static marker
门。严格保持 0394 其余 token 不变，588-byte line 剥离这 14 个固定 key 后
为 386 bytes，短 202 bytes；早先 401-byte 预览另加了 `marblereboot=1`，
不是纯压缩效果，也不是已经打包的 0398 镜像。
目前 strict host PE/profile/ASan/UBSan、0396+0398 clean replay 与 Python
cmdline tests 通过。两次本地全量构建尝试均未产生新镜像：第一次手动 make
漏了 DXB 的 `BUILD_WERROR=0`，被旧 XNU 既有 warning 拦截；第二次补齐 flags
后，隔离 DXB 又在 bootstrap 依赖/旧环境流程停住。profile 文件没有出现编译
错误，因此这是构建环境/入口阻塞，不是 profile 语义冲突。新 kernel/image
完整静态核验尚待完成，**不等于已启动或验证 profile 实机行为**。
细节见 [`marble-fixed-profile.md`](../reference/marble-fixed-profile.md)。

## 2026-12-21 · 0398 上 CI：Build 成功，补丁准入拒绝；禁止失败产物发布

用户选择 A（macOS 15 CI）后，在 `interrupt` 推送 `90e4e07`，触发
run `50727280010` / #522。12:19:45–12:29:16 +08:00 完成，Build 成功，
Verify 失败。公开 release 诊断的首行 commit 与两个资产 digest 均核对；
具体失败为 0365 `corrupt patch at line 14` 与 0396
`bsd/dev/marble_adsp.c:43` context mismatch。0398 在日志中显示应用成功，
但跳过检查已退出，不能宣称 marker 门通过。

旧 push 默认还走了 osx target，且 `Collect/Publish` 的 `always()` 在准入
失败后仍发布到 kernel-latest；该 kernel 不合格，不用于打包或启动。
workflow 改为 build+patch/marker gate 全成功才发布，保留失败诊断；interrupt
push 明确走 iOS ABI，并把 kernel/diagnostics 隔离到 kernel-profile，
附 commit/run/target/gate 与 SHA256SUMS。旧 M1 marker 的 batt0 更正为源码
已有的 batt1。修复 0365 hunk 行计数、0396 ADSP 依赖上下文和 legacy CPUS
override 后，新增逐目标 patch replay 测试通过（0396/0365 按 predecessor
应用，0398 reverse/forward 后与集成源码逐字节一致）；strict profile/PASQ
ASan/UBSan 测试及 workflow YAML/内嵌 shell 检查通过。修复后的 CI 尚未触发
完成，没有新设备访问或启动。
完整证据见 [`0398 CI`](../../verify/fixed-profile-0398-ci/README.md)。

随后 run #523（`50733179709`，commit `afc8f93`）使用 iOS target；Build 与
补丁/marker 准入全过，证明前轮重放修复生效。Collect 退出 1，因而 kernel
artifact 与 release publish 被新 gate 阻止；buildtree/diagnostics artifact
成功，但匿名 ZIP 读取受限，尚不能锁定失败命令。下一轮已加入逐命令 collection
日志 artifact，并改为直接复制唯一 kernel 文件；未有新 kernel/image、设备访问
或启动。

run #524（`50734810781`，commit `c8f98cb440cf8aa691c757b9c7b7ee38999b2980`）
完整通过 Build、patch/marker gate、Collect、artifact 和独立 `kernel-profile`
release，完成时间 13:31:38 +08:00。release raw kernel 17,609,432 B、
SHA-256 `128653ea...b8de84e4`；单一 CNTP 位于 `0x490388`，patched kernel
SHA-256 `bebc3aa1...9f89c37`。基于本 kernel 重算 13-kext prelink：
391,106 relocations，uncatchable/missing/outside/extra 均 0。

0396 checker 旧路径回归通过；新增 profile-only 静态路径与冻结 criteria。
0398 的 KEEPALIVE `mkimage.sh` image 生成并静态通过：107,896,832 B、
SHA-256 `256c0954...885b726`，boot-args 219/590 B，fixed marker 在 kernel
与 image 各唯一一次，固定参数不在 cmdline。10 个 payload kernel segments
逐字节匹配，79,247,855 B RAMDisk 仅含 ADSP split files 和 rebuilt prelink；
prelink relocation 界限全部通过。无 PASQ=1、无 Wi-Fi/GPU/Metal/audio/
Torch 启动 flag/资产。没有设备访问或启动；下一步是新的 Recovery/HFSX/ring
前检以及用户授权 RAM-only handoff。

按用户要求离线复核 `UniXNU_marble` 的
`codex/ios27-sensor-cellular-20261220`（观察到 HEAD
`959bc881bccea6ffb83698569e70a55f459f70d6`）。参考树确有实际 MPSS PAS4 /
SMEM / SMP2P / GLINK / QRTR / RMTFS / QcomBaseband-Xigua 路径；其 24B119 /
16 KiB marble 运行记录达到 modem stage 12，后续记录 SIM/WDS、5G/IMS/DNS/
HTTP。结论是可作协议/硬件参考，但不能直接套到 8796/20H392：本机 0396 的
PAS4 support 为 false；参考 metadata/RMTFS scratch 落入本机 FDT
`cvp_region@9ee00000` no-map carveout；输入与 ADSP 耦合也不同。没有导入、
构建、设备访问或 boot。详见
[`reference review`](../../verify/sensor-modem-0395/unixnu-cellular-reference-review-20261221.md)。

随后开始基带安全实现切片：0399 将纯 Qualcomm MDT/MBN parser 加入 patch
chain，覆盖 ELF32/ELF64 header/hash metadata、可重定位 span/placement 与
split `.bNN` 读取；strict host tests 和 XNU source `-Werror` syntax check
通过。没有 PAS 调用、硬件映射、固件输入或设备访问；低 PA ownership 与
PAS4 unsupported 仍是后续独立门。

## 2026-12-21 · 0399/0400 基带纯 codec 质量门收紧

0399 从已提交的 0398 后基线生成真实 unified diff，补上 MDT/MBN parser 的
公共 descriptor 二次校验与唯一 linked witness。主机测试不再忽略 split piece：
为 ELF32/ELF64 合成镜像分别提供 `.b00/.b01/.b02`，逐字节核对 joined header、
load、hash 与 gap 清零；还覆盖 metadata capacity/read callback、null、截断、
bad hash/index、区段重叠、地址/size overflow，并在 ASan/UBSan 下运行 577 个
截断长度和 8,192 个确定性 header mutation。

0400 从 0399 的已提交基线生成并重放成功，加入纯 SMEM partition/uncached
allocation 和 SMP2P named-entry/bit update/feature negotiation/SSR-ack codec。
SMEM 访问现在检查 base、4-byte alignment、region/partition bounds、TOC/header、
free-list、padding、overflow 和 corruption；SMP2P 检查 null、name 长度、entry
index、count、PID、version 与 inbound value。新增严格 host gate 在
`tools/test_marble_qcom_ipc.py`，并把两个 codec 的 marker 加进 CI marker
list。所有测试都使用合成 caller-owned buffers；没有 MPSS/SLPI firmware、
PAS init/mem-setup/auth、MMIO/IPCC/GLINK/QRTR runtime 或设备启动。

这一步修复的是“协议基础层可安全复用”的质量问题，不是“基带已修好”：
0396 已用尽的 PAS query 仍是 PAS 4/12 `x0=0,x1=0`，低于 4 GiB 的 metadata/
RMTFS 所有权仍未证明。下一步是做 4 KiB/XNU 8796 port-gap matrix，只有在
正常支持状态、明确内存交接和合法 MPSS 输入齐备后，才评估生命周期层。

## 2026-12-21 · 0401 GLINK/QRTR/QMI 纯传输 codec 导入

在 0400 的 SMEM/SMP2P gate 之后，导入参考仓固定 commit
`7a0d68fff2557f12be9f8c47f618fd332b7a3e67` 的 `QcomGlink.c/.h` 与
`QcomQrtr.c/.h`，保留 BSD-2-Clause-Patent provenance，并补上 null、FIFO/
packet 长度、整数溢出、name 长度和 callback 边界检查。GLINK host gate 用两
个 caller-owned FIFO endpoint 完成 version/open/intents/data 基本握手、数据
往返和 FIFO wrap；QRTR/QMI gate 覆盖 hello、service announcement、remote
service list、data routing、resume flow-control、QMI TLV 和 service-locator
response bytes。

0401 仍是纯 codec：没有 SMEM physical map、IPCC doorbell、PAS 生命周期、
GLINK/QRTR 线程、QMI DMS/NAS/WDS、RMTFS、IPA/GSI 或 CommCenter bridge。
严格 host tests、ASan/UBSan、0401 clean replay、fixed-profile host gate 和
唯一 marker 检查均通过。它使后续生命周期层可以复用已验证的 wire helpers，
但不改变本机 PAS 4 unsupported 与低 PA ownership 结论。

## 2026-12-21 · 用户授权 modem 专项 500 次 RAM-only 启动上限

用户授权在 modem 专项测试期间重复启动镜像，硬上限为 500 次；计数从
`0/500` 开始。该授权只扩大测试次数，不改变 `fastboot boot`、不刷写、
不碰 GPT/modemst/persist、不绕过 PAS/TZ 和内存 owner 的设备红线。设备在
记录授权时不在 fastboot，0399–0401 的 modem-enabled image 尚未构建。

## 2026-12-21 · 0397 SSC/QMI 纯协议层导入与主机测试

从外部 `UniXNU_marble` 的本地固定 commit
`7350a6e7cfb92e0ce83a63cd8c07171e524781bb` 原样导入 `MarbleSsc.c/.h`，
保留 SPDX 与 `BSD-2-Clause-Patent` license。源文件 SHA-256 分别为
`127d07d8...d809c3f` 和 `1890f5c2...c575`。新增主机测试以 strict Clang、
ASan/UBSan 覆盖 QMI framing、截断/长度错误、SUID、report callback、
标准样本浮点位解码和非有限值、proximity 边界。没有移植硬件生命周期、
SLPI firmware、IOHID 或 CoreMotion；不是运行态传感器支持。见
[`vendor note`](../../vendor/foxlinne-ssc/README.md)。

## 2026-12-21 · 0395 审计口径更正：以最终 payload 核 boot_args，查询不依赖 metadata

补看实际构建源码确认 `gDram*` 与 kernel-managed `gPhys*` 不同；不能只凭
chosen/dram 范围推断 allocator。保存的 0394 final payload 的 header 与
shim 赋值共同给出 `physBase=0x840000000, memSize=4 GiB` 的打包合约。
`memory-map` 的对象是属性，不是子节点；final payload ADT 有
`RAMDisk=<0x8427f8000,0x57c0000>`。旧报告只看 input ADT 为空，不能代表
最终树。新版 checker 区分 input/final、校验边界、10 项主机测试通过。
低地址 RAM 候选存在，但 ABL 后所有权未证明；固件 PAS init/memory setup
仍封闭。只传 PAS ID 的独立 support query 不需要 metadata，允许单独设计。
没有新内核、设备访问或启动。见
[`scope correction`](../../verify/sensor-modem-0395/correction.md)。

## 2026-12-20 · 0395 传感器 / 基带移植边界与零开机内存门

按当前 XNU 8796 / iOS 16 目标检查 iOS 27 传感器/蜂窝分支后，没有直接
移植其 16 KiB 内核或 sensor-only 启动配置。当前补丁链只有触摸 `IOHIDEventService`，
没有 SLPI/SSC 传感器栈。传感器的最小边界定为独立 SSC codec、独立 SLPI
PAS/SMEM/GLINK/QRTR 生命周期、最后再做 IOHID/CoreMotion 用户态验收。

基带零开机检查把 live FDT 与当前启动 ADT 对照：MPSS 为
`0x8bc00000..0x9ee00000`（306 MiB、no-map）；MSS 的第二 memory-region
是可复用、最大范围低于 4 GiB 的 32 MiB CMA。当前启动 ADT 却只暴露
`0x840000000..0x940000000` 的高内存，`chosen/memory-map` 为空。
因此常规 XNU allocation 不能作为 32-bit PAS metadata 地址的证据；
CMA reusable 标记也不证明 XNU 拥有该池。0395 没有设备访问或 PAS 调用，
当前 baseband gate 是先证明一个不与 MPSS 冲突、由 XNU 明确持有的低 PA
metadata 来源。传感器方面，live FDT 另有 SLPI `no-map` carveout
`0x88000000..0x89900000`（25 MiB），由独立 SLPI remoteproc 引用；本地仅有
ADSP 固件，未找到 `slpi2.*` 输入。4 项合成测试通过。证据见
[`0395 plan`](../../verify/sensor-modem-0395/plan.md)、
[`static audit`](../../verify/sensor-modem-0395/static-audit.json) 和
[`host checker`](../../tools/check_modem_memory_gate.py)。

## 2026-12-20 · 0394 DPU scanout 候选构建完成，等待单次启动

0394 在隔离的完整源码树中加入失败关闭的 DPU page-flip scanout 路径。
DPU 几何、pipe decode、flush mask、slot 顺序和源地址边界测试均通过；
0393 baseline、0384/0385 versioned patches 和保留的本地 Torch 源 overlay
一并用于构建。主 `trees/dev/dxb/xnu` 中的未提交修改没有被删除或覆盖。

第一轮 numbered-patch build 发现 0361/0362/0363/0365 patch 文件格式损坏，
因此没有采用该产物。改用从 pinned XNU tag 重放的 unified source patch，
并从主树本地依赖恢复 DXB；最终 XNU build exit 0。prelink、RAMDisk、payload
和 Android boot v4 静态验证通过，`static-preflight.json` 证明 10 个内核段、
RAMDisk、ADT 映射、唯一 CNTP NOP 和 DPU/Wi-Fi/framebuffer/battery markers
均匹配。镜像 `marbletime=1797768770`，image size 122,912,768 B，SHA-256
`1301e7a00cd1fbcfdcf3c5f126f0cbbfcc9a3b07eeb9a4691a7804ae2691f947`。

立即 Recovery 只读预检通过：serial `2aa26095`、product `marble`、userdata
geometry `24858624 / 470183896` sectors、HFSX `HX` / 4096 B blocks /
4,194,304 total blocks；无设备写入。核对镜像 SHA-256 后按授权仅执行一次
RAM-only `fastboot boot`；Sending 和 Booting 均 `OKAY`，总计 2.945 秒。
随后设备已回 Recovery，恢复后的只读预检通过。操作者报告普通 UI 滚动/拖动时
黑色 gap 仍出现。ring 的 `MARBLE CFG1` 为匹配身份 `marbletime=1797768770`；
DPU marker 为 `mode=1 ready=1 reason=0 pipes=0x1 flush=0x1 ctx=1`，有 5 条
flip 记录、最高计数 300，且无 latch timeout。结论是 page-flip 路径确实启动并
运行，但视觉缺陷仍在。额外 telemetry 显示配置 30Hz 时约 13–15 次成功拷贝/秒；
累计 `ok=360` 时平均拷贝/呈现耗时 44,680 us、最大 85,203 us，360 次都超过
16,667 us，`gap50=292`。另有 4,068,685 us 的最大 copy gap 与 framebuffer
`off=1` → `off=0` / `WAKE1` 同期，`UI LIVE1` frame age 达 3,943 ms。这是明确的
cadence/wake 调查线索，但不能据此断言就是操作者看到的空间黑 gap 根因。
0394 不重跑。预算为 Wi-Fi **96/120**、GPU **254/300**。判据、构建、静态、
启动及匹配 ring 证据见
[`criteria`](../../verify/wifi-ui-0394-20261220/criteria.md)、
[`build`](../../verify/wifi-ui-0394-20261220/build.md) 和
[`static preflight`](../../verify/wifi-ui-0394-20261220/static-preflight.json)、
[`matched ring`](../../logs/ring-wifi-ui-0394-20261220.txt)、
[`launch result`](../../verify/wifi-ui-0394-20261220/result.md)。

## 2026-12-20 · 0393 充电响应计时结果：电池更新路径未见多秒阻塞

0392's matching ring showed battmgr `usb-online` change across cable
disconnect/reconnect, but the operator clarified that the phone responds slowly
around those transitions. The ring also contained a 5.35-second framebuffer
copy gap while the last battery sample said USB offline; it did not establish
that power-source notifications caused the pause.

0393 therefore keeps 0392's battery mapping and adds only a monotonic poll
start time, time between poll starts, full publish duration, and the duration
of `IOPMPowerSource::updateStatus()`. The timing snippet passed a strict
`-Wall -Wextra -Wformat=2 -Werror` host compile. The full XNU rebuild, prelink,
image packaging, and exact-image static preflight passed. The boot line is
588/590 bytes and the candidate identity is `marbletime=1797753997`.

Immediate Recovery preflight passed on `<your-device>`: userdata geometry
`24858624 / 470183896` sectors, HFSX `HX`, 4096-byte allocation blocks,
4,194,304 total blocks, free blocks `367268`, pre-ring `382994/611`, no writes.
At 16:11 CST the user-authorized single RAM-only `fastboot boot` completed:
Sending/Booting both `OKAY`, 2.955 seconds total. The operator later reported
about five seconds of sluggish response and that the device had rebooted.

The returned ring matches `marbletime=1797753997` and contains 49 timing
samples. Poll gaps range from 3,000,331 to 3,466,418 us; poll-plus-publish takes
at most 1,037 us, and `updateStatus()` at most 638 us. The sampled battery state
changes from connected/charging at `t_us=182606995` to disconnected at
`185608139`, then reconnects at `194611910`. UI swap IDs continue advancing
with fresh frame ages around those transitions, so the ring shows no
multi-second poll or synchronous power-source update delay there.

Near the end, UI swap ID 1425 stops advancing and frame age rises to 2,084 ms,
but adjacent battery samples remain connected/charging. The ring ends before
rendering resumes, so it cannot confirm that this is the operator-reported
~5-second pause or tie it to charger insertion/removal. Nearby userland crashes
remain competing context, not a proven cause. Do not change the battery state
mapping from this result; if the visible charging indicator is still delayed,
the downstream UI/client handling remains unmeasured. Black scanout tearing is
separate and unresolved. 0393 is consumed; next combined budget is Wi-Fi
**95/120**, GPU **253/300**.
See [`0393 criteria`](../../verify/wifi-ui-0393-20261220/criteria.md),
[`build`](../../verify/wifi-ui-0393-20261220/build.md),
[`preflight`](../../verify/wifi-ui-0393-20261220/preflight-launch.json),
[`static report`](../../verify/wifi-ui-0393-20261220/static-preflight.json),
[`result`](../../verify/wifi-ui-0393-20261220/result.md), and
[`ring`](../../logs/ring-wifi-ui-0393-20261220.txt).

## 2026-12-20 · 0392 电池映射上机；插拔附近捕获长 UI 帧间隔

0392 在 0391 battmgr USB/status/current 映射上只增加
`MARBLE BATT MAP1` 见证；静态核验与 Recovery 只读预检通过后，按用户授权于
15:21 CST 仅执行一次 RAM-only `fastboot boot`。Sending/Booting 均 `OKAY`，
总计 2.990 秒，无 flash 或分区写入。设备后来重启回 Recovery。

post ring 的 `marbletime=1797750729` 与候选相符，SWEETLOG 为
`382994/611`；计数按每次 kernel boot 重置，低于 pre-ring 不表示旧 ring。
39 条 `MARBLE BATT MAP1` 记录证明 battmgr `usb-online` 从 1/`status=1`
变成 0/`status=2`，随后又回到 1/`status=1`，所以本轮没有复现 USB-online
一直锁存的情况。操作者没有报告状态栏电池图标是否正确，故只判定数据源
状态变化通过，不判定 UI 通过。`status=1` 时原始电流会跨正负，0391 的
无条件符号反转输出也随之跨符号；不能用电流符号替代 USB/status 判定。

操作者澄清“反映很慢”是充电器插拔前后设备响应慢。ring 在最后一条
`usb=0` 样本之后、下一条 `usb=1` 样本之前，记录一次
`FB RATE1 us=6002976 copies=15 maxgap_us=5345394`；同时 `UI LIVE1` 的
最后 swap id 连续保持 2292，age 增至 4858 ms，随后新帧恢复。它与插拔附近
变慢的反馈相符，但 ring 没有物理插拔时间戳，且附近也有反复用户态进程崩溃，
不能归因于电池通知。`IOPMPowerSource::updateStatus()` 只在属性变更时通知
客户端，电池 poll 周期为 3 秒；下轮应加 monotonic timing 来区分 poll/
notification 与 backboard 帧调度的延迟。

黑色撕裂仍被用户报告。stage buffer 仍把帧复制回单个活动 scanout buffer，
不是硬件双缓冲/页翻转；该问题未修复。0392 已消耗，不重跑。新一轮设备预算
若继续启动将是 Wi-Fi **95/120**、GPU **253/300**。完整判决见
[`0392 result`](../../verify/wifi-ui-0392-20261220/result.md) 与
[`0392 criteria`](../../verify/wifi-ui-0392-20261220/criteria.md)。

## 2026-12-20 · 0387 panel-normalized touch candidate built; Recovery preflight passed

0386's ring matched `marbletime=1797740429` and proved the display fit path was
active with `MARBLE FB FIT: logical=1125x2436 panel=1080x2400 mode=scale`.
The operator could not test the interface because touch landed incorrectly.
The 0386 source mapped a physical x/y sample by multiplying it by the logical
extent, but did not divide by the logical extent to return the normalized
16.16 HID coordinate. 0386 is consumed and will not be relaunched.

0387 changes only that fit-mode HID conversion: panel x/y pixels are normalized
directly by the panel extents (1080x2400), independent of framebuffer scaling.
The host test checks origin, midpoint and last pixel; it passes along with the
0386 fit and framebuffer owner-fence regression tests. The complete linked
kernel, matching 13-kext prelink and 39-entry RAMDisk were rebuilt. Static
validation passed: image 122,896,384 bytes, SHA-256
`0c9d25eafc4cabc206d825ab07c8c48f290b7268a9ee8bc4208d72e193920956`,
`marbletime=1797741356`, boot line 588 bytes, one CNTP NOP, all 10 kernel
segments, RAMDisk segment, ADT mapping, and unique framebuffer/HID markers.

Immediate read-only preflight on serial `2aa26095` passed: Recovery,
product `marble`, userdata geometry `24858624 / 470183896` sectors, HFSX `HX`,
4096-byte blocks, 4,194,304 total blocks, 386,109 free blocks, pre-ring
`321916/306`; no device writes. The user authorized one launch after packaging.
`scripts/boot_interactive.sh` transitioned Recovery to the bootloader and
handed off the image RAM-only; Sending/Booting both returned `OKAY` in 2.951
seconds. The operator test is now in progress; return to Recovery before the
identity-matched ring is collected. 0387 is consumed and must not be retried.
Budgets are now Wi-Fi **92/120**, GPU **250/300**. See
[0387 criteria](../../verify/wifi-ui-0387-20261220/criteria.md),
[build](../../verify/wifi-ui-0387-20261220/build.md),
[preflight](../../verify/wifi-ui-0387-20261220/preflight-launch.json), and
[static report](../../verify/wifi-ui-0387-20261220/static-preflight.json),
plus the [launch handoff](../../verify/wifi-ui-0387-20261220/result.md).

## 2026-12-20 · 0386 framebuffer fit launched; touch coordinate transform was incorrect

0386 launched once from Recovery using the interactive RAM-only script. Sending
and Booting both returned `OKAY`; the phone returned to Recovery. The ring
matched `marbletime=1797740429`, `total=321916/seq=306`, and contained the
1125x2436-to-1080x2400 fit marker. The operator reported that touch was
incorrect and the interface could not be tested.

Review found the HID formula multiplied panel coordinates by the logical
extent without dividing by the logical extent to return normalized 16.16
values. The ring's 180 touch logs are raw panel pixels, not the computed HID
event values; they do not independently prove the faulty normalized output.
The 0386 result is recorded at
[`result.md`](../../verify/wifi-ui-0386-20261220/result.md). 0386 is consumed;
0387 is the isolated correction.

## 2026-12-20 · 0385 Wi-Fi type-0 user-client result; display crop root cause

0389's ring established that the radio, SMMU/BME/MHI, association, DHCP and ARP
path passed, while the status icon remained hollow and type-0
`IO80211Interface::newUserClient()` was refused. 0385 changes only that
UI-facing contract: it creates a lifecycle-managed `IO80211APIUserClient` for
type 0, logs at most 64 external selector calls, and returns
`kIOReturnUnsupported` for selectors until their ABI is known. `en0 caps=0`
and the working network/radio path remain unchanged.

The candidate was built in an isolated copy of the exact 0388 DXB tree. The
new class and unique marker are present in the linked kernel; the strict
`-Wall -Wextra -Wformat=2 -Werror` stub check and existing PCI/WPA/join host
tests pass. Prelink was regenerated (13 kexts, 391,107 relocations, zero
unresolved symbols), and static validation proves all 10 kernel segments,
the RAMDisk segment, the ADT mapping, the CNTP NOP, the 588-byte command line,
and the Android boot-v4 wrapper. Of the 39 MARBLEFW entries, only
`prelink.rel` differs from 0388.

The one-shot image was
[`0385 result`](../../verify/wifi-ui-0385-20261220/result.md),
122,896,384 bytes, SHA-256
`66a1c5afd124bd2db73c47292f581c1fad85f1f9df39869d07ee57a348e8b81c`,
`marbletime=1797698666`. The image was launched once from Recovery on serial
`2aa26095`, and returned to Recovery
after the operator test. The ring identity matches and records ten successful
type-0 user-client opens, selector `0` calls, and bounded closes. Because the
selector remains unsupported and `en0 caps=0` remains unchanged, the status
icon stayed hollow. The network path still completed association, DHCP and ARP;
the two `leave`/`explicit link down` pairs are the existing `wifid` cleanup
sequence, not an involuntary link loss.

The same ring records a physical framebuffer of 1080x2400 but a presented
1125x2436 canvas. With display scale 3 this correctly produces the observed
375x812 logical viewport. The current no-scaling center copy removes 22/23
physical pixels from the left/right and 18 from the top/bottom, explaining
the keyboard edge clipping. 0385 is consumed and must not be relaunched.
Budgets are now Wi-Fi **90/120**, GPU **248/300**.

See [0385 criteria](../../verify/wifi-ui-0385-20261220/criteria.md),
[build record](../../verify/wifi-ui-0385-20261220/build.md),
[static preflight](../../verify/wifi-ui-0385-20261220/static-preflight.json),
and [launch result](../../verify/wifi-ui-0385-20261220/result.md).

## 2026-12-19 · 0387 Wi-Fi 修复候选已交接，等待操作者测试

基于 0386 匹配 ring，Wi-Fi 失败点仍是接口初始化前的 PCI Command guard
`EBUSY` 与 station control `ENOENT`；0386 未留下原始 PCI Command，不能反推是哪一位
被谁改动。0387 在 PCI Command 第 2 次及后续检查记录 raw before/after/action；
只在 BME 清零时恢复 MEM，BME active 或写后读回不符仍失败关闭。station driver
对 control 端点 `ENOENT/EAGAIN/EINTR` 最多重试 60 次、间隔 1 秒。改动提交
`08d79b0`，新增 host PCI 模型 6/6、WPA service 6 项及 join 14 项均 PASS。

Clang 19.1.7 生成 111-object Wi-Fi archive，未解析导入、重复定义、XNU 冲突均为 0；
XNU 8796.141.3 / DXB `663906528d1cd5ea8fde7de6f16de73db9511549` 完成链接并安装。
构建中发现集成树引用但未跟踪的 `marble_torch.c`，将其加入本地完整统一补丁；另在
构建专属 PATH 添加 Python 3.14 alias，使 `config_all` 后处理完成。未改动共享 DXB
开发树，也未推送。

0387 raw kernel `9386e0ada3a096c3c0e43dcb59b9e1fb5598e732f96a045a84f62ca45980af6e`，
CNTP 唯一位点 `0x584388` NOP 后为
`64a67e73d83aee7f17f584fb10968af43debe1aa51263342e9757afc81f2eef9`。针对该 kernel
重算 prelink：391,107 relocations、0 uncatchable、0 unresolved。首版静态参数比对
发现少了 `marbleglink=1 marblei2c=1`，在任何设备操作前作废并重建；最终镜像
`touch-gpu-wifi-audio-0387-20261219.img` 为 122,892,288 bytes，SHA-256
`5508b2685defa0b60e93bc9dcd0235f109f138d1f3366702dd2fbe41b0b7304d`，
`marbletime=1797617160`，boot line 588 bytes，含触摸 IRQ + GPU/Metal + Wi-Fi + 音频，
RAMDisk 39 entries / 91,997,932 bytes。Metal 重复安装 payload 省略，因为卷中已有内容。

0387 已按冻结判据做完一次 RAM-only `fastboot boot`：`Sending` / `Booting` 均 OKAY，
3.063 秒交接。当前等待操作者完成 UI/Wi-Fi 测试并返回 Recovery；新 ring 必须匹配
`marbletime=1797617160` 且计数高于预检。0387 不重跑；本轮预算已计 Wi-Fi **87/120**、
GPU **245/300**。
详见 [0387 criteria](../../verify/touch-gpu-wifi-audio-0387-20261219/criteria.md)、
[build record](../../verify/touch-gpu-wifi-audio-0387-20261219/build.md) 与
[static audit](../../verify/touch-gpu-wifi-audio-0387-20261219/static-preflight.json)、
[launch result](../../verify/touch-gpu-wifi-audio-0387-20261219/result.md)。

## 2026-12-18 · GT9916R GPIO/GIC 中断路径与 0384/0385 实机核验

FoXLinne 参考实现用 TLMM GPIO21、GIC SPI INTID 240、ISR 唤醒 worker；注册失败回到轮询。
独立分支 `touch/foxlinne-interrupt` 的 0384 只替换 GPIO 事件等待，保留 GENI SPI FIFO/PIO
和 Goodix/HID 路径，不引入 DMA/SMMU bypass。0384 实机交互中操作者报告触摸、GPU 等正常，
但 Wi-Fi 无法连接、声音启动慢且偏小。

0385 保留 0384 内核，改为 `sweetwpa=1`，安装 `-12 dB` MarbleAudio HAL，并把
`marbleadspdelay` 降为 3000 ms。镜像 SHA-256
`5d8fa4806352d00083a9d2e45e688727fe87c47d0713ce89d4802cc4d7f3280a`，
`marbletime=1797600519`。一次 RAM-only 启动后操作者报告 `launchd_cache_loader`
panic并重启回 Recovery。身份匹配 ring 显示 WPA 与 HAL 的 VFS staging 错误码均为 0，
但 WPA loader shim 实际仅 50,904 B；这是未签名的 Metal-probe 版本，复现了既有
`platform binary` 校验失败。0385 不重跑；下一构建必须嵌入完整、签名身份为
`com.apple.launchd_cache_loader` 的当前 station shim。预算 Wi-Fi 85/120、GPU 243/300。
详见 [0385 判据](../../verify/touch-gpu-wifi-audio-0385-20261218/criteria.md)、
[0385 实测](../../verify/touch-gpu-wifi-audio-0385-20261218/result.md) 与
[触摸中断交接](../handoff/touch-gic-interrupt-2026-12-18.md)。

0386 修正构建链：把离线 unified patch 放在 DXB 对 XNU 构建文件改写之前应用，
并启用 `MARBLE_XNU_IOS_TARGET=1`。Wi-Fi loader shim 为 69,568 B，签名身份正确，
其精确字节唯一嵌入新内核；重新生成匹配 prelink，完成触摸/GPU/Wi-Fi/音频组合镜像。
镜像 SHA-256 `401ec10bdb53cb5da827f59ea588971ebc02248628a16fbf5cd7ac0c41b0771b`，
`marbletime=1797608617`。冻结判据并做 Recovery/HFS/ring 复核后，按授权只执行一次
RAM-only `fastboot boot`；`Sending`、`Booting` 均 OKAY，2.975 秒交接。操作者报告 Wi-Fi 打不开，
设备回 Recovery。新 ring `total=411398/seq=1688` 身份匹配。WPA supervisor 启动后，
`driver_sheng` 打开 `en0` 控制口得到 `ENOENT`（行795），未添加接口；内核 runtime 在
SMMU commit 的 step 1 以 `errno=16` 失败关闭（行1454–1455）。源码显示该步是在读取 SMMU
ID/route/context 前复查 endpoint blocked 条件；要求 PCI Command memory decode 开、BME 关。
首次 runtime guard 已过、第二次未过，但镜像没有记录原始 PCI Command 值，故具体哪一位变化及
写入者未定。没有 control endpoint、en0 up、固件/MHI、扫描、关联或 DHCP 证据；这不是 WPA 密码
或 Metal 已被关闭的证据。此次遗漏是把 host/staging pass 当成 runtime readiness，没有先要求
PCI Command 双点 witness 与 control endpoint/en0 初始化通过。先做本地定位，不重跑 0386；
新候选需新判据和新的单次启动授权。预算 Wi-Fi 86/120、GPU 244/300。详见
[0386 判据](../../verify/touch-gpu-wifi-audio-0386-20261218/criteria.md)、
[本地构建记录](../../verify/touch-gpu-wifi-audio-0386-20261218/build.md) 与
[启动记录](../../verify/touch-gpu-wifi-audio-0386-20261218/result.md)。

## 2026-12-18 · 0383 Q 实机确认 FairPlayIOKit 零匹配

按冻结判据仅执行一次 RAM-only `fastboot boot`，镜像身份 `marbletime=1797571862`，SHA-256
`cca284ea677ae2b5ae26f33d0ceaf33ddc22fcdc3797f4d9ae8621376645383e`。新 ring `total=355956`、
`seq=292`，身份匹配且未环绕；LD1 有 30 个 actor（1 个 lockdownd、29 个 H2），无 limit/drop。
29 个 H2 生命周期每次都查询 `com_apple_driver_FairPlayIOKit`，29 次均 `0 found`，继而 `exit(0)`；
H2 的 req/rep 计数全为零。lockdownd 1203 客户端发送 1 次，H2 未出队/复制，未发送 1303。
结果强力支持缺少匹配服务是 H2 在请求前退出的直接门槛。

GPU/Metal 关闭且 GPU 计数为零时，USB 仍有 5 个本地连接、`tosvc=1189` B、
`fromsvc=0`、`usb_in=0`；不支持 Metal 导致 USB 无回复。采集时设备已回 Recovery，
本轮没有确定其返回 Recovery 的触发原因。Q 不重跑；不直接补入 Apple kext，先做本地安全性分析。
详见 [Q 实测](../../verify/native-metal-0383-20261218-q/result.md)。

## 2026-12-18 · 0383 Q 本地准备 IOKit 服务匹配诊断（启动前记录）

0382 P 后的静态路径分析发现同版 `fairplayd.H2` 查询 `com_apple_driver_FairPlayIOKit`。0382 P 的
20H392 预链接清单不含该 kext；iPhone X 原版 20H392 kernelcache 含它，参考 I/O Registry 记录有 active 实例。
离线模拟在合成空匹配时返回 0，但所有外部依赖结果均为 stub，不能当作实机结论。

0382 内核已有按进程名筛选的 `marbleiolog`，因此 Q 仅启用 `marbleiolog=fairplayd.H2`，沿用 P 内核/预链接，
并关闭 GPU/Metal。镜像 SHA-256 `cca284ea677ae2b5ae26f33d0ceaf33ddc22fcdc3797f4d9ae8621376645383e`，
`marbletime=1797571862`，512 B 参数，RAMDisk 30 文件。该段仅记录启动前的本地准备状态；
实机结果见上节。
见 [Q 本地结果](../../verify/native-metal-0383-20261218-q/local-result.md)及
[冻结判据](../../verify/native-metal-0383-20261218-q/criteria.md)。

## 2026-12-16 · 0382 P 请求已发送，H2 在处理之前退出

22:09:07 已授权一次 RAM 启动；操作者报告没有信任提示并手动回 Recovery，22:18 回收日志。
`marbletime=1797416673`，有效窗口 509086 B、seq=404。lockdownd 的 1203 经 ph=8/1/2/3 成功发送后等待。
40 个 H2 生命周期的 req/rep 四项均为 0，全部以同一个 libc exit 封装、rv=0 退出。
三轮采样的 lockdownd 主线程栈一致；17 个 USB 本地连接累计写入 4947 B、回复为 0。
退出寄存器没有定位到 H2 内部决策，继续本地分析，暂不追加开机。
见 [P 实测](../../verify/native-metal-0382-20261216-p/result.md)。

## 0. 一页速览

| 日期 | 那一刻 |
|---|---|
| 2026-10-21 15:58 | 提问：「红米 Note 12 系列能刷 iOS 吗？」回答是不可能 |
| 2026-10-21 23:19 | 屏幕打出 `X2 RAMDISK: userland alive` |
| 2026-10-22 10:39 | UFS 设备醒了，XNU 读出分区表 |
| 2026-10-23 01:05 | Apple logo + 进度条：iOS 在引导 |
| 2026-10-23 10:21 | 进 Setup |
| 2026-10-23 15:11 | 进桌面 |
| 2026-10-27 17:24 | 8 核开起来（在音频攻坚中间顺手做的） |
| 2026-10-30 | 按键直驱真能震；触感接系统这条线暂停 |
| 2026-11-02 | 音频数据面打通 |
| 2026-11-03 | mediaserverd 来 open 我们的壳 |
| 2026-11-07 | 图内容判死；GPU 转冻结 |
| 2026-11-15 | 定位到功放没有 TDM 时钟；声音仍未证明 |
| 2026-11-20 | 引入 FoXLinne marble 参考；Wi-Fi 优先，GPU 第二 |
| 2026-11-20 23:12 | Wi-Fi 第 74 轮只读 handoff 通过：QCA6490/PCIe0 交接后保持关闭；未验证端点 |
| 2026-11-23 18:58 | 0301 仅 PCIe 镜像冻结；后来取消，未执行第 75 轮 |
| 2026-11-28 | 0302/0303 接入 Wi-Fi 板级诊断启动路径；完整内核与实机运行待完成 |
| 2026-12-01 | Wi-Fi 构建改到本地受控入口，公共 CI 只出普通内核 |
| 2026-12-03 | 第 78 轮诊断确认 QCA6490 MSI 为 32-bit（`raw=0x10a7005`），定位并移除多余的 `msi-32bit` 拦截 |

---

## 1. 2026-10-21 · 从一句「不可能」到 userland alive

- 15:58 提问；得到的回答是**不可能**：iOS 不开源、Secure Boot、SHSH 签名、Secure Enclave，只认 A 系列芯片。
- 16:05 决定动手：换了 12+1TB 之后，原来那台 16+256 空出来做研究机；先备份，再适配 XNU、提取 IPSW。
- 18:14 路线定为 **shim + CPU 软件渲染**；UEFI + Vulkan 接管 Metal 那条更难，暂缓。
- 18:34 本地工作目录建立。
- 18:41–19:02 采集设备事实（公开内核树没有设备 DTS，地址从真机 live FDT 取）；设备进 fastboot。
- 19:05 第一次 shim 上机：屏幕乱码、字体倾斜不可读、有斜条纹，先红页后蓝页，然后重启。
- 19:09 修复版 shim 的诊断画面拍到了：`MMFR0.tg16=1`（16 KB 页）、boot CPU = Cortex-A510（MIDR `0x410FD463`）、GICv3 + VTIMER INTID 27（30 次中断）、SGI1（10 次）、framebuffer `0xb8000000` + stride **4320**。同一条结论：`CNTP_CTL_EL0` 在 EL1 不可用，XNU 只能走 CNTV。
- 19:18–19:25 建仓、走 SSH key 推送。
- 19:31 **CI run #1 开始**并成功；19:51 下载产物 `kernel.development.marble`（17,206,056 B）。本机磁盘不够，所以内核构建从第一天就交给 Actions。
- 22:55–23:13 X1：XNU 早期 console 正常，依次打出 `zone_init`、`VM bootstrap done: 85 maps`、OSLog/Firehose、`mig_table_max_displ`、`mach_kobj_count`、`kdp_core zlib memory 0x8000`。
  - 23:00 那次 panic 是 `Undefined kernel instruction`，pc=`0xfffffe0007491348` instr=`d51be220` —— 就是 `fiq_context_init` 里的 `msr CNTP_CTL_EL0, x8`，NOP 掉之后继续。
  - 23:13 终点是 `bsd_init` 找不到 root media → 写 `boot-picker-bringup-reason` 到 NVRAM 失败（marble 无 NVRAM）→ `waitForService("IODTNVRAM")` 永久等待。这是无 root 时的**预期停点**，不是 panic。
- 23:16 改试 ramdisk。**23:19 屏幕打出 `X2 RAMDISK: userland alive`**：16 MB HFS+ 最小根由 shim 以 `rd=md0` 直接带进内存，里面只有一个静态编译的 `/sbin/launchd`（34 KB），它完成了 `open("/dev/console")` + `write()`。**此时 UFS 还没醒**——这一步完全不碰磁盘。

## 2. 2026-10-22 · UFS 醒过来，以及 marker 门的由来

- 09:59 提出问题：XNU 不识别 UFS 怎么办。
- 10:09 `MARBLE UFS: command 0x00 failed: ocs 0x0 upiu 0x21 response 0x1 status 0x2` + panic。
- 10:39 **UFS 设备唤醒打通**：ABL 交接时设备处于掉电，普通 LUN 的 START STOP 无效，必须向 **W-LUN `0xD0`** 发 `START STOP UNIT`（`cdb[4]=0x10`）。之后 INQ / TUR / CAP / READ / GPT 全部成功：SAMSUNG KLUEG8UHGC-B0E1、4 KiB 块、约 256 GB。
- 10:48–11:10 取内核产物、进 recovery、确认 TWRP 能解密 data。
- 13:26–16:10 备份方案与 SSD 折腾：`tar` 报 short write，磁盘 307 GB 写满。
- 18:58–22:53 文件级备份完成：core 5.03 GiB、appdata 32.50 GiB、media 90.93 GiB、APK 21.15 GiB（22:53 完成，首头 + EOA 校验通过）。
- 23:02 开始向 userdata 尾部写 iOS root；23:42 Mac 死机重启；23:48 / 23:51 取回 `xnu-buildtree` 与 `xnu-kernel`。
- 同一天发现 **0082 的 hunk 行号写成 496（应为 663）导致 CI 静默跳过补丁** —— 这就是 marker 门的起点：每个补丁自带一条 printf 字面量，补丁没打上时红的是 CI，不是一次开机。
- XNU 读 UFS 实测通过：
  ```
  MARBLE UFS: "userdata" on LUN 0: first block 0x2f6a00, 229581 MiB, read-only
  BSD root: ufsroot0, major 1, minor 0
  ```
  整块 userdata 是 metadata-encrypted f2fs，`hfs_ValidateHFSPLusVolumeHeader: unknown Volume Signature : 3030` 是预期。
- 注意 `marble_usb_probe()` 挂在 `marble_ufs_init()` 末尾，读 marble（SM7150）的 GCC USB GDSC 在 marble 上 data abort，测试期用 `marbleusb=0 marblekeys=0 marbletouch=0` 关掉未适配驱动。

## 3. 2026-10-23 · 一天之内：引导界面 → Setup → 桌面

- 00:01 内核与镜像打包完成（0082 字符串齐全、CNTP NOP、payload + shim），尾部写入进行到 4/16 块（1 GiB × 16 块）。
- 00:21–00:45 `XNU did not boot`、进 recovery、进度条滚了然后炸。
- **01:05 屏幕上出现 Apple logo + 进度条** —— `launchd_cache_loader` 过了，launchd 已经在跑用户态引导，不再是内核 panic 屏。
- 02:05–02:07 日志确认：launchd `Early boot complete. Continuing system boot.`、SpringBoard（pid 26）与 backboardd（57）都在运行、framebuffer 交换计数 19.4 万次。停在进度条的原因是等不到系统信号：
  | 缺口 | 日志证据 |
  |---|---|
  | 没有真正的 preboot 卷 | `libbignition: preboot: failed to get preboot device: 25`、`No cookie: /private/preboot/…/.roots-installed` |
  | 没有独立数据卷 | `mount: data volume missing, but not required in env: 0`，`/private/var` 直接落在根 HFS 上 |
  | 无 SEP / 数据保护 | `init_data_protection: No SEP present`、`MKB_INIT: NO CPROTECT` |
  | 前台会话设置失败 | `UMD_INIT: FAILED to Set Foreground ID + multiuser in commpage successfully` |
  | 无 GPU 加速 | backboardd 反复 `IOAcceleratorES -> 0 found` |
  | 无基带 / 蓝牙 / SEP 守护进程 | CommCenter、bluetoothd、fairplayd.H2 秒退，launchd 把它们丢进 crash-loop（`Too many corpses`） |
- 08:44 定策：绕过 `datamigrator`，把激活页面调出来走过场、什么都不做。
- 09:43–10:04 重取镜像、分块重写尾部（标准速度 20–30 MB/s）。
- **10:21 「成了，进 setup 了」** —— 首次进 Setup。随后开始修触摸：这台是 **Goodix GT9916R over SPI**（`spi@990000`、15 MHz、CS0；复位 GPIO20、中断 GPIO21、TLMM 基址 `0xF000000`；供电 PM8350C L2 iovdd 1.8V + L9 avdd），而现成驱动是 marble 的 GT9896 over I2C @0x5d / SE7 —— 总线、协议、电源、引脚全不一样，改常量救不了，只能新写一段。
- 14:40–14:46 Setup 里触摸可用，能设语言与地区；到快读开始页点手动设置后触摸没反应，锁屏正常。
- **15:11 「进桌面了，但是没有壁纸，锁屏时钟是红色的」** —— `SetupDone` 生效，用户态彻底过了 Setup。壁纸空白与红色锁屏时钟归到 WallpaperKit / 颜色管线（还没有 GPU 合成），不影响使用。
- 15:22 触摸可用但响应偏慢；音量- 无效 → 转去修 USB。
- 傍晚起 ADSP 线开工：LPASS/WCD938x 只读探针 → AOP command DB → 走 TZ PAS 装载与释放 ADSP → 最小 GLINK/GPR 客户端 → 通过 q6prm 投 LPASS。

## 4. 2026-10-24 · 厂商图打开，功放第一次被摸

- 08:18 起继续音频：打开厂商自己的 AudioReach 播放图、往里灌 1 kHz、开始碰功放 I2C。
- 12:20 `status-log.md` 开始按轮次记录（此前的历史就是上面三节）。
- 13:24–14:18 带外 SHM_MAP 语义确认、recovery 直读。
- 19:50–20:18 两次关键纠错：SPMI 基址是错的；**arbiter 是 v7 布局，我们一直按 v5 读**。
- 20:54 run39 panic：另一个 EE 的 chnls 槽会外部中止。
- 21:30 run41：**时钟通了，触觉寄存器全部落地** —— 第一次真的驱动 HAP520 引擎。
- 23:20–23:55 hBoost 修好；GENI 卡在 SE15 时钟 → 引脚功能 → 收到 NACK → 复位正常，随后内核 OOM panic。

## 5. 2026-10-25 · I2C 打通，多核仍是已知 bug

- 00:05 **I2C 打通**，两颗功放读到 `0x2032`；00:15 功放初始化全部完成。
- 00:40 记下「CI 会静默跳过冲突的 patch」。
- 01:05 质疑 shim 只给 iOS 分配 4 GB RAM —— 用户空间很卡。
- 09:2x–13:1x SMMU 一条路走到底：物理地址是真的但地址选错 → vendor 抓包 + FDT 把数据面讲清楚 → run64 低区 PA 被 APM 接受 → SMR 越界读 → SID `0x1800` 本身 → NS 写不进 S2CR.BYPASS → CB6 的 CBAR 写不了（hypervisor 拥有 CB0..51）。
- 10:02 震动后 panic；13:49 按键有震动、但没显示 GUI。
- **13:53 「多核会panic，这是个还没修的bug」** —— `cpus=8` 当时必 panic。
- 14:1x **再次**进到 GUI（Siri 欢迎页）——首次是 10-23；随后又是 io_submap 撑爆。
- 14:05 记下用户态的一堆毛病：密码明明是空的仍要求输入、部分软件打不开。
- 15:2x **run93：根因是 `DATA_BUFFER` 的地址语义，不是 SMMU**。

## 6. 2026-10-26 · SMMU 配好，数据面仍无回应

- 13:0x sACR 假设被证伪，但顺带解决了 CBAR；13:1x **SMMU 配好（重大进展）**，数据面仍无回应。
- 13:3x mask 形式的 SMR 硬件拒绝；13:4x io_submap 又耗尽（这次连 16 KiB 都要不到）。
- 13:5x run84：震动真机确认；CB 页假设被推翻；电池字段错位。
- 18:02–18:32 构建完成；23:08 成了（`pmap_assert_free` 那两轮之后）。

## 7. 2026-10-27 · 八核开起来（顺手），触感接系统开工

- 01:02 「这一套下来，离接入系统发出声音还有多远？」
- 08:48 在教室上课，要求生成的 wav 响度不要太大。
- 11:48 「想要发出声音咋就这么难」→ 把问题整理去问外部模型。
- 16:34 「记得打印调度信息勘错，别开了4core就是一核有难三核围观」
- 17:13 「核心全开试试？」→ 17:24 「8核优化先做一下吧，之前开4核开机速度1分左右，8核反而更慢了」
  ⇒ **GICR stride 改成运行时可配（marble 是 `0x40000`，XNU 默认 `0x20000`）、ADT 里放八个核，8/8 起来**。这是在音频攻坚中间顺手做的。
- 18:54 设备在 GUI 界面但操作卡 —— CPU 软件渲染的瓶颈，且 CPU 一点都不热。
- 19:53 进系统后会自己息屏、注销一下才能用；滑动有时没反应。
- 20:34 「你看看震动能不能接入系统，声音不要了至少震动要有吧」⇒ 触感接系统这条线从这里开始。
- 22:25 电池拔下充电器仍显示充电、电量不更新；关机像没关，屏幕中间一个不转的圈。

## 8. 2026-10-28 · 按键与开机震动正常

- 09:07 电池没反应了；关机成了。
- 10:08 转回震动。
- 12:11 「iPhone 的铃声不是自带震动吗？我在设置里播放没感觉到，**但是按键震动和开机震动正常了**」。
- 12:50 marble 的铃声界面没有震动选项（iPhone X 有）。
- 15:19 设置里「声音」点进去变成「声音与触感」，键盘反馈多了触感选项。
- 17:58 这个会话到此结束，之后换客户端继续（这也是 `status-log.md` 前后风格不一致的原因之一）。

## 9. 2026-10-29 → 11-01

- 10-29 10:13 「还有 8 核 CPU 呢？issue 里有提到吗？没有的话也加进去」。
- 10-29 `hfs: reject invalid mangled` —— HFS `cat_desc` 损坏那条修复的前置。
- 10-30 触感内核侧收口（见下节）；GPU 第一次探针结果（19:00）。
- 10-31 → 11-01 GPU：GMU 固件解码、CM3 释放标记、ABL 交接快照；11-01 写 GPU 交接文档。

## 10. 2026-10-30 · 震动：输出侧解决，系统侧暂停

- AP 侧 SPMI 直驱 PMIC HAP520，**44/44 次有震感**、震感与设置一致 ⇒ 输出侧不再是问题。
- 同一轮修掉 SpringBoard 的 TCC 崩溃：给 `SpringBoard.app/Info.plist` 补 16 个 usage 键（39→55）。
- 剩下的在用户态：UIKit / CoreHaptics 的请求被 `backboardd` 的 gate 拦下，内核各路径看不到 IPC ⇒ 这条线暂停。
- 约束不变：只允许 `fastboot boot`；不得用坐标 / selector / 内核定时器模拟脉冲。

## 11. 2026-11-02 · 音频数据面打通

- 主因不是厂商那 18 KB 校准，而是 cb5 阶段 1 页表叶子 `0x701` 的 `AP=[7:6]=00`（特权访问专用）：DSP 非特权读 `0x1ffe8000` 被 SMMU 终止，于是 `DATA_BUFFER` 一声不响。
- 放到 `0x7c1`（`marbles1ap=3`）之后 `done status=0` 回来、槽位归还与 ping-pong 一致、1200 个 buffer 跑完并正常复位，全程没有新故障位。

## 12. 2026-11-03 · mediaserverd 来 open 我们的壳

- `ring-ep.txt` 里 pid 28 打开我们发的 `AppleAOPAudioUserClient` 并调了 selector 0（`method_Open`）；`IOAudio2DeviceUserClient` 也被 open。
- 线上格式在本机 `libar-gsl.so` 上逐条反汇编复验：记录头 16 B、OOB 包结构、正文 ≤256 走带内、`property_flag = 1 << (mem_pool_id − 1)`。
- SHM 映射的高 32 位不是地址而是 **stream index**；发对之后不再挂总线。

## 13. 2026-11-04 → 11-06

- 11-04 注册 V0–V4 等仪器。
- 11-05 带外 `SET_CFG` 的 E–N 十轮把地址、传输、长度、正文字节逐格排除；N1 的哨兵 `0xa5a5` 证明之前那些 `err=0` 是「没人写过」；run 387 复盘（0261 被 CI 跳过，代价是一次 CI 红、零次开机）。同一天 **Wi-Fi 决定暂缓**、**基带开线**（先做零开机普查）。
- 11-06 TDM 时钟轴（boots 33-36）：`0x204` 投票位置对称性；clamp 到最大 −0.27 dBFS 仍无声；看门狗把等待路径上的 `marblebufs` 截到 120。

## 14. 2026-11-07 · 图内容判死，GPU 冻结

- 图生成轴离线关闭：2960 = 当代四个 key；旧的 2724 属上一代且自身索引越界 4 B，由它得出的一切结论作废。
- 逐字 dump 两次推翻「图里缺 DEC/CNV」——被接受的 `g_graph_vp_wr` 同时有 WR 与硬件段，真正缺的是 `PCM_DEC 0x40bf` + `PCM_CNV 0x40c0`。
- 856 B A 形式（+DEC/CNV）能开、能起、能推 120 帧，DSP 归还缓冲，**人耳三次都没听到**；`EOS_RENDERED` 在收包仪器被证明活着的前提下从未到达。
- GPU 线转冻结：kgsl-smmu 的 CB 页一碰整机挂死，CX 域电源无法真正打通；绝不主动 collapse GPU。

## 15. 2026-11-08 · 功放两处真实缺陷修好，音频暂停

- 描述符隔离修掉 AP 覆盖 PCM 缓冲的写入路径。
- 0290：正常初始化不再执行诊断复位，RESET 保持 1/1、两颗可读。
- 0291：寄存器地址与 16 位值放进一条三字节 WRITE，两颗实际 reg4/reg5 从 `4003`/`38` 变成表值 `b440`/`05a9`，PWDN/AMPPD/HMUTE 清除。
- 同一 856 B 图 open/start=0、120 tone / 121 DONE、正常复位无 panic —— 这是控制/缓冲归还层证据，**不是末端渲染或出声证明**。

## 16. 2026-11-10 → 11-15 · 从 HAL 捕获到功放没有时钟

- 11-10 音频按用户要求重开，只做离线 capture-only HAL：0292 的节点只入 ring、统计、覆盖旧帧，**不接 DSP/TDM/功放**，也不改任何硬件增益。
- 11-12 HAL 捕获镜像验收；只读重取设备当前 HFS 卷头、catalog 与原插件，核对通过（`free=748380` 块、additional allocation=0）。
- 11-13 第 69 枪取得 524288 帧、500234 非静音帧、peak 32768 ⇒ 只证明**入流**；第 70 枪 HAL → AudioReach 连续流 `attempted/sent/done = 30/30/30`、reject/fault=0、六条 open…unmap 控制应答全 0，安全 teardown 通过。
- 11-14 第 71 枪免费 R1：身份成立但 HAL 全静音，流以 0/0/0 teardown ⇒ 不是电声负读数。第 72 枪**有效无声**：两颗 AW88266 的 profile/ID/vol 都对，清 PWDN 后 `SYSST=0`、PLL 全 0，安全门在任何 period 提交前拒绝并双关断 ⇒ **功放没有 TDM 时钟**。
- 11-15 0297 只在 `marblelisten=1` 按厂商顺序于图 OPEN 前 request `0x204@12.288MHz attr4 root0`；第 73 枪判为 **PRM 回包解析失配**：应答是 `0x02001002` + `param=0x0800102c`，而 0297 在等 BASIC_RSP `0x02001005`，5 秒 timeout 后安全门不 OPEN、不碰功放、不发 PCM，UNMAP=0 ⇒ 不能判 PRM 接受/拒绝。0298 已离线修好绑定（adapter 56 项含错 opcode/错 param 负对照、功放 10 场景、全 S16 136656 断言、全链 applied 239 通过），**尚无完整内核 / 镜像 / 开机**。

---


## 17. 文档里此前没写的几条（截至 2026-11-18，按设备侧观测记录）

这三条在仓库里没有对应的收口记录，先记在这里，后续有证据再补链接。

- **电池：基本实现。** 充电状态靠**电流的正负号**判定（本机实现为**电流为负 = 充电、为正 = 放电**，见 0193 补丁），
  不再靠某个布尔位；capacity / vbat / temp 按正确单位展示。
  仓库侧最后一条记录还是 11-08 的「字段待校准」，说明这一步做完没写回文档。
- **关机：已解决。** userland 的关机会真正执行**关闭电源**的操作，不再是
  「像没关又像关了、屏幕中间一个不转的圈」。10-27 那次 `CPU 1 caller Halt/Restart`
  看门狗超时是当时未收口的状态。
- **8 核：可用，代价是发热偏大。** 不是「一开就炸」了，但热是真实成本。
- **`空密码仍要求输入`归类为用户态 bug**（10-25 14:05 记录的那批毛病之一），
  不是安全层没关，也不是缺服务。
- **f2fs 与尾部 root 的重叠仍然没有界定，而研究机日常还要开 Android**
  ⇒ 这不是理论风险：安卓写满就会吃掉 root。目前没有任何机制阻止它，
  只有事后发现（重读 HFS+ 卷头签名与 free 块数）。详见
  `../../../docs/08-dual-boot-plan.md` §2。

## 18. 2026-11-20 · 引入 FoXLinne marble 参考，Wi-Fi 优先

- 固定拉取 `FoXLinne/UniXNU_marble` main
  `7a0d68fff2557f12be9f8c47f618fd332b7a3e67`。其 Wi-Fi 有
  QCA6490 PCIe、SMMU/MHI/ath11k、WPA2 与 DHCP 真机证据；GPU 有
  submit/retire 和桌面/锁屏证据，但 Safari、渲染正确性、流畅度与稳定性仍未完成。
- 用户决定 Wi-Fi 与 GPU 都移植，先做 Wi-Fi。iOS 18 / XNU 11417 的 Apple ABI
  不直接覆盖 iOS 16 / XNU 8796；先抽取相同硬件的板级与传输层。
- 0299 第一阶段为 `marblewifi=1` 纯只读 GCC/TLMM handoff survey：
  只映实际使用的四个 4 KiB 页，不投电源、不写 GPIO/PHY/PCIe、不做 DMA。
  实际源码主机模型、三文件补丁重放及三条全链等价检查通过。
- **11-20 23:12，Wi-Fi 第 1 轮 / 总第 74 轮**：`marbletime=1795187571`，raw 窗口匹配；
  唯一只读 marker 为 `readonly=1 stage=1 gdsc=0x22f001 halted=0x17f wlan=0 perst=0`。
  PCIe/上电 marker 为 0，GLINK/I2C/GPU/GMU/panic 均为 0。结论是
  **QCA6490/PCIe0 在 ABL/TWRP 交接后保持关闭**，只读页映射未引发 panic；
  **没有验证 PCIe 链路、端点或 Wi-Fi**。证据在 `verify/wifi-boot74/`。
- 0300 移植 QCA6490 上电、PCIe Gen2 ×1 链路与端点身份，只构建未上机；
  0301 修正 TCS IRQ 窗口与 C 接口。**11-23 18:58 冻结了第 75 轮镜像
  （`marbletime=1795431511`），但没有执行**；随后 0302 改为整机集成路线，0301 镜像只作历史对照。

## 19. 2026-11-28 · Wi-Fi DMA/SMMU 核心离线接入

- 0302 把 ath11k/manifest 编出的 109 个无线栈对象、`amss.bin` / `board-2.bin` /
  `m3.bin` / `regdb.bin`、DMA 路由规划和 128 MiB S1 表生成打进同一个可重定位内核对象；
  Clang 19 通过，缺失导入、重复定义、XNU 符号冲突均为 0。
- bundle 增加受 owner 约束的 SMMU 配置流程和 DMA arena：19 个场景与 1024 次
  allocator 迭代通过。参考联网记录证实 `ATOSNS=1` 不等于 DMA 不可用；
  ATS 不支持与 ATS 自检失败分别处理。
- 0303 在源码接入 runtime boot hook，并加入 wired DMA、SMMU 路由检查、MSI
  状态轮询及 MHI 固件启动代码。候选取 `IDR1` 合法范围与本启动路径准入列表的交集
  （目前只准 CB74），被占用则停止，不扫描陌生 bank。固件传输的完成记录与配置读回
  分开。提交 `f38b80a` 收录源码；0303d 对象早于最后的 SMMU 固定位读回修正，
  尚无完整内核、镜像或设备操作，仍 74/120。详见
  [Wi-Fi 移植记录](../handoff/wifi-foxlinne-port.md) 与
  [构建与交接](../handoff/wifi-ci-handoff.md)。

## 20. 当前仍未解决的（2026-11-28）

- 声音：末端渲染从未被证明；音频暂停在 73/120，0298 只完成离线验证。
- Wi-Fi：端点识别仅有主机模型证据；0303 已接入诊断启动源码，仍待完整构建及实机验证，不代表 SMMU、DMA、固件或联网已通。
- 图形：每个像素仍是 CPU 算的；FoXLinne 的上游 GPU 实现可参考，但 iOS 16 适配未开始。
- 触感：按键直驱能震，系统层面（UIKit / CoreHaptics → backboardd）未接入。
- 用户态：缺 preboot 卷、独立数据卷、SEP、前台会话；部分 App 看门狗超时；空密码仍要求输入。
- 存储：f2fs 与尾部 root 的重叠没有界定，研究机仍要开 Android，写满会覆盖 root。
- 基带：未开实验，先决门是 306 MB `mpss_region`。

## 21. 2026-12-01 · Wi-Fi 构建改到本地受控入口

- **切换起点：2026-12-01（第 75 次设备轮之前）**。从这天起，含 Wi-Fi/厂商固件的完整内核不再经公共 Actions 编译或分发，改走本机受控入口；普通内核 CI 仍保留。
- 撤下尚未推送的公共 `wifi` job，`xnu.yml` 仍只出普通内核。原 job 会在第二遍
  DXB 重跑 staging 时被 `0019` 拒绝；`nm | grep -q` 在 `pipefail` 下可误判符号缺失；
  若 job 跑通会把含固件的内核放进公共仓的 artifact（不是私有分发）。
- 改为受控本地入口 `scripts/build_wifi_dxb.sh <plain-kernel> <new-out-dir>`：复用入参
  的普通 XNU 8796 MARBLE 内核做符号审计，单遍 DXB 在补丁应用后、编内核前 stage，
  读完 `nm` 全量输出再判符号，产物是 `<new-output-dir>/kernel.wifi`（原始 Mach-O，
  不是启动镜像）。
- 本轮只收尾源码、构建入口和文档：没有完整链接、没有设备操作；
  仍 74/120，第 75 次未用。
  细节见 [Wi-Fi 构建与交接](../handoff/wifi-ci-handoff.md)。

## 22. 2026-12-01 · Wi-Fi 完整 XNU 内核本地链接完成

- 使用当前源码通过 `scripts/build_wifi_dxb.sh` 完成单遍 DXB 构建。复用已有的
  XNU `8796.141.3` tag 浅克隆作为本地只读克隆源，避免再次下载完整历史；链接树最终
  checkout 为 `1b191cb58250d0705d8a51287127505aa4bc0789`，DXB revision 为
  `663906528d1cd5ea8fde7de6f16de73db9511549`。
- 构建环境：NDK Clang 19.0.1、KDK 13.5（22G74）、macOS SDK 14.0。最终
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-03/kernel.wifi` 为
  31,368,664-byte arm64 Mach-O；构建门确认三个 Wi-Fi 入口符号及 runtime/handoff/
  PCIe/SMMU marker。过时的 `0172-marble-shm-plain-physical.patch` 按既有例外规则跳过，
  已由后续 Glink 补丁取代；未见其他项目补丁跳过。
- 该产物仍是 raw kernel，不是启动镜像。本轮没有 CNTP 修补、镜像打包、回归、设备访问
  或推送；开机预算仍 74/120，第 75 次未使用。下一步是对内核副本修 CNTP、打包并完成
  本地开机门，之后再考虑设备验证。

## 23. 2026-12-01 · Wi-Fi 0303 镜像完成并执行第 75 次

- 对本地链接的 `kernel.wifi` 副本执行 CNTP_CTL_EL0 唯一指令修补：原始内核中
  `28e21bd5` 恰好 1 处，候选副本中为 0 处，修补偏移 `0x10be348`。
- 使用当前 ADT、ADSP 固件 blob 和 shim 生成
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-0303-candidate-20261201/wifi-0303-20261201.img`，
  产物为 65,122,304-byte Android boot image。payload 中 boot-args 435 bytes，
  `marbletime=1796120360`、`marblewifi=3`；触摸、ADSP、GLINK、GPU 均关闭，
  `marblereboot=1` 保留用于日志轮。
- 镜像开机前静态门确认 payload 尾部逐字节匹配、Wi-Fi runtime/handoff/PCIe/SMMU markers
  在位，三个 Wi-Fi 入口符号存在。随后只执行一次 `fastboot boot`（第 75 次）：设备无内核
  panic 并启动到用户态；触摸按隔离配置关闭，Wi-Fi 识别出 QCA6490/PCIe 端点后，在旧 MSI
  32-vector 预检处以 `errno=45`（`ENOTSUP`）退出，尚未进入 SMMU 配置或 DMA。
- 第 75 次后预算为 **75/120**。镜像不再是新候选；未继续启动，也未推送。详见下节的 MSI
  fallback 修正及新内核链接记录。

## 24. 2026-12-02 · MSI fallback 修正后的完整内核链接

- 第 75 次旧 0303 镜像（2026-12-01）识别 QCA6490/PCIe 端点且没有内核 panic；runtime
  因本地 32-vector MSI 预检错误拒绝端点，`errno=45`（`ENOTSUP`），停止在 SMMU/DMA 前。
- `marble_wifi_runtime.c` 改为检查合法的 64-bit MSI capability、记录 `msi-cap`，让 ath11k
  后端自行尝试 32-vector → 单 vector fallback。改动的 `-Werror -fsyntax-only` 通过。
- 使用普通 0301 kernel（SHA-256 与前次已通过的 bundle report 一致）作符号审计输入；
  bundle 109 对象、缺失导入/重复定义/XNU 符号冲突均为 0。通过受控入口完成单遍 DXB/XNU
  链接，XNU `8796.141.3` commit `1b191cb58250d0705d8a51287127505aa4bc0789`，DXB
  `663906528d1cd5ea8fde7de6f16de73db9511549`，Clang 19.0.1、KDK 13.5、SDK 14.0。
- 新 raw kernel 为
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-08/kernel.wifi`，31,352,280 bytes，
  arm64 Mach-O，SHA-256 `ff17c1087de6c3c9c5423cc154cf8b8db89a9057576a8da4859dac531b2c646d`；
  三个 Wi-Fi 入口符号及 runtime/handoff/PCIe/MSI marker 均在位。旧镜像含修正前 MSI 逻辑，
  已于第 75 次使用，不能复用；新镜像尚未生成。
- 本轮未连接设备、未启动新内核、未推送；预算保持 **75/120**。下一步只做新 raw kernel 的
  CNTP 副本修补、镜像打包及本地静态门；完成后再请用户连接设备。

## 25. 2026-12-02 · MSI fallback 新候选镜像静态封装完成

- 使用 `dxb-build-08/kernel.wifi` 的独立副本制作候选。raw kernel 中 CNTP 原指令
  `28e21bd5` 恰好 1 处，偏移 `0x10be348`；副本仅将该 4 字节改为 NOP，修补后 SHA-256
  `b6d9d2f9287afd1973b622e0552d47c9774b2739632bb8c391f6a687278dd370`。
- 新镜像只留在本地构建卷：
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-candidate-20261202/wifi-0303-msi-20261202.img`，
  Android boot image，65,122,304 bytes，SHA-256
  `50a4f0b319b3ef9b0fccf45d552d889e613351b4d1178b10b158ee4d18dfadc1`。boot-args 434 bytes，
  `marbletime=1796182798`、`marblewifi=3`；触摸、ADSP、GLINK、GPU 关闭，shim `GPU_PROBE_LEVEL=0`。
- 本地静态门通过：payload 重建字节相等，Android v4 kernel body 与 shim Image 一致且 shim Image 以该 payload 结尾；
  93 个累计 workflow markers、runtime/handoff/PCIe/MSI 字串及 `_marble_wifi_runtime_start`、
  `_nw_wifi_start`、`_marble_wifi_smmu_commit`、`_marble_wifi_init` 均在位。109 个 bundle 对象审计无缺失导入、
  重复定义或 XNU 冲突；五个 adapter 重编对象逐字节相同于 bundle，bundle 总对象与 staged link input 一致。
  XNU hook verifier、0299/0300 replay、handoff 4 场景和 PCIe embedded 23 场景通过，runtime 严格语法检查通过。
- 这只证明构建与静态封装一致，不证明实际 MSI vector fallback、SMMU ownership/DMA、固件启动或 Wi-Fi 可用。
  本轮未接设备、未启动、未推送；预算保持 **75/120**。下一步需要第 76 次设备验证，启动前需另建并提交冻结判据。

## 26. 2026-12-02 · 第 76 次在 launchd 平台检查处 panic

- 依冻结判据只执行一次第 76 次 `fastboot boot`，使用 MSI fallback 候选
  `wifi-0303-msi-20261202.img`（SHA-256
  `50a4f0b319b3ef9b0fccf45d552d889e613351b4d1178b10b158ee4d18dfadc1`）。fastboot 返回
  `Sending ... OKAY`、`Booting OKAY`；用户报告 XNU panic `unexpected SIGKILL of launchd`，随后已重启。
- 根因证据：候选镜像完整 cmdline 实际含 `unentitled_ios_simulator=1`，但 XNU 源码 tunable
  名为 `unentitled_ios_sim_launch`（`dxb-build-08/dxb/xnu/bsd/kern/kern_exec.c`）。候选是在
  `DEVELOPMENT_ARM64_MARBLE`、`XNU_TARGET_OS_OSX` 配置构建；`reason.h` 定义 namespace 9 为
  `OS_REASON_EXEC`、code 14 为 `EXEC_EXIT_REASON_WRONG_PLATFORM`。exec 平台检查在 iOS binary
  没有 spawn platform 时，依赖 entitlement 或正确 boot-arg bypass；否则以 EACCES 和该 reason
  拒绝。`kern_sig.c` 对 initproc/launchd 收到带 reason 的 SIGKILL 会直接 panic。因此候选参数拼写错是
  本轮 panic 最可能的直接、可修复原因；尚不能排除同一 reason 的错误 spawn-platform 分支。Wi-Fi/MSI 代码尚未得到设备验证。
- ring 拉取结果：raw `logs/raw/ring-wifi-boot76-20261202.bin` 为 4,198,400 bytes，SHA-256
  `614f1e654a276e14171f764b6089567be099ce1e60d59aeae0011911ca678938`；解码窗口仅 11,470 bytes，
  MARBLELOG `total=11470`、`seq=2`，无 `marbletime=1796182798`。仅有 runtime admitted marker 和
  `phase2 milestone=1`，无 `msi-cap`、PCIe stage 3、SMMU 或传输 witness，身份门失败，不对 Wi-Fi 阶段打分。
- `handshake structure not initialized` 与此 panic 文案分开看：项目旧记录将同句定位到
  `out_shmem.c:499` 的 KDP 崩溃日志共享槽未初始化提示，而非 panic 原因；本轮无完整屏摄/报告，不能把它当额外根因证据。
- boot76 判据保持冻结；预算更新为 **76/120**。不要重用本候选或自动重启。下一步是正确拼写并核验打包后的完整 cmdline、加强静态 preflight、为第 77 轮另写并提交判据；之后等待新的启动授权。

## 27. 2026-12-02 · 修正 boot-args 并准备 boot77（未启动）

- 新增本地工具 `tools/build_wifi_msi_image.py`：固定审核过的 fallback kernel SHA，生成新 payload 和 shim/Android v4 镜像；检查启动参数集合、无重复键、590-byte 上限、正确的
  `unentitled_ios_sim_launch=1` 恰好一次、拒绝错拼 `unentitled_ios_simulator`；并验证 10 个 kernel segments、shim/image body 与 payload。
- 用同一个已审计的修补 kernel（SHA-256 `b6d9d2f9287afd1973b622e0552d47c9774b2739632bb8c391f6a687278dd370`）重新封装；输出仅在本地构建卷：
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-boot77-candidate-20261202-final/wifi-0303-msi-boot77.img`，65,122,304 bytes，SHA-256 `c27ca14a258b84aa87a6bace41d2ba1b4afdc8bf5053b0d31a7bebc4f3a47854`；`marbletime=1796193033`，boot-args 435 bytes。正向参数测试通过，旧错拼的负向测试被拒。
- 创建并冻结 `verify/wifi-msi-boot77-plan/criteria.md`。新判据要求先明确授权、确认设备 serial/product、重读 HFSX 和保存新 pre-boot ring，再仅执行一次 RAM-only boot；MSI、PCIe、SMMU 与传输判据延续其证据门。
- `adb devices -l` 和 `fastboot devices -l` 当前均没有枚举设备。未执行 boot、未推送镜像、未写入设备；预算保持 **76/120**。下一步等设备连接后先做只读 preflight，再由操作者明确放行本次启动。

## 28. 2026-12-02 · 第 77 次已执行，用户态运行，MSI capability 门仍拒绝

- 提交 `9d91bdd` 已冻结 boot77 判据并推送功能分支。连接后完成只读设备身份、HFSX 与 pre-ring 核验：
  HFSX `HX`、allocation block 4096、total blocks 4194304、free blocks 745827；pre-ring total=11470、seq=2。
  preflight 是授权前快照，后续状态由本节及独立 result 承接。
- 用户明确说「直接启动吧」后，仅执行一次 RAM-only `fastboot boot`：最终候选
  `wifi-msi-boot77-candidate-20261202-final/wifi-0303-msi-boot77.img`，SHA-256
  `c27ca14a258b84aa87a6bace41d2ba1b4afdc8bf5053b0d31a7bebc4f3a47854`，
  `marbletime=1796193033`。Sending OKAY 1.497 s、Booting OKAY 0.107 s，总计 1.643 s。
  **预算变为 77/120**，没有第二次启动；17:22:07 ADB/fastboot 均无枚举，不能据此判断挂死。
- 17:25:31 设备在 recovery 枚举；只读拉取 `wifi-boot77-20261202`。raw 4198400 bytes，MARBLELOG v1，
  total=106288、seq=52，SHA-256 `e831e90083b33e2bac52153b994a57a2c1ee08eec9df41dda1f9ddbc01f11a87`；
  解码 106288 bytes，SHA-256 `178e32a883e2f34056c412429447025957b8b14154995e866f752403206ec9b6`。
  新 marbletime 匹配，计数前进且窗口未绕回；这次可以评分，不能再当 boot76 的旧 ring。
- 正确 `unentitled_ios_sim_launch=1` 已在运行 cmdline 中读到。launchd、SpringBoard/backboardd 有运行记录；
  当前窗口无 launchd WRONG_PLATFORM panic。没有用户屏幕报告，也不知道返回 recovery 的原因，不能外推窗口后的状态。
- Wi-Fi runtime admitted；stage3 端点 id/subsystem/SoC 匹配。原始 BAR 为 `0x60400004`，runtime 掩码后为
  `0x60400000`；冻结判据要求前者字面等于 `0x60400000`，本轮照实记不满足，不改判据。
  只有 `map-pcie`，随后 `runtime exit errno=45 milestone=5`；没有 `msi-cap`、`map-smmu`、BHI/BHIE 或 teardown witness。
- 本地 runtime 的 `capabilities()` 中剩余 ENOTSUP guard 在记录 `msi-cap` 前，检查重复 MSI、offset > `0xf0`
  或缺 64-bit 位；另一处 SMMU ID 检查在 `map-smmu` 后，因此本轮证据指向 capability 拒绝。
  未记录实际 offset/dword，不能判定具体条件，也不能把它说成 ath11k fallback、SMMU 或 DMA 失败。
- 独立结果见 `verify/wifi-msi-boot77-plan/result.md`。原判据未改；不重复 boot77 或自动 boot78。
  后续先本地调查拒绝点，任何新设备轮需新产物、本地门、独立冻结判据和新的明确授权。

## 29. 2026-12-02 · MSI 拒绝诊断补齐，下一候选完整链接并封装（未启动）

- 复核固定 FoXLinne commit `7a0d68fff2557f12be9f8c47f618fd332b7a3e67`：参考板级 walker
  只找 MSI/PCIe capability，没有本地的 64-bit 要求；导入 `nw_pci.c` 未按 MMC 限制 vector。
  ath11k 的 retry caller 确实存在，但不能据此证明本地 allocator 契约正确。boot77 在该分配器之前退出，
  且没有 raw 值，仍不认定具体 guard 条件。
- 仅给 runtime capability 的各个拒绝分支加同步日志：`MARBLE WIFI CAPS: reject=%s offset=%#x raw=%#x errno=%d`。
  不改变原 guard、errno、allocator、SMMU/CB74 或 BME 条件；不增加配置寄存器读写。
  16 个生产 walker 主机场景与 ASan/UBSan 通过，含所有拒绝类型与一/32-vector 接受对照。
- 构建入口加入固定 tag/commit 核验后的本地 XNU 浅克隆，用新目录 `dxb-build-09-caps` 单遍构建。
  109 个无线对象，missing imports/duplicate definitions/XNU collisions 均为 0；完整 raw kernel
  31,368,696 bytes，SHA-256 `2b59927ecb54202336427281703063ea8ad89bf991df9456169fc536556cf77e`。
  0302/0303 post-image、staging/make 选择、六个 host witness 和真实 XNU hook 绑定通过。
- 镜像工具保留旧默认，新增显式输入 SHA、planned attempt、raw CNTP 副本和诊断 marker 强制门。
  新镜像位于 `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-caps-boot78-candidate-20261202/wifi-0303-msi-boot78.img`，
  65,122,304 bytes，SHA-256 `79517abdd6e99804e8f411a6f30ffa2c087dea7fae508b0357f7d3ae8211ddad`，
  `marbletime=1796204471`、435-byte cmdline。CNTP 仅在 `0x10be348` 副本 NOP，patched SHA-256
  `6fbcc497f46fe8da42254cb511d5f7cf43b9392209d7d9059c064efe71ea567f`。
- 93 累计 workflow marker + 新完整 marker、逐字节 staged bundle、10 个 kernel segments、
  shim/image/payload、启动参数与 GPU=0 门通过；旧 kernel 缺诊断时会在输出目录建立前被拒。
  本地证据和复现见 `verify/wifi-caps-local-20261202/result.md`，新判据在
  `verify/wifi-caps-boot78-plan/criteria.md`。本轮未访问设备、未开机、未推送；预算仍 **77/120**。

## 30. 2026-12-03 · boot78 授权但 HFSX 安全门失败，未启动

- 用户明确授权「连了，可以开机」。ADB 只读身份通过：serial `2aa26095`，device/product `marble`，
  model `PKG110`，SoC `SM7475`，board `taro`。设备仍在 Android；没有切换 fastboot。
- userdata 只读几何仍为 start `24858624` sectors、size `240734154752` bytes、`470183896` sectors。
  预期 userdata-relative HFSX block `53529600`（absolute `0x3603600`）读取 4096 个零字节，
  SHA-256 `ec78293ed7e47b4ba4c714a9977c636fd41b038b710cca45f380781ade86620d`；不是 `HX`。
  邻块 `53529599` 为零、`53529601` 为全 `0xff`。HFSX gate 未通过，按 boot78 冻结判据停止；没有
  fastboot boot、flash、erase、format、set_active 或 raw partition write，预算保持 **77/120**。
- 为保留只读证据，拉取 `wifi-caps-boot78-aborted-pre-20261203`：MARBLELOG v1，total `106288`、seq `52`，
  raw SHA `e831e90083b33e2bac52153b994a57a2c1ee08eec9df41dda1f9ddbc01f11a87`，decoded SHA
  `178e32a883e2f34056c412429447025957b8b14154995e866f752403206ec9b6`。它是 boot77 的旧身份，
  不能当 boot78 结果。
- 独立记录见 `verify/wifi-caps-boot78-plan/preflight-20261203.md`。当前不判断 root 是被覆盖还是位置变化，
  不修复、不写分区、不猜新 offset；先做独立只读定位。任何后续 boot 需重新评估存储安全并另冻判据。

## 31. 2026-12-03 · 修正 HFSX 卷头偏移，boot78 前置门恢复通过

- 复核 `tools/install_marble_audio.py` 的同一解析器后发现 HFS/HFSX 卷头位于
  4KiB 读取块的 **+1024** 字节；此前只看块首两字节是错误的。对同一 raw block 重读并按正确偏移解析：
  signature `HX`、file_count `196586`、folder_count `148222`、allocation block `4096`、
  total blocks `4194304`、free blocks `744539`。原始 4KiB block SHA-256
  `ec78293ed7e47b4ba4c714a9977c636fd41b038b710cca45f380781ade86620d`，解析 header SHA-256
  `e337434de70237d7e089a769827c24041917f04b874e48c903fc6895555f9baf`。
- 因此前节的“全零 HFSX 安全门失败”是读取偏移误判，不是设备数据结论；保留原文件作审计轨迹，
  明确由 `verify/wifi-caps-boot78-plan/preflight-20261203-corrected.md` supersede。没有任何分区写入。
- 重新保存 fresh pre-ring `wifi-caps-boot78-pre-20261203-corrected`：MARBLELOG v1，total `106288`、seq `52`，
  raw SHA `e831e90083b33e2bac52153b994a57a2c1ee08eec9df41dda1f9ddbc01f11a87`，decoded SHA
  `178e32a883e2f34056c412429447025957b8b14154995e866f752403206ec9b6`。其旧 `marbletime=1796193033` 仅是
  启动前基线，不当作 boot78 结果。
- serial/product/最大下载尺寸在 fastboot 中再次匹配：`2aa26095` / `marble` / `805306368`。候选
  `wifi-0303-msi-boot78.img` 尚未发送；预算仍 **77/120**。用户的启动授权仍有效，下一步只执行一次 `fastboot boot`。

## 32. 2026-12-03 · 第 78 次实机捕获 `msi-32bit` 真因（预算 78/120）

- 依冻结判据执行第 78 次 `fastboot boot`（`boot-wifi-caps-boot78-20261203.log`），随后拉取新身份 ring `logs/ring-wifi-caps-boot78-20261203.txt`（`marbletime=1796204471`、`total=104660`、`seq=58`）。
- 第 364 行捕获决定性拒绝记录：`MARBLE WIFI CAPS: reject=msi-32bit offset=0x50 raw=0x10a7005 errno=45`。证实 QCA6490/WCN6855 在 `0x50` 报告的是 32-bit 32-vector MSI capability（Message Control `0x010a`，bit 23=0），此前 boot77/boot78 均卡在人为新增的 64-bit MSI 硬门（FoXLinne 参考与 `nw_pci.c` 均支持 32-bit MSI）。
- 预算更新为 **78/120**，结果记录于 `verify/wifi-caps-boot78-plan/result.md`。随后移除 `msi-32bit` 检查，并将 Wi-Fi 固件拆至 `RAMDisk` (`MARBLEFW1`) 以恢复 GitHub Actions 编译链路。

## 33. 2026-12-03 · 第 79 次实机通过 32-bit MSI 与 128 MiB DMA 分配，停在 `CB74` SMMU 检查（预算 79/120）

- 通过 GitHub Actions run `47030393475` 构建无专有固件的 `kernel.wifi`，本地 `fetch_wifi_kernel.sh` 仅修补唯一 `CNTP_CTL_EL0` 站点 `0x4ce348`，`mkimage.sh` 将 WCN6855 四件套与 ADSP 固件一同打包进 `RAMDisk MARBLEFW1`（31 项 / 35,215,550 B），冻结判据于提交 `f1c7c63`。另外提交 `d6f7019` 为 `.github/workflows/xnu.yml` 加上默认 `#308` 的工作流标题模板。
- ADB 只读 HFSX 前置检查（`signature=HX`、`total_blocks=4194304`、`free_blocks=743294`）与 fastboot `2aa26095` / `marble` 身份核验通过后，执行第 79 次单次 `fastboot boot`；机器正常复位回 Android，拉取新身份 ring `logs/ring-wifi-msi-boot79-20261203.txt`（`marbletime=1796271084`、`total=115569`、`seq=0`）。
- 实机日志推进至：`msi-cap a=0x50 b=0x5`、`map-smmu a=0x15000000 b=0x4000`、`smmu-banks a=0x4b b=0x1`、`wired-alloc a=0x8000000 b=0x4000`、`map-dma-wc a=0x8 b=0x49400000`、`smmu a=0x1 b=0x4a0080`、`smmu a=0x2 b=0x4a0006`、`smmu-rejected a=0x10 b=0x2`、`runtime exit errno=16 milestone=5`。证明 32-bit MSI 与 128 MiB 连续 DMA 内存均可建立，且 SMMU 规划选中空闲流槽 `slot=6` 与 `CB74`，在 `SW_WIFI_SMMU_CONTEXT_CHECK` 因 `CB74` 的 `SCTLR != 0` 报 `EBUSY (16)` 停止（`marble_wifi_smmu.c` 要求 `status == 0` 而非 `!(status & 1)`，且未打印 `CB74` 原值）。预算更新为 **79/120**，详见 `verify/wifi-msi-boot79-plan/result.md`。

## 34. 2026-12-03 · 第 80 次实机全通 `CB74` SMMU 与 BME，停在 `nw_wifi_start` stage 0（`-16`，预算 80/120）

- 修正 `marble_wifi_smmu.c` 使用 `!(status & 1u)` 判定空闲 context bank 并在失败时转储寄存器；Actions `#308`（run `47041830680`）构建成功，本地 `CNTP_CTL_EL0` 补丁、打包校验与 `boot80` 冻结判据（提交 `3966f4d`）全部通过。
- recovery HFSX 只读预检（`signature=HX`、`free_blocks=739162`）、pre-ring（`seq=130`）及 fastboot 身份校验通过后执行第 80 次单次 `fastboot boot`，拉取新身份 ring `logs/ring-wifi-smmu-boot80-20261203.txt`（`marbletime=1796276452`、`total=122234`）。
- 实机日志推进至：`smmu a=0x1 b=0x4a0080` → `a=0x2 b=0x4a0006` → `a=0x3` → `a=0x5` → `a=0x6` → `a=0x7 b=0x4a0006`（`CB74`/`slot=6` 配置完成）、`msi-poll-setup a=0x50 b=0x70`、`bhi-state a=0 b=0`、`bme-enable a=0x4a b=0x6`、`mhi-start a=0 b=0`，随后 `driver-start-failed a=0xfffffff0 b=0`、`transport-stop a=0x5 b=0`、`transport-retained a=0x5 b=0x6`、`runtime exit errno=5 milestone=5`。
- 根因精确锁定：`nw_wifi_stats.stage == 0` 且 `-16` 来自 `nl80211_init()` → `nw_wifi_control_bind()`，因 `marble_wifi_runtime.c` 尚未调用 `nw_wifi_control_transport_set()` 安装 `nw_control_transport`（`transport.send == NULL` 时返回 `NW_CONTROL_NOT_READY` 并转为 `-EBUSY`）。预算更新为 **80/120**，详见 `verify/wifi-smmu-boot80-plan/result.md`。

## 35. 2026-12-03 · 第 81 次实机进入 MHI 固件加载与自动复位，卡在 `MARBLEFW1` 固件读取 `-2`（预算 81/120）

- 绑定 `nw_wifi_control_transport_set()`、放开 `MARBLE WIFI DRV:` 错误日志并在 `0303` 接入 `marblereboot=1` PSCI 自动复位；Actions `#309`（run `47047041325`）编译通过，冻结 `boot81` 判据（`6e854a0`）与前置检查后单次 `fastboot boot`。
- 设备约 2.5 分钟后通过第 1236 行 `MARBLE WIFI: PSCI SYSTEM_RESET` 自动复位回 recovery，拉取新身份 ring `logs/ring-wifi-mhi-boot81-20261203.txt`（`marbletime=1796279143`、`total=55566`）。
- 第 413–422 行确认：`nw_wifi_start` 成功跨过 stage 0 进入 `ath11k_pci_init()` → `mhi_fw_load_handler()`，但因 `marble_wifi_firmware_get()` 未借出任何固件返回非零导致 `MARBLE WIFI DRV: 3 Error loading firmware: -2`、`failed to power up mhi: -110`（`stage=1`、`driver-start-failed a=0xffffff92`）。预算更新为 **81/120**，详见 `verify/wifi-mhi-boot81-plan/result.md`。

## 36. 2026-12-03 · 第 82 次实机参数化构建并精确定位 `SecureDT kSuccess = 1` 根因（预算 82/120）

- 结合 `marblewififw`/`marblewifimhi`/`marblewifidrv`/`marblewifireset` 参数化选项及 `FWDIAG`/`FWFAIL`/`MHI1`/`MHI2` 诊断触发 Actions `#310`（run `47065825241`，commit `8a40fd5`），本地 `CNTP_CTL_EL0` 补丁、镜像打包与 `boot82` 冻结判据（提交 `ef93c16`）全部通过。
- Android ADB HFSX 只读预检（`sig=HX`、`free_blks=756333`）、pre-ring（`total=55566`、`seq=35`）与 fastboot `2aa26095` / `marble` 校验后执行第 82 次单次 `fastboot boot`，约 2 分 10 秒后自动复位返回，拉取新身份 ring `logs/ring-wifi-fw-boot82-20261203.txt`（`marbletime=1796287283`、`total=56299`、`seq=43`）。
- 第 363、380、381 行确认：`MARBLE WIFI: cfg fw=3 mhi=30s drv=4` 与 `fw-inv a=0 b=0x3` 后直接打出 `MARBLE WIFI FWDIAG: pre m=3 s=1 dt=1/0(0)`。核对 `pexpert/pexpert/device_tree.h` 与 `_SecureDTLookupEntry` 反汇编证实 XNU `SecureDTLookupEntry` / `SecureDTGetProperty` 成功返回 `kSuccess = 1`（错误才返回 `-1`），而 `marble_wifi_firmware.c` 错误检查 `!= 0` 导致将合法返回 `1` 误判为 `-ENOENT`。预算更新为 **82/120**，详见 `verify/wifi-fw-boot82-plan/result.md`。

## 37. 2026-12-03 · 第 83 次实机打通 WCN6855 固件 DMA、MSI 中断与 `ath11k` `stage=4`（`errno=0`，预算 83/120）

- 修复 `marble_wifi_firmware.c` 中 `SecureDTLookupEntry()` 与 `SecureDTGetProperty()` 成功返回值比较为 `XNU_DT_SUCCESS`（`1`），触发 Actions `#311`（run `47071590638`，commit `20ca00a`）构建通过；本地 `CNTP_CTL_EL0` 补丁、镜像打包与 `boot83` 冻结判据（提交 `38f0877`）全部完成。
- ADB HFSX 只读预检（`sig=HX`、`free_blks=756340`）、pre-ring（`total=56299`、`seq=43`）及 fastboot `2aa26095` / `marble` 核验通过后执行第 83 次单次 `fastboot boot`，约 2 分 20 秒后经 `MARBLE WIFI: PSCI SYSTEM_RESET` 自动复位返回，拉取新身份 ring `logs/ring-wifi-fw-boot83-20261203.txt`（`marbletime=1796289586`、`total=57276`、`seq=42`）。
- 实机日志全通：`fw-inv a=0x2fbf b=0x3` 与 `MARBLE WIFI FWDIAG: pre m=3 s=7 dt=1/1(16) w=6 pa=0x8426a8000` 确认扫描到全部 `MARBLEFW1` 固件、`firmware-borrow` 借出 `amss.bin`（`0x4c2000`）、`board-2.bin`（`0x6e6f10`）与 `m3.bin`（`0x411bc`），`bhi-transfer a=0x80000` 完成首段 512 KiB SBL DMA，`msi-observed a=0x1` 收到真实 MSI 中断，`bhi-state a=0x2` 进入 Mission Mode，最终 `firmware-and-stack-ready a=0x4 b=0x2d`（`stage=4`、累计 45 次 MSI）、`transport-stop a=0 b=0x4`、`transport-retained a=0 b=0x6`、`runtime exit errno=0 milestone=5`。预算更新为 **83/120**，详见 `verify/wifi-fw-boot83-plan/result.md`。

## 38. 2026-12-03 · 第 84–87 轮接通 `en0` / `IO80211` / `wifid` 与真机空扫 AP（Milestone 1 通过，预算 87/120）

- 接入 `0304-marble-wifi-net-interface.patch`（`MarbleWifiNet` + `en0` `IFNET_SUBFAMILY_WIFI` + `IO80211Interface` + `Apple80211` ioctl + `org.unixnu.wifi.control` + `kern_event.c` cluster mbuf）与 `marblewifinet=1` / `marblewifireside=60` 常驻模式：
  - **boot84**（`#313` `47088394286`，`marbletime=1796296932`）：`en0`（`00:03:7f:12:6c:51`）与 `wifid`（133 条 `Apple80211` ioctl）稳态运行 60s；退出调用 `net_set_events_op(NULL)` 传入 `NULL` 给 `_nw_wifi_set_events()` 触发空指针 panic（`0xfffffe0007b0d528`），且无 supplicant 时 `scans=0`。预算 **84/120**，`verify/wifi-net-boot84-plan/result.md`。
  - **boot85**（`#314` `47097699341`，`marbletime=1796299153`）：修好空指针后 `runtime exit errno=0 milestone=5` 并清洁 `PSCI SYSTEM_RESET`；`self_scan_sess` 自驱 `NW_CONTROL_SCAN` 因未带 `NW_CONTROL_ATTR_SCAN_SSIDS` 命中 `cfg80211/rdev-ops.h:463` 返回 `-EINVAL`（`self-scan-finish a=0x1`）。预算 **85/120**，`verify/wifi-net-boot85-plan/result.md`。
  - **boot86**（`#315` `47102273194`，`marbletime=1796302400`）：补 33B 通配 SSID 后**首次真机射频空扫发现热点 `MARBLE WIFI AP: 2e:bb:ac:af:cb:07 ch=6 rssi=-23 ssid=CMCC-EDU`（`scan-complete a=0x1 b=0x1`）**；扫完紧接 `nw_wifi_control_detach` + `nw_wifi_power(1)` 触发 `halt()` panic。预算 **86/120**，`verify/wifi-net-boot86-plan/result.md`。
  - **boot87**（`#316` `47111129443`，`marbletime=1796304218`）：取消扫完立刻 `detach`，全 60 秒常驻零崩溃：`en0 is up mac=00:03:7f:12:c9:15`，`scan-complete a=0x1 b=0x1`，发现 `MARBLE WIFI AP: 64:db:8b:ec:bd:69 ch=1 rssi=-60 ssid=NVRE17289249`，`wifid` 发出 149 条 `Apple80211` ioctl，`net-reside-done a=0x1 b=0x1`，干净退栈 `runtime exit errno=0 milestone=5` 并通过 `PSCI SYSTEM_RESET` 自动回 Android。预算更新为 **87/120**，详见 `verify/wifi-net-boot87-plan/result.md`。


## 39. 2026-12-05 · boot107–109：Wi-Fi 关联/DHCP 已通，卡在 SystemConfiguration 绑定；GPU m2v 路线的 GMU 层编译通过

- 预算：操作者把总开机上限从 150 提到 **300**（Wi-Fi + GPU 共用）；本轮已用 **109/300**，下一次是第 110 次。
- **boot107（#340，`marbletime=1796479158`）**：沙箱网络特权族 10000–10017 放行后，`WebKit.Networking`/`mDNSResponder` 的 `privilege 10001 denied` 消失；WPA2 两次 `result=0`；`kCurrentNetwork` 返回 0、`kAssocOk=1`、`kState=4`。Safari 仍白屏（WebKit GPU 进程没有可用的 graphics backend，属于 GPU 线）；状态栏无 Wi-Fi 图标；网络/密码不跨开机保留。
- **boot108（#341，`marbletime=1796480416`）**：纯探针轮，加 `MARBLE BOOT: canary` 与请求方名字。结果 `previous=0 next=1 write=0`；`type 353/386` 的调用方是 **wifid**，不是 SpringBoard；关联状态 `103=0`、`13=4`、`21=1`。Wi-Fi 图标问题不能归到这两个未实现 ioctl。
- **离线读 live HFS（不额外开机）**：boot108 写入的 `/usr/libexec/.marbleboot` 内容为 `1`，boot109 后为 `2` ⇒ **HFS 用户态写入确实跨开机持久化**。`com.apple.wifi.known-networks.plist` 保留 CMCC-EDU 与两个 OWE 热点；但 `/private/var/Keychains/keychain-2.db` 在 checkpoint 后 **`genp=0 / inet=0`**，密码从未写入 keychain。设置页再次要求输入密码是 keychain 为空，不是卷丢数据；密码保存问题暂时挂起。
- **boot109（#342，`marbletime=1796484129`）**：join `result=0`，DHCP ACK `yiaddr 192.168.179.247`、**`dns=192.168.179.230`**；`configd en0 add address 192.168.179.247`；默认路由 `0.0.0.0 gw 192.168.179.230`；ARP `192.168.179.230 -> 192.168.179.247` 双向成功。但操作者看到 设置 → Wi-Fi → (i) 的 **IPv4、DNS、路由器全空**，App Store 转圈、软件更新说“尚未接入互联网”。
- **boot109 的 launchd 日志**显示 `configd[37]`、`apsd[101]`、`mDNSResponder[135]`、`UserEventAgent[25]` 等在启动早期全部：
  `failed lookup: name = com.apple.wifi.manager, error = 3: No such process`。
  `wifid` 的 entitlement 明确含 `com.apple.security.exception.mach-register.global-name = ["com.apple.wifi.manager"]` 与 `com.apple.wifi.manager-access`，所以问题指向 **wifid 的服务注册/发现时序**：configd 在 Wi-Fi 起来前查不到服务，之后没有重试，SystemConfiguration 里 Wi-Fi 服务没有 Active 状态，用户态框架因此认为没有 IPv4/DNS/网关。
- **探针输出问题**：boot109 的 ring 没有 `MARBLE NETPROBE`。长驻的第二个 `sweetwpa` stdout 是字符设备，libc 全缓冲，日志没有落地；第一个实例退出时反而刷出。`#343` 加 `setvbuf(stdout, ..., _IONBF)` 并把每条探针结果写 `/usr/libexec/.marblenetprobe` + `fsync`；`#343` 已取消，`#344`（commit `a1ae30f`）进一步加 `getifaddrs()` 和 `bootstrap_look_up("com.apple.wifi.manager")`/`"com.apple.wifi-xpc"`，用来区分“内核没有地址”与“SystemConfiguration/wifid 服务缺失”。#344 CI run `47537125024` 已成功；镜像 `images/shim-iosroot-adsp-344.img`（66,056,192 B，SHA-256 `e37ebc4a48c2ae876fd3ac652dd0f9dbce4eee568cbd5afe8d83c176078b53ce`，`marbletime=1796486202`）已备好，下一次开机第 110 次。
- **GPU 路线**：操作者选择 **m2v**（`AdrenoMetal` + `metal2vulkan` + Turnip），不采用上游新的 `NativeMetal`（它是 A740/sheng/macOS 27 的原生 Metal 驱动，A725/iOS 16 需要另一条移植线）。本地 `work/gpu-port/` 已把参考项目的 `MarbleGpu.cpp`、`MarbleGmu.cpp`、`ArmSmmu4K`、`AdrenoFirmware/AdrenoHfi/AdrenoHfiVotes` 用 **XNU 8796 头文件**编译并 `ld -r` 成 `out/gmu-partial.o`（约 104 KiB 代码/数据 + 57 KiB GMU 固件；只有整数宽度 warning）。下一步是把 GMU 层接进 `MarbleGpu` + `files.arm64`，把 `gmu_gen70000.bin` 放进 MARBLEFW1 RAMDisk，做 `marblegpu=2 marble-adreno=0` 的 GMU/HFI/GX 单次开机。**当前内核和镜像里没有 GPU 代码**，`marblegpu=0`。
- 设备状态：boot109 后已回 TWRP/recovery；`logs/ring-wifi-netprobe-boot109-20261205.txt` 已保存，`total=215702 seq=241`，`marbletime=1796484129`。


## 40. 2026-12-06 · boot110：探针跑在错误的网络 namespace；IPv6 已配置，IPv4 仍未进 SC

- 镜像 `images/shim-iosroot-adsp-344.img`（`#344`，`marbletime=1796486202`）单次 KEEPALIVE 启动，操作者连 CMCC-EDU 后回 TWRP。读 live HFS 的 `/usr/libexec/.marblenetprobe`：
  - 8 轮 `getifaddrs()` 只看到 `lo0`（127.0.0.1）和 `ue0`（192.168.7.2），**完全没有 en0**；
  - `bootstrap_look_up("com.apple.wifi.manager")` 和 `"com.apple.wifi-xpc"` 都返回 `rc=268435459`（0x10000003，`BOOTSTRAP_NO_SUCH_SERVICE`）；
  - `getaddrinfo` 两个域名都 `rc=8`（`EAI_NONAME`），`1.1.1.1:443` 返回 `rc=51`（`ENETUNREACH`）。
- 但操作者的截图显示：设置 → Wi-Fi → CMCC-EDU → (i) 里 **IPv6 有 2 个地址、路由器 `fe80::2cbb:acff:feaf:cb07`**；IPv4、DNS、路由器仍空。说明 en0 在 **用户/501 的 namespace** 里存在且 IPv6 已配置，`sweetwpa` 探针所在的 system/boot namespace 看不到 en0；探针的“没有 IP”不能外推到 Settings/App。
- 重新判断：链路、DHCPv4（boot109 ACK `192.168.179.247` + DNS `192.168.179.230` + ARP）都在；当前缺口是 **IPv4 DHCP lease 没有进入用户侧 SystemConfiguration**（IPv6 SLAAC 能显示，IPv4 显示为空），以及 configd 在用户域仍然查不到 `com.apple.wifi.manager`。`wifid` entitlement 允许 `mach-register` 该名字。
- 下一步优先做 **用户域诊断**，不再用 system 域的 sweetwpa 探针：
  1. 给 `nw_station_shim` 加 `--probe` 模式，或加一个独立 `marbleprobe`，用 `launchctl asuser 501`（若 iOS 有 launchctl）跑 `getifaddrs`/`bootstrap_look_up`/SC dynamic store 读取；
  2. 或在 `in_control(SIOCAIFADDR)` 后打印 `in_ifinit` 返回值和接口地址表，确认 IPv4 到底有没有真的加到 en0；
  3. 若 IPv4 地址在、只是 SC 没有发布，就在 join/DHCP 后重启 configd（或修 wifid 的 `com.apple.wifi.manager` 注册时序），让 SC 把 Wi-Fi 标成 Active。
- 预算：**已用 110/300**，下一次是第 111 次。


## 41. 2026-12-06 · boot111：手动加 IPv4 DNS 后真正上网；设置页 IPv4/网关仍空，但已是显示问题

- 操作者在 boot111 的 设置 → Wi-Fi → CMCC-EDU → 配置 DNS 里手动加入两个 IPv4 DNS 地址后，**Safari 成功打开百度并显示“百度一下，你就知道”，HTTPS/SSL 也通过**。这确认了此前“没网”的唯一实际缺口是 **解析器没有拿到 DNS**；IPv4 地址、默认路由和 ARP 一直在，数据面可用。
- 设置 → Wi-Fi → (i) 仍然不显示 IPv4 地址、子网掩码、路由器；这是 SystemConfiguration 的 service state 没有写全，属于**显示/绑定层**，不影响实际联网。`com.apple.wifi.manager` 在 configd 的用户域仍查不到；手动配置 DNS 能绕过它让 mDNSResponder/CFNetwork 工作。
- boot111 的用户域探针（`setuid(501)` 子进程）仍然只看到 `lo0`、`ue0`、`utun0–2`，**没有 en0**，`bootstrap_look_up` 对两个 Wi-Fi 服务仍返回 `0x10000003`。setuid 不会切换 network/bootstrap namespace；这个探针不能代表 Settings/App 的域。实际用户测试（Safari 出标题、SSL 通过）比探针更有说服力。
- 读 boot111 后的 live HFS：`preferences.plist` 里 Wi-Fi 服务仍是 `DNS: {}`、`IPv4: {ConfigMethod: DHCP}`；手动 DNS 没有写进这个持久化文件，可能只在当前会话的 dynamic store 里。**下次开机大概率需要重新手填 DNS**。canary 已到 `4`，卷持久化正常。
- 结论：Wi-Fi 功能上已经打通（扫描/关联/WPA2/DHCP/DNS 手动/HTTPS），剩余是 **DNS 自动下发（或持久化）** 和 **设置页 IPv4/网关显示** 两个收尾项；它们不再阻塞“能不能上网”。操作者明确要把重点转到 GPU/UI。
- GPU：m2v 路线；本地 GMU 层已用 XNU 8796 编译并 `ld -r` 通过。下一步接 `MarbleGpu` + `files.arm64` + MARBLEFW1 GPU 固件，先做 `marblegpu=2 marble-adreno=0` 的 GMU/HFI/GX 单次开机。


## 42. 2026-12-06 · GPU GMU 接入内核：CI #349 全绿，准备第 112 次开机（marblegpu=2）

- `xnu/patches/0312-marble-gpu-gmu-start.patch` 把 GMU-first 栈接进 XNU 8796：
  - `iokit/Kernel/arm/MarbleGpu/`：`MarbleGpu.cpp`（boot hook）、`MarbleGpu.cpp`、
    `MarbleGmu.cpp`、`stub_adreno.cpp`、`ArmSmmu4K/*`、`AdrenoFirmware/*`；
  - `bsd_init` 在 `marble_patch_ios_cache()` 前调用 `marble_gpu_boot_hook()`；
  - `marblegpu=2` 才启动 GPU 线程，其它值只打一行 `MARBLE GPU: marblegpu=%u, hardware left alone`；
  - `gmu_gen70000.bin` **不进内核**：`marble_wifi_firmware.c` 增加该槽位，
    `mkfwblob.py --gpu-fw` / `mkimage.sh`（`marblegpu=2` 时）把它放进 MARBLEFW1 RAMDisk。
- 平内核（`MARBLE_WIFI_EMBEDDED` 未定义）用文件内静态固件桩，避免与 Wi-Fi bundle 的
  强符号冲突；只有 Wi-Fi 构建引用 `marble_wifi_firmware_get`。
- CI 迭代：#347 因 `Makefile.arm64` 空行上下文不匹配跳过 0312；#348 补丁已应用，
  但平内核 marker 检查找了只存在于嵌入构建的成功日志（`-O2` 把常量桩后的死代码折叠）；
  **#349（commit `f1edd62`，run `47546496892`）build + wifi 两个 job 全绿**，
  GPU 符号 `_marble_gpu_boot_hook`/`_native_marble_gpu_start`/`_native_marble_gmu_load`
  与 `MarbleGPU: GMU firmware blocks=%lu bytes=%lu version=%x readback=passed` 都在 Wi-Fi 内核里。
- 镜像：`images/shim-iosroot-adsp-349-gpu.img`，66,166,784 B，
  SHA-256 `3c15d7f93b09f55e0e0ff1860c7b0f855b64101573e4118bde3ee1cdd2a19055`，
  `marbletime=1796492099`，cmdline 含 `marblegpu=2 marble-adreno=0`，
  blob 32 项，`gmu_gen70000.bin` 57,272 B（SHA-256 `b2d3f0e2…`）。

**第 112 次开机判据（先冻结）：**

1. ring 出现 `MARBLE GPU: hook marblegpu=2`；
2. 按序出现 `MarbleGPU: checkpoint=10`（CX）、`20`（GMU）、`21`（GmuMemory）、
   `22`（GmuFirmware）、`23`（GmuBoot）、`24`（Hfi）、`25`（Votes）、`26`（Gx）；
3. 出现 `MarbleGPU: GMU firmware blocks=… readback=passed`（证明 RAMDisk 固件通路）；
4. 出现 `MarbleGPU: GX OOB response=…` 且无 panic；
5. 若停在某个 checkpoint，记录最后阶段与 `status`，不尝试第二次开机；
6. 设备自动重置回 Android/TWRP，`pull_logs.sh` 取 ring 后再分析。

预算：**112/300**（本次开机后）。


## 43. 2026-12-06 · GPU 越过 panic：checkpoint 22/23 与 GMU 固件回读通过，卡在 CM3 初始化

- **boot #353（镜像 `shim-iosroot-adsp-353-gpu.img`，SHA-256 `6c46ef62…`）**：
  - 根因确认为低物理地址 `0x478a0000` 进入 `flush_dcache(pa, TRUE)`；
    backtrace：`IOGeneralMemoryDescriptor::initWithOptions → memoryReferenceCreate →
    mach_make_memory_entry_internal → vm_object_change_wimg_mode →
    pmap_set_cache_attributes_internal → flush_dcache → phystokv_range`。
  - `flush_dcache/clean_dcache` 补上 `isphysmem()` 守卫后，**不再 panic**，
    系统正常进 iOS；GPU 到 checkpoint 22，`loadFirmware()` 返回 -5（回读失败）。
- **boot #354（镜像 `shim-iosroot-adsp-354-gpu.img`，SHA-256 `2fe95974…`，run `47591794135`）**：
  - 固件 plan：15 blocks / 57,272 B / version `40000007`，**readback=passed**；
  - checkpoint 21/22/23 全部到达：
    ```
    mem alloc 16 MiB pa=0x8476a0000
    mem alloc 76 KiB pa=0x84869c000
    mem alloc 128 KiB pa=0x8486b0000
    GMU tables status=0 pages=13 root=8486b0000 bank=21 slot=0
    GMU SMMU status=0 phase=5 context=35000 SCTLR=67
    GMU route SMR=84000005 S2CR=15
    GMU firmware blocks=15 bytes=57272 version=40000007 readback=passed
    HFI interrupt lifecycle v1 AO=0 CM3=8000
    checkpoint=23
    GMU init=0 elapsed=100 AO=0 CM3=8000 FSR=400
    GMU initialization result=-110
    ```
  - 对比参考项目 `refs/FoXLinne-UniXNU_marble/records/gmu_*_live.log` 的同位置：
    `GMU init=100 elapsed=1 AO=0 CM3=0 FSR=400`；GX 冷态、SMMU、固件 plan 均一致。
    唯一差异是 **CM3 读数为 0x8000**（参考为 0/1），说明 CM3 在复位释放后没有进入
    “写 FW_INIT_RESULT=0x100”的状态。
  - 系统随后正常进 userspace（MacinTalkAUSP 用户态 crash 与 GPU 无关），设备重置回 recovery。
- 预算：按操作者口径，PC/LR 复测那次不计；#351/#352 两次诊断 + #353/#354 四次有效开机，
  当前约 **116/300**。下一次 #117。
- 下一步：加 `CM3_SYSRESET / FW_BUSY / GMU2HOST_INTR_INFO` 在 reset assert/release 前后的
  追踪，确认是热启动残留、复位未释放，还是 CM3 faulted；必要时延长复位 assert 或冷启动。

## 2026-12-06 GPU：GMU → GX → CP → ZAP（#358–#368）

参考项目 `refs/FoXLinne-UniXNU_marble` 的完整实现（Adreno740 全套 + `MarbleAdreno.cpp`
前端）已接入 0312 patch；SQE/ZAP/GMU 微码全部走 MARBLEFW1 RAMDisk，不进仓库。

- **#124/#125（CI #358/#359）**：GMU 固件回读失败定位为 70 s 后 16 MB 连续分配落在
  不可回读的高位页；改为 boot hook 早期预分配 GMU 缓冲、板级电源就绪后再启动。
  实机 checkpoint 10–26 全部 status=0：CX、GMU init=100、HFI、ARC/BCM 投票、
  **HFI command=30 status=0、GX OOB、RBBM status=1 secure=1、GMU initialization result=0**。
- **#360–#365**：接入完整 CP 栈（context/SQE/ring/submit/registers/publish/UserClient）。
  CI 逐轮修掉：preemption 接口版本不匹配、AdrenoPM4 头、NativeAdrenoCpu 缺失、
  trace 重复定义、GOP/pmap/boot-log 未定义符号（stub）。
- **#126/#127**：`marbleadspdelay` 让 ADSP 3 s 启动、GPU 20 s 启动；CP context 在
  Allocate 返回 `kIOReturnUnsupported`，现场 `CPU state page=16384 map=16384 tcr=226511a511`。
- **#128（CI #366/#367）**：确认本 port 为 16K VM 页 + 16K granule（TG0=2/TG1=1），
  放宽 4K guard 后 **checkpoint 31–37 全 0**（`status=0 step=7 routes=4 output_bits=36`）。
- **#129（CI #367）**：configure 全通——41/42、70–77、43/78/79、44 全 0；
  **`CP init=0 fence=1 seen=1 RBBM=1 fault=0`**；
  **`CP write=0 fence=2 seen=2 scratch=a7257475`**（GPU 实际执行了 ring 命令并回写 DDR）。
- **#130（同内核 + 本地重建 `a730_zap.mbn`）**：checkpoint 46=0、
  **ZAP PAS command=1/2/5 status=0**、checkpoint 47=0、secure exit fence=3=0、
  checkpoint 50=0（Publish 入口）；随后在 `pmap_remove_options` panic：
  4 KiB 解除映射范围违反 16K leaf 掩码。根因是 `dramPage/dramWord` 的
  `ml_io_map_unmappable(...,0x1000)/ml_io_unmap(...,0x1000)`。
- **#368（CI #368）**：临时 IO 映射改为按 `PAGE_SIZE` 对齐（探测块映射两页），待实机验证。
- 预算：**131/300**。GMU/GX/CP/ZAP 内核路径已达成；剩余为 Publish/UserClient 的
  16K 适配与 Metal 用户态（需要 Apple IOGPUFamily/IOAccelerator，当前自建内核未携带）。
- **#131（CI #368）**：pmap 修复生效，无 panic。`coherence dirty=64/64 attempts=1
  read=1024/0 write=1024/1024 status=0`（CPU↔GPU 一致性探测通过）；publishService 停在
  `armcpu_spi_attach` stub（kIOReturnUnsupported=-536870201）。GPU 服务前的 CP/ZAP/secure
  路径全部完成；剩余内核项为 GIC SPI 中断接入，用户态 Metal 还需 Apple IOGPUFamily/
  IOAccelerator 与 Metal 插件 addon。
- **#132（CI #369）**：`SPI 332 attached edge=0 slot=0`，checkpoint 51=0（Family）。
  随后 `OSKextLoadKextWithIdentifier("com.apple.iokit.IOGPUFamily")` 返回
  `0xdc008011`（自建内核没有 kext summary / Apple GPU kext），publishService 到此为止。
  GPU 内核驱动侧的公开边界：GMU → GX → Context → Ring → CP → ZAP → secure exit →
  一致性探测 → 服务 publish → SPI 中断接入 → Apple IOGPUFamily。
  预算 132/300。下一步是 Metal/Apple kext 工程，量级为多日。
- **#133（ios-target 第一次开机）**：这一轮换掉的是**内核目标**，不是启动参数——
  `-DXNU_TARGET_OS_OSX` 换成 `-DXNU_TARGET_OS_IOS`，SDK、链接地址、内存布局一律不动。
  三跳补丁后编出内核：`0314` 给 `vm_compressor` 的 app-swap 路径补 `CONFIG_JETSAM` 门
  （那两处只在 iOS 目标下才会编译），`0315` 让 `kextsymboltool` 允许导出内核里没有的名字
  （macOS 导出清单里有 `_mountroot_post_hook` 这类 iOS 内核没有的符号），`0316` 把
  内置 MAC 策略的注册从 `bsd_init` 提前到 `machine_lockdown` 之前。
  实机：内核启动到 `bsd_init` 后 panic，`Unexpected fault in kernel static region`，
  `pc=mac_policy_register+0x338`，写 `mac_policy_list.staticmax`（`0xfffffe00072a2fe4`）。
  该变量在 `#if !XNU_TARGET_OS_OSX` 下是 `SECURITY_READ_ONLY_LATE`，落在 `__DATA_CONST`；
  macOS 目标是普通可写数据。`0316` 修的正是这个顺序，待下次开机验证。
  同日测度：iOS 目标内核的 IOKit `_RESERVED*` vtable 占位槽 **455 → 0**，与 Apple 20H392 内核一致；
  20H392 kernelcache（`xnu-8796.142.1.703.8`）239 个 kext、IOGPUFamily 65.60.1、闭包 13 个真 kext、
  5,873 条带地址的导出符号。预算 **133/300**。
- 诊断提醒：`pull_logs` 读的是设备上**持久 ring**，panic 前没落盘时拿到的是上一次开机的日志。
  判断归属要看 ring 里的 `boot-args … marbletime=`，不要看文件时间。
- **#136（iOS 目标进系统）**：`0318` 放行 uid 99 的 dyld 共享缓存后，内核第一次走完
  `launchd → backboardd → SpringBoard` 全链路。证据：110 行之后的
  `MARBLE SR: dyld cache 'dyld_shared_cache_arm64' owned by uid=99; unsealed root, continuing`、
  `libignition: hello from launchd.1`、50 条 `backboardd` 输出、130 KB ring 里 **0 条 panic**。
  这一步的意义不是"能开机"，而是 **IOKit 的 ABI 已经换成 iOS 那套**：`_RESERVED*` vtable
  占位槽 455 → 0，和 Apple 原版 20H392 内核一致。GPU kext 仍然加载不了——它不在内核里，
  与 ABI 无关；下一步是把 13 个 kext 的 prelink 做进这个内核。

### iOS 目标：从"换宏"到"进系统"（2026-12-06，时间见下）

时间线。这一节是给接手的人看的"什么时候做了什么、哪一次成的"，
不写进 README，也不上网页。

**所有时刻均为 UTC+8。** GitHub Actions 的 API 给的是 UTC，比本地早 8 小时；
本节已换算过，抄日志时别把 `created_at` 原文当本地时间。

| 时间 | 事件 |
|---|---|
| 15:50 | 提交 `959ebc9`：给 xnu workflow 加 `xnu_target` 变体，**只换 `-DXNU_TARGET_OS_OSX` → `-DXNU_TARGET_OS_IOS`**，SDK、链接地址、内存布局一律不动。这一步的目标不是开机，是量一个数：IOKit 的 vtable 会不会因此对齐 Apple 的 iOS kext ABI |
| 16:29 | `#370` 首次 ios 构建，16:38 失败于 `vm_compressor.c`（`memorystatus_swap_all_apps` 未声明——只在 iOS 分支编译的代码用了 jetsam-only 变量） |
| 16:42 | 提交 `574efc5`（`0314`）：按 `CONFIG_JETSAM` 加门 |
| 16:44 | `#371` 失败，但诊断被 `wild:` 噪声占满（`wild: ` 含 `ld: ` 子串，被错误过滤器当成链接错误）。这一步白跑 |
| 16:54 | 提交 `9604eb6`：修错误提取器（排除 `wild:`、补 `Target not remade`、加"失败目标前 40 行"），并把日志尾 400 行传成 `build-tail.txt` |
| 17:08 | 提交 `95dfa39`（`0315`）：`kextsymboltool` 加 `-allow-missing-imports`，只对 ios 变体生效 |
| ~17:19 | **`#373` 成功**：iOS 目标内核**第一次编出来**。当日测度结果——`_RESERVED*` vtable 占位槽 **455 → 0**，与 Apple 20H392 原版一致；`_mountroot_post_hook` 等 macOS-only 符号消失。**编译器层面的 ABI 问题到此结束** |
| 17:30 | 第一次用该内核开机（`#134`）：panic 于 `mac_policy_register`，写 `mac_policy_list.staticmax` —— 该变量在 `!XNU_TARGET_OS_OSX` 下是 `SECURITY_READ_ONLY_LATE`，注册晚于 `machine_lockdown` |
| 17:35 | 提交 `143b205`（`0316`）：注册提前到 `mac_policy_initmach()` 之后 |
| 17:39 | `#374` 起跑（`0316`），17:47 成功 |
| 17:53 | 第二次开机（应用 0316 内核）：验证 MAC 策略注册已提前；仍有一条旧 ring 造成误判，教训是不看 `marbletime` 不能认领日志 |
| 17:54 | 第二次开机：panic 于 `vm_map_store_rb` hole 列表，`MACH_VM_MAX_ADDRESS` 用的是 `XNU_PLATFORM_MacOSX` 门（macOS SDK 恒定义）→ 128 TB vs iOS 67.6 GB 不一致 |
| 18:00 | 提交 `cced8fd`（`0317`）：把 `XNU_TARGET_OS_IOS` 从 macOS 分支排除 |
| 18:15 | 第三次开机：`initproc failed to start`，`/sbin/launchd` 找不到 `libSystem`。真因是 `shared_region` 拒绝映射共享缓存：**文件属主 uid 99 ≠ 0** |
| 18:27 | 提交 `7b19af3`（`0318`）：MARBLE 构建放行并打印；正解仍是构建期 `chown 0:0` |
| 18:43 | `#376` 内核制镜 |
| **18:45** | **`#136` 进系统**：`MARBLE SR: … continuing` → `libignition: hello from launchd.1` → `backboardd` 起、SpringBoard 起；130 KB ring，**0 条 panic** |

一句话总结这 3 小时：**在 macOS SDK 上实现 iOS 语义，凡是"按平台区分"的判断都可能用错依据**
（`XNU_PLATFORM_*` 还是 `XNU_TARGET_OS_*`），或者那段代码只在 macOS 下成立。
五跳（0314–0318）把这五类扫完了；`docs/GPU-AUDIT-2026-12-06.md` 有静态审查的结论。

## 2026-12-06 19:57 命名空间统一：SWEET → MARBLE

这台机器是 **marble**（Redmi Note 12 Turbo / SM7475），而 `SWEET` 与小米自家机型代号
`sweet`（Redmi Note 10 Pro，SM7150）撞名。按操作者要求，把项目内的命名空间整体改为
`MARBLE`：`SWEET`→`MARBLE`、`Sweet`→`Marble`、`sweet`→`marble`。

- 范围：`xnu/patches/*`（310 个，含文件名）、`scripts/`、`tools/`、`docs/`、`shim/`、
  `vendor/foxlinne-wifi/`、`.github/`、README 与三种语言的站点。共 **484 个文件、10,261 处**，
  另有 **301 个路径**改名。补丁 1,394 个 hunk 的行数计数全部重新校验一致。
- 影响启动参数：`sweetgpu=` → `marblegpu=`、`sweetprelink=` → `marbleprelink=` 等，
  镜像 cmdline 与内核解析同步改了；旧镜像不能再配新内核。
- **故意保留**：`/usr/libexec/sweetwpa`、`sweetwpa.conf`、`org.sweet.sweetwpa.plist`。
  这三个是内核在开机时写进设备根卷的真实文件名，已在盘上存在且 Wi-Fi 服务依赖它们，
  改名会破坏现有引导任务。
- **未改**：`verify/` 下历次实验的源码快照——那是归档记录，改写等于篡改证据。
- 说明：`docs/` 中引用的历史日志因此被统一规范化成 `MARBLE` 前缀，原文里的 `SWEET` 已不存在；
  若与早期日志逐字对不上，以本条为准。

### 改名撞车：两类，都已修

机械替换 `sweet`→`marble` 会撞上**项目里本来就叫 marble 的东西**。全量检测出两组：

| 撞车 | 说明 | 处理 |
|---|---|---|
| `SweetGpu/SweetGpu.cpp` vs `SweetGpu/MarbleGpu.cpp` | 前者是 bring-up 主体，后者是 GPU 类；改名后同路径，链接报 `_native_marble_gpu_start` undefined | 前者改名 `MarbleGpuBringup.cpp` |
| `sweet_touch.c` vs `marble_touch.c` | 前者是 **I2C** GT9896/Focaltech（568 行），后者是 **SPI** GT9916R 诊断（107 行）；两者都定义 `*_touch_init` | 前者整体改 `marble_touch_i2c.*`（文件 + 符号，7 个补丁） |

教训：全局改名脚本必须在替换后检查"目标路径是否重复"，并把**符号重名**（不只是文件名）
一起查；两次都是先由链接器/补丁器报错才发现。

### prelink 第一阶段通过（#141，21:05）

`MARBLE PRELINK: blob 0xfffffe0004004000..0xfffffe0006dec039, 18599 pointers rewritten (slide 0)`
——48 MB 的 kext 镜像**成功映射进 `__PRELINK_TEXT` 与 `__TEXT` 之间的洞**，
`0xfeedfacf` 在基址读到，18,599 条指向内核的指针按离线表改写完成，slide=0，
全程无 panic，系统照常进用户态。

这条路走通意味着：**不需要重新链接内核、不需要改页面大小**，kext 镜像可以跟
ADSP 固件一样从 RAMDisk 进来。剩下的问题是让 OSKext 认这份数据（`__PRELINK_INFO`
目前是 size 0 的占位段）。

### 让 OSKext 认这份数据：链接层的两个坑（#389，22:56 CI 绿）

0321 加了两处"把 plist 递给 `getsectbynamefromheader`"的调用，但 `#387`/`#388` 都死在链接：

```
Undefined symbols for architecture arm64:
  "marble_prelink_section(void const*)", referenced from:
      KLDBootstrap::readStartupExtensions() / readPrelinkedExtensions()
   (found _marble_prelink_section in marble_prelink.o, declaration possibly missing extern "C")
```

`libsa/bootstrap.cpp` 是 C++，块内 `extern const void *marble_prelink_section(...)` 拿到的是
C++ 链接，实现是 C（`_marble_prelink_section`）。补 `extern "C"` 又踩了第二个坑：
**链接说明只能出现在命名空间作用域**，写进函数体会被 clang 判 `expected unqualified-id`
——`#388` 只跑到链接，所以这一层是靠本地完整构建才暴露的。

定稿写法（`20beb42`）：声明放在文件顶 `#pragma mark Bootstrap Declarations` 之后，
两个调用点只留调用。本地用与 CI 同款的 dxb + 同一套补丁 + `xnu_target=ios` 完整构建，
`kernel.development.marble` 17,508,264 B，`_marble_prelink_section` 在、无 `__Z22…` 影子、
plist marker 恰好 1 次；`#389` CI 绿，`kernel-ios` 更新的产物 17,490,216 B。

### prelink 第 2 段：plist 被 OSKext 拿了，但条目比实体多（#142，23:05）

`MARBLE PRELINK: plist 3309568 bytes at 0xfffffe38db628000 served for __PRELINK_INFO,__info`
——0321 的 shim 生效，喂进去的正是 `out/prelink/prelink.plist` 的 3,309,568 B。
紧接着 `Kernel data abort`，`far=0xfffffe0004001158`。

定位：plist 是"整份照抄 Apple 的 `__PRELINK_INFO` + 正则平移所有地址"，于是 **239 条**全在，
而 blob 只装了 13 个真 kext。`mDNSOffloadUserClient` 那条的 load addr 是
`0xfffffe0004001140`（blob 基址 `0xfffffe0004004000` 之前 0x2ec0），
`+0x18` 正好等于 `far`——读它的 mach header 时踩空。7 条 `com.apple.kpi.*` 伪 kext 同样在基址前。

附带教训：**panic 轮次的 ring 不会落盘**。本轮 `pull_logs.sh` 拿回来的仍是 #141 的内容
（`marbletime=1796562227`，没有 plist 行），早 panic 只能靠 console 照片取证。

下一轮：裁 plist 到真正 rehydrate 的条目，并先解决"早 panic 如何留 ring 证据"。

### prelink 第 2 段打通：OSKext 会读我们的索引了（#150，00:48）

```
MARBLE PRELINK: blob 0xfffffe0004004000..0xfffffe0006dec039, 27395 pointers rewritten (slide 0)
MARBLE PRELINK: plist 2107269 bytes at 0xfffffe39ef210000 served for __PRELINK_INFO,__info
...
Darwin Ignition Sequence ... program: launchd
|backboardd| objc[59]: ...
```

不 panic、ring 有本轮身份、`can't perform kext scan` 全文件 0 次、系统起到 backboardd。
三次失败的真正原因各不相同，记下来免得重走：

1. `isInFileset()` 读 `kmod_info->address`：kext 字节里还是 Apple 地址。
   `kmod_info_t` 是 `pack(4)`，`address` 在偏移 **156**，8 字节对齐扫描看不到 → 改 4 字节对齐全 blob 扫描（27,395 条）。
   Apple 内核 `__TEXT` 紧贴区间的上界，所以**必须先判内核区间再判区间内部**，
   否则 18,599 条内核指针会被当成区域指针，rel 表里一条内核重绑都不剩。
2. `ml_static_mfree` 的页对齐断言不是 bootstrap 里的释放——那段在
   `CONFIG_KEXT_BASEMENT` 下根本没编进去。真凶是 `OSKext.cpp:2048`：
   非 Fileset 的 prelink kext 会被设 `deallocFunction = osdata_phys_free`，
   释放时对 ApplePMGR 的区间（`BLOB+0x2de80`、size 99496）调 `ml_static_mfree`。
   地址非页对齐，而且 blob 是 RAMDisk 映射，本就不该交还给 VM。
   `0323` 用 `marble_prelink_owns()` 把这段挡住。
3. `marble_prelink_setup()` 会被调两次（`0320` 在 bsd_init 一次、shim 一次），
   目前幂等，ring 里 `54790` 就是它；待把闩锁移进 setup 本体。

下一步：补 7 个 `com.apple.kpi.*` 伪 kext 的条目——13 个真 kext 里
corecrypto / CoreAnalyticsFamily / IOSurface 都停在 `0xdc00800e`（缺 `com.apple.kpi.mach`），
IOGPUFamily 同理。这是打开 GPU 的最后一道。

## 2026-12-07 —— Apple kext 在本内核里跑起来

从 kernelcache 复原的 13 个 kext 走通完整链条。四个关键修正：

1. **整片搬运代替逐 kext 拷贝**。Apple 把多个 kext 的 `__TEXT`、字符串与 `__DATA_CONST` 合到
   共享页；只拷闭包自己的段会让 `OSMetaClass` 拿到空类名和一个函数指针当超类，随后在我们内核的
   构造函数里 data abort。改成搬 `__PRELINK_TEXT`/`__PLK_*`/`__PRELINK_DATA` 共 48,185,344 B 后，
   `x1` 立刻读到 `"IOReportHub"`。
2. **`kmod_info` 的四个地址字段显式重定位**（pack(4) 布局，4 字节偏移会被"相邻窗口已认领就跳过"
   的规则漏掉）。
3. **跨 kext stub 绑定**：`__stubs` 里 16 个 GOT 槽是 0（Apple 也 0，靠开机绑定，而这颗 xnu 没有
   `kxld_link_split_file` 调用点），kext 的 `LC_SYMTAB` 又被剥空。解法是用 KDK 里同名 macOS kext
   的间接符号表，并用调用点签名配对核对顺序（`tools/kext_stub_map.py`、`kext_stub_bind.py`）。
4. **内建/剔除决策**：IOSurface 是内核内建的（否则重复注册 `IOSurfaceRootUserClient` 会 panic）；
   AppleImage4 在 `mix-n-match` 策略上 panic，与 AMFI 一起从闭包剔除并删掉依赖边。

沿途按顺序修掉：`register_kmod` 的空 `kmod_info`、`trace_internal.h:38` 的 dso 断言、
`prng_random.c:401` 的 PRNG 二次注册。

结果：`validate passed` 7 个，用户态到 backboardd，ring 1809 行无 panic。
IOGPUFamily 已装载、等 provider。

遗留：第一遍校验读到段 `vmaddr=0`（`magic`/`ncmds`/`vmsize` 正常）根因未定，现用"校验前重放
reloc 表"绕过。

## 2026-12-08 —— Metal 交出设备：M0、M1，以及那堵墙

iOS 16.7 的 Metal 第一次在这台机器上返回了非 nil 的 `MTLDevice`，队列也交了出来。
逐条钉住的发现：

1. **插件契约只有四条**：是 `_MTLDevice` 子类、声明符合 `MTLDevice`、声明符合私有的
   `MTLDeviceSPI`、`-initWithAcceleratorPort:` 返回非 nil。前三条的失败是两条断言
   （`MTLAddDevice` 834/835 行），第四条的失败是一个空指针。`class_addProtocol` 就够——
   `conformsToProtocol:` 读协议表不读方法表。
2. **Metal 自己会加载 `MetalPluginName` 指向的 bundle**。此前只是静态推断，这次用
   `+load` 的 ring 标记证明：标记出现在探针手工 `-load` **之前**。
3. **只有设备必须是私有类的子类**。队列一旦继承 `_MTLCommandQueue`，就继承了它六十个
   方法，而它们都去读 Apple 真正 init 才会建立的 ivar——崩在空指针。参考项目的
   `NBQueue : NBObject` 不是随手写的。
4. **`acceleratorPort` 决定合成方式**。返回 0 时 SkyLight 走 `CompositorSW`；我们返回
   服务端口（`0xa07`）。
5. **墙在队列之后**。补完 `setSubmissionQueue:` / `setCompletionQueue:`（dispatch 对象
   不能 `OBJC_ASSOCIATION_COPY`，那会 `copyWithZone:` 崩）之后，崩点落进
   **Metal.framework 自己的 `__TEXT`**（`0x181a39c18`，`ldr x8,[x0]`，`x0=0`），而且
   给队列补真实状态后**同一地址同一指令**。崩点不随接口变化移动，说明 Metal 要的是
   对象图（ivar 里的 device / descriptor / dispatch 对象），不是"长得像"。
6. **顺带证实**：backboardd 的 CoreAnimation 与 mediaserverd 真的在调
   `MTLCreateSystemDefaultDevice`（6 次 / 12 次走到插件）。代价是这两轮 SpringBoard 起不来。

于是转后端。CI 里编出 `libadreno_metal_bridge.a`（上游 `0ae5817` + `AdrenoMetal bfb49d4`
+ `metal2vulkan 87a869f7f`，231 个 `nmb_*`，130,795,032 B，`-dead_strip` 后 13.5 MB），
链进插件后真机跑通：`type 0x4d000041` 在探针、backboardd、mediaserverd 及其每次 respawn
里都出现，说明 **13.5 MB 的 Rust 静态库在这台 iOS 16.7 上加载并执行**；失败标记读出来是
`"Vul"`——`nmb_last_error()` 以 "Vulkan" 开头，卡在没有 Vulkan 驱动。

沿途的 CI 教训也记在 `metal-bridge.yml` 注释里：push 事件下 `inputs.*` 是空、target 要装到
脚本写死的 1.98.0 上、job log 与 annotation 都是 JS 渲染读不到（日志改走 `out/` + `ci-logs`
分支）、分支不能收 >100 MB 的二进制。

下一步：Turnip（`libvulkan_freedreno.dylib`，mesa freedreno + 上游的 Darwin 后端，
pin `c823a83e8f`），以及把内核侧一律回 0 的 accelerator client 换成 AdrenoPM4 的
上下文/ring。详见 `docs/metal-m0-2026-12-08.md`。

## 2026-12-09：GPU 执行了第一条 Metal 命令

**开机 245–274（GPU 专用配额）。** 这一段从「桥报 Vulkan 不可用」走到
「Metal 的 blit 命令在 Adreno 725 的 CP 上执行完」。

1. **Turnip 从没被铺进 bundle**（245–248）。`0364` 只写了 staging 代码，
   却没给 `libvulkan.bin` 在 `marble_kernel_firmware.c` 的 `files[]` 表里留槽位，
   于是 `marble_kernel_firmware_get()` 永远失败、staging 静默跳过。
   补上槽位（`0365`）后第一次看到
   `MARBLE METAL: turnip staged error=0 bytes=17932592`。
2. **`IOServiceOpen(0x4147)` 被我们自己拒了**（251–252）。Turnip 的 Darwin KNL
   用 `NativeAdrenoPluginOpenType = 0x4147`（"AG"）打开 GPU 客户端，
   而 `newUserClient` 只放行 `1` 和 `0x08000001`——返回 `0xe00002c7`。
   把它接到树里本就存在的 `native_adreno_new_user_client()`（NTNL tunnel + 16 个
   ABI 方法 + BO view + `clientMemoryForType`）之后，打开通过。
3. **ABI 是 v2，不是 v1**（254）。`dw_open_connection` 里
   `cmp w8, #0x2` 是硬性版本闸门；我们报 `abi=2` 正好匹配，版本假设排除。
4. **内存类型那一层才是真闸门**（262–268）。桥的 `floor::check()` 对物理设备是
   `accepted`，拒绝来自 `memory_types(device, capabilities)`——它用**真实 buffer**
   的 `memoryTypeBits` 选类型。给 Turnip 打补丁把 `HOST_CACHED` 或进
   「host visible + coherent」的类型后，`types chosen` 通过。
   补丁经 `turnip.yml` 重编（CI run `48192551373`），并登记进 UniXNU 的补丁序列
   才过得了它的守卫。
5. **桥在所有进程里打开成功**（269）：`0x4d000042` 17 次，
   `probe` / `backboardd` / `mediaserverd` 都拿到 Vulkan 设备与命令队列。
6. **Metal 对象图补到能提交**（270–273）：`newBufferWithLength:` 原先直接返回
   nil（插件里根本没有 MTLBuffer），补上 `nmb_buffer_new` 之后有了真实 BO；
   命令缓冲/编码器接 `nmb_command_buffer_*` / `nmb_blit_encoder_new`。
   一次 `fillBuffer:range:value:` 走完：
   `MARBLE SUBMIT: buffers=1 queue=0 bytes=1148`，读回 `first=ab`。
   **这是整条链路的第一次真实 GPU 提交**：
   Metal → metal2vulkan → Turnip → NativeAdreno ABI → `NativeAdrenoSubmit` → CP。

沿途的判据都留在 ring 里（`MARBLE FLOOR` / `MARBLE SUBMIT` / `MARBLE DEVINFO`），
不再需要靠推断。下一步：present（`0x4d000033` 仍为 0）与 Metal 的对象图其余部分，
参考项目 `AdrenoMetal` 的 `NativeAdrenoMetalPlugin.mm` 可对照。

## 2026-12-09 13:00–15:20：参考前端第一次把帧送到 CP，画面出现一次（boot288–306）

接着 WorkBuddy 在 429 前的最后一步（"在 `darwin_queue_submit` 入口加 fprintf"）。

### 1. 提交失败的真因：方法号/标志位撞车（boot286–288）

- boot286：`turnip darwin submit: waits=0 signals=1 cmds=1`，进了 KNL，但内核
  `MARBLE ABI: method=5` 一次都没有。
- boot287：`kr=0xe00002c2 method=19 in=4080 manifest=1 flags=0xb`。

本内核的 `NativeAdrenoABI.h` 与方法 19 / flags bit3 的含义比 Turnip 编进去的旧：
本内核 **方法 19 = `BoCpuMapTask`**、**bit3 = `TaskCpuMap`**（内核给 tunnel 客户端置这一位），
Turnip 读成 **`SubmitManifest`**，于是 4080 B 的 manifest 发到方法 19，被尺寸检查拒掉。
补丁 `patches/mesa/0003-turnip-darwin-kernel-abi-no-manifest.patch` 把 manifest 改成
显式开关（`TU_DARWIN_SUBMIT_MANIFEST`），默认走方法 5。

boot288 结果：

```
MARBLE ABI: method=5 in=3104/3104 out=8/8
MARBLE SUBMIT: #1 buffers=1 queue=0 wait=0 bytes=1148
marblemetalprobe: r0 completed status=4 err=- first=ab
```

**参考前端的整套 Metal 对象图第一次把工作交到 CP 并正确完成**；同一轮 backboardd
也 `ref open -> device` 并有真实提交。

### 2. 管线墙：CA 的 layered pass 指向 XR10 两平面附件（boot289–296）

backboardd 随后崩在 `Metal failed to build render pipeline`：

```
NBPD v=downsample_blur_vert_lph f=downsample_4_frag_lph
NBPD c0 fmt=550     ← MTLPixelFormatRGB10A8_2P_XR10
error: Unsupported { feature: Format ... at Color(0) }
```

拒绝点在 `metal2vulkan` 的 `lower/fragment/color.rs` / `pipeline/link/graphics.rs`：
扩展范围附件的 framebuffer fetch 未实现。排查并**排除**：

- 设备能力位 `supportsExtendedXR10Formats`（boot291/292/294 显式覆盖为 NO）：
  CA **从不查询**这个 selector；顺带修掉一个真 bug——原 `installAnswers` 对
  `_MTLDevice` 继承来的方法 `class_addMethod` 被跳过，那段"Poster 之外关掉 XR10"
  的逻辑从未生效；
- `NBTEX`/`NBSURF`/`NBPASS`（boot290/301/305）：backboardd 崩溃前**从未创建**过
  ≥500 格式的纹理，也没有这样的 pass——550 只是 QuartzCore 自己烘焙的管线描述符；
- 调用栈（boot293）：`QuartzCore+1039264` → 是 CA 自己的管线加载器。

### 3. boot296：**画面第一次出现**（用户确认，并上手操作过）

前端把管线描述符里 ≥500 的附件格式临时替换为 `MTLPixelFormatRGB10A2Unorm`(90)
（`NATIVE_METAL_PLAIN_XR`，默认开）：

- `render pipeline refused` **0 次**，`Metal failed to build render pipeline` 消失；
- backboardd 成批提交，`MARBLE SUBMIT` 从 5 次涨到 8 次，每帧后 method=6 等 fence；
- 屏幕上出现可交互画面（用户实机确认）。

### 4. 之后的冻结链（boot298–306，内核打点）

```
MARBLE SMMU OBSERVE: ctxfsr=0x402 far=0xc002c000 fsynr=0x1f0001
MARBLE VM POISON: vm=… status=0xb(Fault) stage=11/30
MARBLE FREE UNMAP FAIL: handle=… status=0xe00002ca (IOError) / 0x2d8 (NotReady)
MARBLE OPEN REFUSED: backboardd type=0x4147 mount=1 step=1 code=0xe00002ca
```

- 故障 VM 是 **backboardd 的第 4 个连接**（`MARBLE VM NEW` 与 `MARBLE SUBMIT VM`
  的 vm 指针可对齐），其 IB 在 `0x10183c000`；
- 对前 16 次提交**逐字扫描 IB**：`0xc002c000` 从未出现（`hits=0`）——是 GPU 侧
  用"基址+偏移"算出来的，不是驱动直接写进命令流的；
- 故障后 `createVm` 失败（`step=1`，`0xe00002ca`），于是**任何进程都无法再拿到
  GPU**：backboardd 重启后也打不开 → 黑屏不可恢复。

最后 3 个 IB 已由 `NativeAdrenoFaultIbDump` 落进 ring（`MARBLE FAULT IB`/`MARBLE FIB`）。

### 5. 预算

boot286–306 共 21 次，累计 **306/350**（用户把 300 追加到 350）。

### 6. boot307–313：从"黑屏不可恢复"到"只闪屏"，用户实机确认

- **boot307/308**：`createVm` 失败点先显示 `attach, 0xB(Fault)`，清除 sticky FSR 后变成
  `0x730(StateMismatch)` —— 说明故障后共享 SMMU 上下文 bank 再也过不了 kit 的镜像校验。
- **boot309–311**：尝试在客户端关闭时 `abandon` 毒化的地址空间（清 FSR/TTBR0、释放
  隔离的表页与 BO）。释放路径通了（`CLIENT ABANDON ... abandoned=0`），但新连接
  仍卡在 `step=0x730`，且**共享的内核缓冲被故障隔离**导致 `step=4 (map kernel buffer)`。
- **boot312**：给参考项目自带的恢复链加打印，得到决定性事实——
  `MARBLE VM POISON: … hangs=0 restarts=0 failed=0`：
  `nativeAdrenoHangcheck`（500 ms 轮询）**从未触发**，因为 SMMU 故障在下一次表操作
  （`observeCheap`）就被看到并毒化，远早于轮询。
- **boot313**：把参考项目的恢复——`NativeAdrenoGpuContext::endFault`（msm
  `arm_smmu_context_fault`：CB_RESUME 终止、写回 FSR）+ `NativeAdrenoSubmit::recover`
  （GPU 复位 + 按 fence 重放）——**直接接到 `NativeAdrenoVm::fail()` 的 Fault 分支**。
  恢复成功则不毒化，调用方拿到 `kIOReturnBusy` 重试。

boot313 统计：

| 指标 | 之前 | boot313 |
|---|---|---|
| VM POISON | 16 | **0** |
| backboardd 崩溃 | 20+ | **0** |
| OPEN REFUSED | 14 | **0** |
| GPU 重启成功 | 0 | **13（全部 status=0）** |

**用户实机确认（16:13）：不再冻结，只剩闪屏。**

附带线索：故障地址低 20 位恒为 `0x002c000`，高位在 `0x6/0xa/0xc` 间变化——
越界访问的形状是"某个基址 + 0x2c000"，为后续消掉 13 次/轮的 GPU 重启留下入口。

预算：boot286–313 共 28 次，累计 **313/350**。

## 2026-12-09 晚：故障地址追踪 boot317–329

延续 boot313 的自愈修复，目标是把 `0xc002c000` 的周期性 SMMU 故障消掉。

### 已确认

| 项 | 证据 |
| --- | --- |
| 地址固定 | 全部故障集中在 `0xc002c000`（多数）、`0x6002c000`、`0xa002c000`，低 20 位恒为 `0x2c000` |
| 故障在客户端上下文 | `global=0`，`id0=0x4c017e18` 是 SMMU 的 IDR0，不是流 ID |
| 页表正确 | 故障点打印 `installed` 与报障 VM 的 `ttbr0`：9 次里 7 次 `same=1`，切表机制排除 |
| 流槽路由正确 | 故障点 SMR/S2CR 表：SID `0/1/0x400/0x401` → bank 20，GMU SID 5 → bank 21，空槽 `s2cr=0x20000` |
| GPU 自身无错误 | `RBBM_STATUS=1 irq=0 CP_HW_FAULT=0/0 PROTECT=0/0`，UCHE_OOB(bit24)/CP_HW_ERROR(bit9) 均未置位 |
| CP 位置 | 故障时 CP_IB1 `rem=0`，多数停在 20 字节小 IB（turnip 的 `CP_EVENT_WRITE7` CACHE_FLUSH_TS）之后 |
| 不在提交流里 | 整个 IB + 两层子 IB 扫描无字面量，IB2 扫描也未命中 |

### 已排除

- **页表切换竞态**（`same=1`）；
- **流槽未释放 / SID 缺失**：按 alioth 的规范化（attach 前把 `s2cr=0x000203ff` 归一为 `0x00020000`）已加入，故障仍在；
- **32 位截断的活映射**：故障点四档候选 `inside=0`。

### 顺带修复的真实隐患

`NativeAdrenoVm::peekWords` 在 iova 未 4 字节对齐时会经 `dramWord` 做未对齐读，内核数据中止
（boot328 末尾的 panic 即由此触发，pc 落在 `CommandProcessor::dramWord+44`）。已加对齐保护。

### 剩余假设

1. UCHE 脏行回写：flush 事件后把过期 BO 的行写回，被 SMMU 拦下（能解释 `irq=0`）；
2. 某条命令用 32 位地址字段指向了首 4 GiB（故障地址 < `GpuClientVaStart=0x100000000`）；
3. GMEM/UCHE 光圈访问被翻译（`0x60000000` 正是 GMU 光圈基址；但 alioth 试验表明直接配置
   `UCHE_GMEM_RANGE` 反而触发 UCHE_OOB，不可照搬）。

预算：boot317–329 共 13 次，累计 **329/350**。

## 2026-12-09 深夜结论（boot331–344）

### 决定性纠正：FAR 是 64 位，之前只读了低 32 位

kit 里 `fault_address` 是 `uint32_t`、只读 `0x60`。补上 `0x64` 后真实地址：

`0x10c002c000`（多数）、`0x30a002c000`、`0x0a002c000`；去掉常量偏移 `0x2c000` 后基址均为
**256 MiB 对齐**。`fsr` 有 SS 位（stall），`wnr=0`（**读**），`fsynr=0x1f0001`（SID 1）。

### 已排除（均有一致可复现的开机证据）

- 流槽/SID 路由：SMR/S2CR 正确（GPU 四路→bank20，GMU SID5→bank21，空槽 0x20000），
  alioth 式槽位规范化无效；
- 地址字面量：全部提交缓冲 + 两层子 IB + 状态组跟随，零命中；64 位成对形态也没有；
- 32 位截断的活映射：四档窗口 `inside=0`；
- 最近映射/解映射：跨 VM 64 项环形记录，零命中；
- 缓存脏行回写：访问是读；
- **预抢占**：默认 `preemptMode=2`，用 `sheng-gpu-preempt=0` 关闭后故障仍在。

### 关键结构：报错 VM ≠ 持有 bank 的 VM

直接读 context bank（`0x58/0x60/0x64/0x68/0x20/0x24/0x34`）的原始快照显示：

```
fsr=0x40000400 far=0x10c002c000(lo=c002c000 hi=0x10) cidr=0
ttbr0=0x100008c1ab4000  (ASID 16)   vm=0x140008c56e4000 (ASID 20)  same=0
```

三次故障依次为 硬件 ASID 16 vs 报错 20、16 vs 22、22 vs 24。所有进程 VM 共用一个 bank，
**谁先 observe 谁就报故障**——所以此前的内容扫描一直在扫错的 VM。

### 属主空间检查：地址同样不存在

按硬件 ASID 建立全局映射表后，在属主（ASID 16，52 个活映射）中检查：

```
MARBLE OWNER: asid=16 live=52 hits=0 far=0x10c002c000
```

即该地址不在运行中那张表里、不在任何进程空间里、也不在最近释放的区间里；而分配器当前最高
只用到约 4.5 GiB，该地址在 71.9 GiB。**结论：这是计算出来的野地址，不是任何曾存在的缓冲区。**

### 尚未定位

读访问 + 256 MiB 对齐基址 + 固定 `0x2c000` 偏移，最像是某个 descriptor/寄存器里的基址被算错，
但该结构不在我们能跟随扫描的 BO 里（可见 BO 仅 11 个，内容扫描零命中）。

### 现状

boot313 的自愈链（`endFault` → `CB_RESUME.TnR` → GPU 复位 → 重放）工作正常，设备可用，
剩余表现为每次复位带来的偶发卡顿/注销。预算：**344/350**，剩 6 次。

## 2026-12-09（晚）Audio：参考实现整体移植，真机出声

### 方案

用户选定：**保留既有 `marble_glink.c` 传输层**，把参考项目 `FoXLinne-UniXNU_marble`
的板级层与协议栈**原样**叠上来，而不是再引入一套 GLINK。

- 新增 `iokit/Kernel/arm/MarbleAudio/`：`MarbleAudio.cpp`（GENI SE15 I2C、AW88263 ×2、
  AudioReach TDM 96 kHz PCM32、`/dev/marble-speaker`、SMMU stream SID 0x1801 /
  IOVA 0x30000000），以及 `audio/ShengGpr.c`、`audio/ShengAudioReach.c`、`GeniI2c.c`
  与全部头文件，与参考逐字节一致。唯一新增的桥是 `MarbleAdspShim.cpp`：用既有
  GLINK 实现参考的 `marble_adsp_channel` / `marble_adsp_send`。
- `MarbleAdsp.h` 的语义是"发送排队、由 DSP 线程发出、调用者不等"，所以
  `marble_glink.c` 增加了 16×512 B 的带锁发送队列；`g_client_pump` 线程常驻 drain RX
  （探测函数返回后 FIFO 再无读者，参考栈的回包全靠它）。`marble-audio=` 非零时跳过旧
  APM/功放/合成音诊断——同一通道不能有两个协议主人。
- `bsd/dev/marble_adsp.c` 在 GLINK 探测之后调用 `marble_audio_bringup()`；`marbleaudiosoak`
  （默认 120 s）把 PSCI 自动复位推迟到音频运行之后。
- 冲突修复：参考导出的诊断数组 `marble_audio_probe[64]` 与本树 `marble_audio.c` 的
  `marble_audio_probe()` 同名，旧函数改名 `marble_audio_legacy_probe`。

### 用户态 HAL

`userland/audio/marble_audio_plugin.c` 改写为参考的包协议：`/dev/marble-speaker`，
32 字节头 + 每帧 48 kHz 立体声复制成两对 PCM32（96 kHz 采样保持），StartIO/StopIO 发
START/STOP；另加固定 **-15 dB** 余量（见下）。HAL 不再靠宿主机写 HFS：歌曲、30 秒铃声版
与插件二进制都打进 MARBLEFW1，由 `bsd/dev/marble_audio_install.c` 在 `bsd_init`
（root 已挂、launchd 未起）写进根卷。

### 逐次开机的结论（345–357）

| 次数 | 镜像 | 结果 |
|---|---|---|
| 345 | a1 | panics：旧 prelink 表按 GPU 版内核符号生成，加入音频代码后全部错位（`ncmds=174335293`、`Failed to free prelink info`、pc 落进 `graph_open`）。修复：用新内核重跑 `tools/prelink_build.py`（391,106 条重定位） |
| 346 | a2 | 不再 panic；但 `marble_glink_probe()` 的 `out:` 自带 PSCI 复位，音频线程还没运行就重启了。修改：`marble-audio` 非零时 glink 不复位，由 `marble_adsp_thread` 在 soak 后复位 |
| 347 | a3 | DMA stream=1801、两颗功放 `id=2032`、DSP channel up；`stage=-5` 图 open 超时。根因：`marble_glink_client_start()` 早于 `marble_adsp_channel()` 的 attach，`g_client_recv` 还是 NULL，pump 没起、发送队列的锁也没建，客户端一包未发 |
| 348 | a5 | 修 pump 启动（改在 attach 内）后 pump 起来、`DSP audio framework ready`、6 条图控制包全发；但出现 **1353 条 `remote VERSION 0`**：pump 与电量线程**同时 drain 同一个 RX FIFO**，advance 互相吃包导致解析错位。`marblegpu=0` 下 GPU 故障链（SMMU CLEAR / OPEN REFUSED / backboardd 崩溃→黑屏）全部为 0 |
| 349 | a6 | RX 读+advance 用 `g_rx_mtx` 串行化，VERSION 风暴消失 |
| 350 | a7 | 歌曲随镜像落到 `/private/var/mobile/Documents`（9,265,666 B）；仍未出声 |
| 351 | a8 | **第一次真机出声**。关键：新目录 `MarbleAudio.driver` 不被这套系统的 HAL 扫描接受；改为覆盖 Apple 的 `AppleAOPAudioPlugin.driver`（plist 的 `CFBundleExecutable` 同步改成 `AppleAOPAudioPlugin`）。`output started 1..8` |
| 352–355 | a9–a12 | 响度与冷启动定位：HAL 默认音量会被 iOS 改写成 1.0，调默认值无效；改为独立固定余量。a12 环峰值为 0，暴露"没 START 就没数据"的真相 |
| 356 | a13 | 增加"节点出现后补发 START"；环峰值非零，但冷启动仍要等 |
| 357 | a14 | 节点改为板级线程一启动就发布、写入门槛去掉 `graphsReady`；冷启动约 2 分钟（DSP 图就绪）直接出声，无需按音量键；锁屏/解锁立即恢复 |

### 测量

- `MarbleAudio: ring peak=` 每 20 个 buffer 记录环内峰值（Q31 满幅 2,147,483,647）。
  -15 dB 下峰值约 2.2 亿（≈ -20 dBFS），说明数码侧不炸；最大音量轻微破音来自参考
  Music 功放配置未做本机调音（没有 iPhone 的 speaker protection）。
- HAL I/O 周期 `TIMESTAMP_PERIOD` 从参考的 16384 帧（48 kHz 下 341 ms）改为 2048 帧
  （42.7 ms）；内核侧 8×10 ms 周期槽未动。
- `marblegpu=0` 时整套音频可稳定运行到 soak 结束；GPU 打开时 backboardd 崩溃循环会让
  屏幕变黑（与本轮音频无关，见 GPU 章节）。

### 当前状态与待修复

- ✅ 冷启动约 2 分钟后真机出声；铃声/键盘/媒体同走一个 Speaker 设备；锁屏/解锁不丢声。
- ⚠️ 最大音量轻微破音 —— 待修复（本机调音/功放增益）。
- ⚠️ 听筒（receiver）未做，所有类别共用 Speaker 一个输出端口。
- ⚠️ 文件.app「我的 iPhone」打不开：系统没有本地文件提供者；铃声版虽落在
  `iTunes_Control/Ringtones`，但设置子菜单会 FC（GPU 关闭下的 UI 问题）。
- ⚠️ GPU：周期性 SMMU context fault 及 backboardd 崩溃循环 —— **待修复**。
- 预算：357/500。

### 复现

```bash
# 内核与插件
bash /Users/huxiaoshi/WorkBuddy/2026-12-06-21-48-18/.workbuddy/tmp/build_local.sh
cd userland/audio && ./build.sh

# prelink 必须用当前内核重算，否则 boot 必 panic
python3 tools/prelink_build.py \
  /Users/huxiaoshi/Desktop/marble-ios/work/iphone-x-recon/artifacts/kernelcache-20H392.macho \
  out/kernel.local --out-dir out/prelink

MUSIC_FILE="<song>.mp3" RINGTONE_FILE=out/media/chitchana30.m4a \
KERNEL=out/kernel.local CPUS=8 D22AP_ADT=<d22ap.adt> \
bash scripts/mkimage.sh marbleprelink=1 marblegpu=0 marblegpudelay=2000 marble-audio=3

bash scripts/boot_one.sh images/audio-a14.img metal-audio14
```

## 2026-12-12 HAL OOB OPEN hang：配置缺陷修复，check1/check2 通过

两份 AUDIT-REQUEST 把 `cmd=0xe` 错认作半个 TX_DATA、把 `0x9` 错认作 intent
请求；实际分别是 RX_DONE_W_REUSE 与 TX_DATA，真正 intent 请求为 `0x7`。
源码审计及离线执行确认尾包应前进 8 字节，不应跳包、加 intent 或无限 spin。

真实缺陷是 profile=2 直接进 HAL 而绕过 guard，且底层 S1/IOVA/SHM 消费者仍只读
原始 cmdline，profile 未提供默认值。新增共享 resolver、恢复历史验证过的
IOVA `0x1ffe8000` / SHM high=1 / AP=3，统一 guard 并拒绝电池/第二协议 owner。
新增 `marblehalcheck=1`，只做 OPEN/CLOSE/UNMAP，无功放/PCM 提交。
源码提交 `5a1a6f8`（本地 dxb），固定 overlay、工具及冻结判据提交 `2729258`。

check1 只启动一次：image SHA `0794e230…bad51f4`，新 ring
`marbletime=1797082397`、total=`156870`、seq=`232`。三条控制应答均 0，
`halcheck open=1 close=0 unmap=0`，主动 `PSCI SYSTEM_RESET` 后返回正常 Android。
同样 `RX_DONE / avail=8` 之后实际收到 OPEN 成功回复，实机否定“半包卡死”。
旧轮的最终硬件复位源仍未知，不能凭无 panic 文本认定 watchdog。
详见 [check1 result](../../verify/audio-hang-repair-20261212/check1-result.md)。

check2 使用相同源码/内核/prelink，只将 `marblehalcheck=0`。镜像 SHA
`92a992d7…9815bbbec9`，ring `marbletime=1797084930`、total=`164093`、seq=`337`。
OPEN/PREPARE/START/STOP/CLOSE/UNMAP 六条控制应答全 `status=0`；数字路径
`attempted=30 sent=30 done=30 reject=0 fault=0`；`source=4096 silence=26624`
（一次内核合成 1 kHz tone，其余静音），输入/输出峰值 8000/250。功放保持关闭，
没有 HAL 用户态 PCM 或听感证据。teardown 全通过，记录主动 PSCI 复位并返回 Android。
因此当前结论是：profile/S1/IOVA/SHM 与入口 guard 修复后，原 OOB hang 场景及
完整 bounded 数字 buffer 所有权链路两轮通过；旧轮具体硬件复位来源仍未知。
check2 判据及结果见 [`criteria`](../../verify/audio-hang-repair-20261212/check2-criteria.md)
与 [`result`](../../verify/audio-hang-repair-20261212/check2-result.md)。新增总计 2 次；
旧工程绝对开机总数未统一，不伪造预算数字。注意两轮 `marbleaudioprobe` 均为关；
check2 的 PCM 是内核合成音，未验证 mediaserverd/IOAudio2。后续用户选择低延迟的
IOAudio2 mapped-buffer 路线；旧 AudioServerPlugIn `/dev/marble-speaker` 路线不再混入。

## 2026-12-13 IOAudio2 stream buffer mapping：完成本地实现与 build，未上机

从 iPhone X 20H392 kernelcache 还原 `IOAudio2Family` 并静态反汇编
`IOAudio2DeviceUserClient::clientMemoryForType`：低 4 位组 0（type 0/1）返回同一个
per-user-client `0x10000` 状态描述符；组 1 以低 28 位作为 stream ID 转发给输出流映射
方法，因此 stream 200 的映射类型是 `0x100000c8`。status 字段与 sample ownership
协议仍未确认，不依据未知字段驱动 feeder。

`MarbleAudioProbe.cpp` 已为 stream 200 预建 512 帧 × 4 B = 2048 B 的共享映射缓冲，
只处理精确的 `0x100000c8`；type 0/1 改为复用每个 user client 的一个状态描述符。
selector 6 的 active=0 只读输出 512 帧摘要（nonzero/peak/hash），不打印 PCM、
不送 AudioReach、不操作功放，也不触碰旧 `/dev/marble-speaker` 插件。

完整本地 XNU 编译成功，最终 kernel SHA256 为
`9df736fcef47a63b0d27bb7623c07fda37f00d938c8670ea3a7b73d72f62b903`；三个新增 marker
各 1 次，新增代码无编译警告。`IOMethod` 函数指针转换与未用 `marble_a2_args` 警告
在基线已存在。已打包但尚未启动 IOAudio2 专属镜像
`images/audio2-probe-20261213.img`，SHA256
`0dee2a7df9519d24fda4d6053478674611e665e75448d719ac19304281144b79`，cmdline 491 字节、
`marbletime=1797098781`；真实 mediaserverd PCM 与 AudioReach feeder 仍未验证。实机前置
核验已通过：Android `sys.boot_completed=1`，HFSX `HX`/4096 B/total `4194304`/free
`431566`，旧 ring 身份 `marbletime=1797084930`。下一步才是单次 `fastboot boot`，实测
`0x100000c8` map 和 stop witness。

## 2026-12-13 IOAudio2 notification gate：修复并冻结一次 map probe

针对 0367 未出现流类型 map 请求，继续核对 20H392 HAL 开连接流程和 XNU
`IOUserClient::registerNotificationPort`：CoreAudio 在 map 前注册 notification port，XNU
默认实现返回 `kIOReturnUnsupported`。新增 0369 override，仅接受 notification type 0，
替换/关闭/free 时平衡 send-right 生命周期；type 0 状态描述符保持原处理。新增 XNU
`mapClientMemory64` 返回后 witness，记录 target PID、memory type、实际 map 成败和大小，
不再把 descriptor 返回当 VM 映射成功。

也检查了 GitHub 上 Chengdong-Yu/PongPower 的公开 `PongIOAudio2.h`（commit
`c37179ed12ba7f981b2b088aea482b969085eb84`）：该原生 IOAudio2 user client 对 type 0
notification 返回成功，并以 retained memory descriptors 暴露状态/输出映射。这支持先解除
通知失败门、再观察真正 VM map 的实验顺序。其设备是 Pong/SM8475，CoreAudio/XNU 与本项目
20H392 不同；stream ID 与 status ABI 不能照抄。AppleWiki selector/type 说明只作协议线索，
本轮用 20H392 kernelcache 分派规则判 `0x100000c8`。两条参考都没有替代本机实测。

0369 host test 首次暴露测试替身与 host SDK 的 `mach_port_t` 定义冲突；改用独立测试名后
完整重跑通过：patch replay 的三份源码逐字节相同、18 组 GLINK/探针隔离组合、notification
端口生命周期、stream 类型过滤、per-client buffer、S16 snapshot 和实际 map 成败输出均通过；
所有提取代码用 `-Wall -Wextra -Wformat=2 -Werror` 编译。全量本地 XNU build 已完成，构建产物
SHA256 `453e0693b8f38f951e604dabc7daeea86b61b81d95628420fa7425f57123f1d7`；候选 image SHA256
`e735baa83e60d3164146ac3fd8340c3e681a2438172b4537037f7501cf35c249`，boot-args 573 B，
`marbletime=1797142739`。10 个 kernel segment、RAMDisk 30 项与 391107 条 prelink relocation
逐项校验通过。

设备只读预检为 Android 正常态，HFSX/容量和旧 ring 均通过。候选与判据已在
[`verify/ioaudio2-notify-20261213/criteria.md`](../../verify/ioaudio2-notify-20261213/criteria.md)
冻结并本地提交后，才可执行至多一次 RAM-only 启动。`marbleglink=0`、`marblei2c=0`、
`marbleamp=0`、`marblegpu=0`；无 AudioReach 发送，无旧 AudioServerPlugIn 路线。记录此时仍
未实机验证，不声称通知已过、PCM 已映射或已写入。若无身份匹配 ring 或设备不自动回 Android，
按冻结判据停止、不自动重试。

## 2026-12-13 IOAudio2 0369 首轮在 launchd 中止

实际启动一次。`marbletime=1797142739` 的有效窗口止于 launchd 早期，屏幕显示
`launchd_cache_loader` 平台二进制校验失败。内置 WPA 安装了 50,904 B shim，
`marblemetal=0` 使后续覆盖没有发生。Recovery 核对 `.real` 与 20H392 原件一致。
未到 mediaserverd、流映射或定时复位，未重试。[判决与证据](../../verify/ioaudio2-notify-20261213/result.md)。

## 2026-12-13 原生 Speaker 流首次映射成功

仅增加 `sweetwpa=0`，`marbletime=1797160325`。loader 恢复成功，`mediaserverd[28]`
注册 Speaker 通知并 3 次成功映射 `0x100000c8`，每次 2048 B。selector 6 激活 15 次，
停用 16 次，停用时缓冲均为零。操作者手动重启回 Recovery。旧插件仍在根卷上。
[实机结果](../../verify/ioaudio2-restore-20261213/result.md)。

## 2026-12-13 固定 Speaker S16，确认激活期采样仍为零

0370 `marbletime=1797166901`，映射保持成功。17000 次读取含 107 次 active，缓冲和状态页
前八个字均未见非零。mediaserverd 早于原生流打开查找过旧 speaker 设备节点。
[结果与限制](../../verify/ioaudio2-s16-20261213/result.md)。

## 2026-12-14 NativeMetal 在 A725 实机完成 blit，合成仍被系统格式挡住

按冻结判据仅启动一次 `images/native-metal-0370-20261214-a.img`，
`marbletime=1797241381` 的 ring 身份匹配。GPU 初始化 `result=0`，0370 的 WPA 恢复
`restore=0`，四个插件/探针/loader 文件均成功写入目标根卷。探针发现原生
`A725-8796-v1` 插件，返回 chip `0x07030002`、非零 accelerator port 及
`NMV2CommandQueue`。两次 blit 的 method 5 均输入 3104 B、返回成功及非零 fence（7、8），
命令状态均为 completed 4。共享缓冲区 3968 B 内部依次精确读回 `0xab`、`0x54`，两轮
`bad=0 guard=0`，探针 `native-v2 result=0`。这是本项目首次以 NativeMetal 在 A725 真机
证实命令提交、执行完成与 CPU 读回。

`backboardd` 9 个 PID 均打开设备，随后在 `display_overdrive_lut_gen_lph` 格式 551 被拒后
因管线创建失败而退出。另 7 次提交对应 `mediaserverd` 的 VM 与队列，未验证桌面合成。
`default.pipelinelib` 被拒后仍走运行时建管线。旧 `g_gpu_probe` 在 `GPU_PROBE_LEVEL=0`
时报告 `no shim result` 并按本轮参数执行 PSCI reset。
设备自动回 Recovery，无 panic 标记；本轮未重试、未刷分区。实机判决和证据索引见
[`verify/native-metal-0370-20261214-a/result.md`](../../verify/native-metal-0370-20261214-a/result.md)。

20H392 的 Metal 两个格式表均将 `0x227` 对应到 `RGB10A8_2P_XR10_sRGB`，下一轮单独验证这个格式。

## 2026-12-14 NativeMetal B 通过 551 检查，遇到 AIR load 失败

0370 `marbletime=1797244144`，两次 blit 通过。9 个 `backboardd` 均将附件 0、1 的 551 映射到
94，随后在 `fixed_frag_lph_cph` 报 `unsupported load result type`，因片元函数特化失败而退出。
无桌面绘制提交证据。自动回 Recovery。见 [B 实机结果](../../verify/native-metal-0370-20261214-b/result.md)。

## 2026-12-14 NativeMetal C 完成 backboardd 的全屏绘制

在 20H392 QuartzCore 的同名函数复现 -7，定位到单字段结构体内对常量采样器的引用。保留引用并
复用 AIR 的原始采样器解码后，0370 `marbletime=1797245293` 实机完成特化。`backboardd` 首 16 条
提交合计 66 个 draw，6 个完成样本均成功。SpringBoard 打开设备并提交 3 次。显示驱动记录 6 次
完整换帧请求，两个进程均未见崩溃。已自动回 Android。见 [C 实机结果](../../verify/native-metal-0370-20261214-c/result.md)。

## 2026-12-14 NativeMetal D 交互启动，主机识别到 XNU 的 USB 设备

0370 D（`marbletime=1797245962`）沿用 C 的内核和整份 RAMDisk，取消定时复位。
台北时间 19:09 仅执行一次 `fastboot boot`，发送和启动均返回 `OKAY`。19:10:30，Mac 在
同一端口识别到 `iPhone`（`05ac:12a8`，480 Mbps），并选中配置 5。

操作者看到锁屏，首次上滑到一半停顿后恢复，使用中卡顿且偶发黑闪。手动回 Recovery 后核对
ring 身份匹配。`backboardd` 绘制完成采样到第 1024 次，显示驱动收到至少 1000 次换帧请求。
未见合成服务崩溃或 SMMU 故障快照。查明 0370 默认每 6 个定时器节拍才拷贝最新画面，
理论上限约 10 Hz。黑闪原因仍待确认。见 [D 交互记录](../../verify/native-metal-0370-20261214-d/result.md)。

## 2026-12-14 NativeMetal E 将 panel cadence 提到 30 Hz，卡顿与花屏仍在

E 只增加 `marblefb_hz=30`，镜像 `native-metal-0370-20261214-e.img` 的
`marbletime=1797247139`、命令行 584 字节、SHA-256
`05f99e16671b70b5f57bd9a33bf367ba0341e5dc9e09c7e3a0065a1ccccf5ff7` 均已在启动前验证。
操作者在下拉控制中心、打开 App、返回桌面等密集 UI 更新中仍观察到卡顿和花屏，随后回到
Recovery；因此 D 的默认约 10 Hz 不是唯一根因。

E ring 为 SWEETLOG v1，`seq=225`，`total=260269`，身份与 `marbletime=1797247139`
匹配且未回卷。backboardd 与 SpringBoard 的首批提交均 `rc=0`，backboardd 完成回调抽样到
`n=2048` 且 `retired=1 wrc=0 completed=1`，显示驱动至少记录 2000 次 swap。前 96 次
shader query 全命中，`q=128` 时累计 `hits=120 cold misses=8`；未见两个合成服务崩溃、
SMMU SNAP/OWNER 或内核 panic。显示源为 `1125x2436 BGRA bpr=4608`，面板 framebuffer
为 `1080x2400 stride=4320 PA=0xb8000000`。

完成回调和 swap 计数都不能证明像素复制时 GPU 已退休或 surface 已停止被 CoreAnimation
复用。下一步保持 30 Hz，只改变显示路径：参考 Topaz 的 IOSurface in-use 持有，并按
SwapEnd 采样的 NativeAdreno fence 延后读取未退休的 surface；不照搬 Topaz 的 MDP/DSI
地址或寄存器。完整判据见 [E 轮结果](../../verify/native-metal-0370-20261214-e/result.md)。

## 2026-12-14 NativeMetal F 降低花屏频率，显示等待仍会超过半秒

0371 在 30 Hz 下持有源 surface，延后读取未完成的帧，并把复制时间计入调度节拍。
台北时间 23:49 从 Recovery 临时启动一次，同一端口枚举 iPhone。操作者反馈平均不到 15 FPS，
低帧约 2 FPS，花屏减少。回 Recovery 后核对 `marbletime=1797262884`，有效窗口 237599 B。
最后成功统计 1320 帧，平均复制 1830 µs，最大 3420 µs。16 个未拷贝样本均以锁忙结束，
交互期间一次成功拷贝间隔达 666555 µs。发现旧故障追踪代码在锁内逐提交递归扫描命令流。
留待下一轮对照。见 [F 轮结果](../../verify/native-metal-0371-20261214-f/result.md)。

## 2026-12-15 NativeMetal G 关闭常规提交的 IB 扫描，完成一次交互启动交接

0372 保持 F 的启动参数与用户态，重新生成内核重定位表，新增 IB1、LOCK1 和 RATE1 采样。
00:50 从 Recovery 临时启动一次，00:51:17 同端口枚举为 iPhone，主机随后报告 USB 配置 5 失败。
操作者反馈性能明显改善。已回 Recovery，`marbletime=1797266755` 匹配。IB1、LOCK1 均为 `scan=0`，
末次 SYNC1 仅 1/5281 未拷贝，RATE1 窗口中位数 29.92 次/秒。详见 [G 轮实机记录](../../verify/native-metal-0372-20261215-g/result.md)。

## 2026-12-15 NativeMetal H 把面板拷贝目标提高到 60 Hz

H 只把 G 的 `marblefb_hz` 从 30 改为 60，保持 0372 内核和用户态。01:16 从 Recovery 临时启动，
01:17:06 同一 USB 端口枚举为 iPhone，主机配置 5 报错。镜像身份 `marbletime=1797268110`，
回 Recovery 后确认 ring 身份匹配。105 个窗口中位数为 48.99 次拷贝/秒，仍有残帧和偶发割裂。
详见 [H 轮实机记录](../../verify/native-metal-0372-20261215-h/result.md)。

## 2026-12-15 NativeMetal I 启用 120 Hz 软件刷新目标

0373 增加 8333 µs 定时器与 RATECFG 记录。使用源码根目录的增量构建脚本完成编译。02:03:49 从
Recovery 开始临时启动一次，02:04:45 同一端口枚举为 iPhone。镜像身份 `marbletime=1797271083`，
已回 Recovery，身份和 8333 µs 定时器均已核实。拷贝速率中位数 54.42 次/秒。息屏后仍有按键事件，
系统休眠停在对 CPU 7 发出的第一个 halt 请求。详见 [I 轮实机记录](../../verify/native-metal-0373-20261215-i/result.md)。

## 2026-12-15 NativeMetal J 临时启动 0374 保留上下文的浅休眠内核

从 XNU 8796.141.3 原始标签重放六个文件，与实机构建树一致。主机测试通过八核恢复、部分停核回退、
短按及定时退出，保留 I 的软件刷新目标。06:55:23 从 Recovery 开始一次 RAM 启动，06:56:19 同端口
枚举为 iPhone。06:57:55 主机记录端口断开，随后重新枚举失败。操作者确认线缆始终连接。长测后回 Recovery，
`marbletime=1797288332` 匹配。458 次八核恢复，456 次提前退出。6 次亮屏有新帧，最终打开时钟后界面卡死，
HID 仍工作。见 [J 轮实机记录](../../verify/native-metal-0374-20261215-j/result.md)。

## 2026-12-15 NativeMetal K 加入界面心跳和唤醒采样，修正 USB 端点映射

08:44:18 从 Recovery 开始一次 0377 RAM 启动。08:45:14.961 Mac 枚举为 iPhone，配置 5 成功。
08:46:50.662 主机记录断开，0.814 秒后重新枚举，配置 5 再次成功。两次 usbmuxd 均在连接约 5 秒后报
`SetConfiguration` 失败，USB 设备列表仍空。08:48:50 回 Recovery，`marbletime=1797295231` 匹配。
两段 VERSION 回包均已完成。核对主机发现 `c0/45` 返回了不存在的配置。操作者报告启动期卡顿随后恢复。
见 [K 轮实机记录](../../verify/native-metal-0377-20261215-k/result.md)。

## 2026-12-15 NativeMetal L 修正 USB 配置偏好，预留 90 分钟操作时间

0378 回应唯一可用的配置 5，接受主机的单字节日志等级。09:42:19 完成一次 RAM 启动交接。
交接后停止轮询。主机日志显示 09:43:05 和 09:57:03 两次配置 5。操作者反馈后，09:58:25 首次确认
usbmuxd 精确列出 USB 目标，随后核到接口独占和 62078 连接成功。10:13:08 的 QueryType 单次等待 24 秒
收到 0 字节，未进入版本读取或配对。回 Recovery 后日志身份匹配，两次握手、26 次本地连接、0 次服务回复。
未见自动复位标记。见 [L 轮实测](../../verify/native-metal-0378-20261215-l/result.md)。

## 2026-12-15 NativeMetal M 向 iOS 发布 USB 连接状态

0379 保留 L 的 90 分钟等待和原用户态。11:32:21 完成一次 RAM 启动交接，停止设备轮询。
操作者反馈无信任提示后，核到三次配置 5。11:35:47 连上 62078，随后 24 秒内 QueryType 收到 0 字节。
11:39:30 同端口重新枚举为 Redmi，随后确认在 Recovery。`marbletime=1797304270` 匹配，5 次状态发布成功，
17 次连接合计写入 4817 字节，服务回复入队 0 字节。复位原因未确认。见 [M 轮实测](../../verify/native-metal-0379-20261215-m/result.md)。

Recovery 只读核对了实机 20H392 服务、启动配置和日志。当前 `lockdownd.log` 的 187 段启动记录均止于
`using Raptor Certs`，与 Pong 恢复 QueryType 前的现象接近。具体阻塞位置仍需线程采样。
见 [USB 服务启动与参考项目对照](../handoff/usb-lockdown-20H392.md)。

## 2026-12-15 0380 合并八个固定启动参数

`marblecfg=m1` 保留单项覆盖，镜像头实读 486 B，比 0379 少 100 B。打开 `lockdownd` 采样的 N 候选为 494 B。
主机测试用真实解析器核对两份新镜像与 0379，八项一致。未启动设备。见 [0380 验证记录](../handoff/boot-profile-m1.md)。

## 2026-12-15 NativeMetal O 两轮采样均停在 FairPlayGetHWInfo

0381 改用 SMP2 分段写入日志。15:13:29 完成一次 RAM 启动交接，15:14:16、15:14:52 均以配置 5 枚举。
15:16:39 连接 62078，QueryType 等待 24.002 秒收到 0 B。操作者手动重启，15:18:53 确认 Recovery。
`marbletime=1797318352` 与 CFG1 匹配。两次采样都指向 `lockdownd` 创建 CESM 上下文时的同步 Mach 请求 1203。
未确认该消息是否被服务端接收。见 [O 轮实测](../../verify/native-metal-0381-20261215-o/result.md)。

同日只读补查三份 launchd 日志，完整启动参数与 L、M、O 的 ring 逐项一致。`fairplayd.H2` 分别有
228、36、24 次短时运行后 `exit(0)`，三轮首轮退出后均延后 9 秒重启，之后每次延后 10 秒。
无新增开机。见 [PID 配对及复核方法](../handoff/usb-lockdown-20H392.md)。

## 2026-12-16：0382 P 完成本地审计与原生服务 IPC 诊断准备

接续 599b0e1。本轮未连接设备、未新增启动。0382 默认关闭，显式 `marblelddiag=1` 后限量记录 lockdownd / H2
的请求号、发送/出队/copyout 结果、UID/PID、端口 token 与退出 PC/LR，不改用户态或配对行为。
标准补丁链及干净 0381 基线重放与构建代码相同，严格 stub、ASan/UBSan、USB/SMP2/PE 回归和完整内核构建通过。
候选 `marbletime=1797416673`、509 B、镜像 SHA-256 `2a1ca6174e9b4a7e3cdc0b2039245e3b0985cf82cc381119716cf4f493e9f4e5`，
独立预链接与 RAMDisk、10 个内核段和 37 个文件核验通过。初次 Python 隔离模式工具目录导入失败已修正，旧 O checker 回归通过。
下一步依赖设备，真实 1203/1303 链路未实测。见 [本地结果](../../verify/native-metal-0382-20261216-p/local-result.md)。

同日操作者授权连接后直接启动。22:09:07 执行一次 0382 P `fastboot boot`，发送 123456 KB 和 Booting 均 OKAY，
总计 3.060 秒；等待屏幕反馈及 Recovery 日志，不再启动第二次。见 [实机进度](../../verify/native-metal-0382-20261216-p/result.md)。

## 2026-12-19 · 0387 Wi-Fi 失败与 shared-region pager panic

0387 只执行一次 RAM-only 启动。操作者报告 Wi-Fi 无法打开并提供 panic 照片；设备在只读检查时已处于
Recovery。回收 ring 的 `marbletime=1797617160` 与镜像身份一致，计数从 preflight `411398/1688`
推进到 `1166874/5752`。

Wi-Fi 路径：WPA 配置和 supplicant 已 staging，`wpa_supplicant v2.12` 初始化后尝试 `en0`，
station shim 报 control endpoint not ready `errno=2`。0386 的 PCI Command 问题本轮没有重现：
两次 witness 都是 `before=after=0x100002 action=0 errno=0`（MEM on、BME off）。之后 SMMU
`snapshot` 步骤以 `EBUSY` 退出，step 仍是 1，候选 CB74 的 slot 保持未选。按 0387 代码，
PCI guard 已通过且 route planner 的 `sctlr` 输入为 0；`EBUSY` 指向活动 SMR 与请求 SID/CB74
重叠，但 ring 没记录冲突槽的原始 SMR/S2CR，故具体硬件映射仍待新只读 witness 确认。没有 route
安装、BME enable、firmware/MHI ready、`en0` up 或扫描/关联/DHCP 证据。

照片 panic 是 `shared_region_pager_data_return: should never get called`。0387 符号表将
`_shared_region_pager_data_return` 放在 `0xfffffe0007535c50`，其 `_panic` 调用位于 `...5c74`；
屏幕 caller `...5c78` 是该调用的 LR/下一符号地址，不表示执行了
`_shared_region_pager_data_initialize`。源码注释说明 shared-region pager 页预期不应以 dirty 状态
被 page out。后续 `handshake structure not initialized` 是 KDP panic-reporting 次级信息。
ring 还在 launchd 初始化期记录两条 `vm_shared_region_start_address() failed`，仅作为未证实关联线索。
无完整 panic backtrace/page identity，不能判断哪个对象或进程触发，也不能把 panic 归因于 Wi-Fi。

0387 已计入 Wi-Fi 87/120、GPU 245/300；禁止重跑。详见
[`0387 result`](../../verify/touch-gpu-wifi-audio-0387-20261219/result.md)。

## 2026-12-19 · Wi-Fi SMMU 冲突只读诊断准备

为避免下一次再只得到 `EBUSY/step=1`，本地 route planner 现在在拒绝时带出原 snapshot 中的
conflicting slot、reason bits、SID/bank 和原始 SMR/S2CR；路由准入、CB74 allowlist、SMMU 写入及 BME
逻辑都未放宽。基于新 bundle 的 planner/SMMU host tests 通过（SMMU 28 场景），PCI/WPA/join tests
分别 6/6、6/6、14/14；XNU hook verifier 通过，marker 在 bundle 中唯一。完整 build/image 未生成：
外置盘可用 1.1 GiB，0387 完整输出约 1.6 GiB；没有清理旧产物或把大构建写入近满的内部盘。

下一步是有足够安全空间后完成全量 XNU/镜像静态验证，再经新授权做一次 RAM-only 启动，确认精确冲突映射；
在取得 owner 证明前不更换 bank、不改写或复用现有 SMMU route。pager panic 仍须单独取得完整回溯。

## 2026-12-19 · 清理旧镜像/构建树并固化产物

在校验副本后清理旧打包镜像和废弃构建树。`work/xnu-gh/images/` 现在只留
`shim-iosroot-adsp.img`；0385、0386 Wi-Fi 镜像及 0383 对照镜像已逐字节归档，其余 19 个旧测试镜像
按归档清单记录 SHA-256 后移除。0384、0386 和 `wifi-full` 输出树只保留了预链接、内核、RAMDisk、
Wi-Fi bundle/firmware 等可复用结果。六个旧 `chain-tree-*` 克隆的 refs/commits 被导入本地 bare Git
归档；`chain-tree-wifi` 的未提交改动先落为 `767abca` 再归档。保留权威 `work/chain-tree`。

0387 的外置 DXB 子树约 970 MiB；其本地修改版 `build.sh` 和四份 build log 已保存后才拆树，
0387 父目录和镜像继续保留。详细清单、哈希与恢复入口：
[`retired build fruits`](../../../../work/archive/retired-build-fruits-2026-12-19/MANIFEST.md)。

## 2026-12-19 · 0388 实机确认 slot 6 / CB74 SMMU 冲突

先将已提交的只读诊断 `e630104` 推到 `origin/interrupt`。清理后在独立外置目录重建 Wi-Fi bundle 与完整
DXB/XNU；DXB 第一次尝试在联网获取 bootstrap_cmds 时 TLS 失败，随后从保留的 pinned 开发树复制同版本
依赖与 fakeroot 快照，在新 scratch tree 内完成构建，未改动保留开发树。

0388 镜像大小 122,892,288 B，SHA-256
`a3278af6731fd108c4503bfd6635a9ac9fb1bcae2f34f834eefe22a74b063c65`，
`marbletime=1797668190`，启动参数 588/590 B。新镜像含 conflict marker，预期只报告被拒绝的
SMR/S2CR 冲突，不改变 route planner 或 BME 策略。预链接 13 kext / 391,107 relocations，
不可解析重定位与未解析 kernel symbol 均为 0；RAMDisk 39 项 / 91,997,932 B。六项 bundle
host tests、PCI 6/6、WPA 6/6、join 14/14、真实 XNU hook compile/link 与完整镜像段/ADT/RAMDisk
静态审计均通过。固件 host fixture 同步改为当前 `MARBLEFW1` 格式并加入 GPU 固件槽，
提交 `4cece08`。

0388 的即时 Recovery 预检通过：userdata 几何匹配，HFSX `HX`、4096 B blocks、free `386152`；
pre-ring 为 `total=1161376/seq=5994`。用户明确授权后，只执行一次 RAM-only
`fastboot boot`，Sending/Booting 均 OKAY，未进行 flash/erase/format 或分区操作。用户报告重启后，
Recovery ADB 状态确认，回收 ring。

ring 含匹配的 `marbletime=1797668190` 和 0388 Wi-Fi marker，头部为 `total=278275/seq=271`，
低于 pre-ring。后续审计本轮 exact integrated source（patch SHA-256
`024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`）确认：
`marble_log_total` 位于零初始化 BSS，flush thread 的 `flushed/seq` 每次 kernel boot 都从 0 开始，
因此计数是 boot-local，不能要求跨 boot 单调递增。0388 冻结判据的该项原先过严；本轮 ring 的唯一
identity 和本轮 marker 仍有效。保留预检与 post 计数供审计，不重跑 0388。PCI Command 两次均为
`before=after=0x100002 action=0 errno=0`；MSI capability 通过，SMMU snapshot 以
`EBUSY/step=1` 失败关闭。marker 捕获 `slot=6 reason=2 sid=0x1c01 bank=74
smr=0x80001801 s2cr=0x4a`，即候选 bank 冲突。身份匹配 ring 更早记录
`MarbleAudio: DMA stream=1801 IOVA=30000000 ... bank=74` 和 DSP audio framework ready。
与本轮使用的 integrated source（patch SHA-256
`024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`）对照，
`marble-audio=3` 会调用 `native_marble_audio_dma_prepare()`；它选最高可用 CB 并为 SID
`0x1801` 写 SMR/S2CR。故 slot 6 / CB74 是本轮 MarbleAudio DMA context，Wi-Fi 唯一准入
CB74 与其冲突。不得覆盖或共享此 route。WPA 已启动，但
`en0` 控制端点仍为 `ENOENT`，无扫描/关联/DHCP 证据，也无 route install、BME enable 或
firmware/MHI ready。Wi-Fi 仍不可用。预算更新为 Wi-Fi **88/120**、GPU **246/300**。

逐项证据见
[`0388 criteria`](../../verify/touch-gpu-wifi-audio-0388-20261219/criteria.md)、
[`build`](../../verify/touch-gpu-wifi-audio-0388-20261219/build.md)、
[`static preflight`](../../verify/touch-gpu-wifi-audio-0388-20261219/static-preflight.json)、
[`device preflight`](../../verify/touch-gpu-wifi-audio-0388-20261219/preflight-launch.json)、
[`launch result`](../../verify/touch-gpu-wifi-audio-0388-20261219/result.md)。

## 2026-12-19 · 0389 隔离 MarbleAudio CB74 后单次启动

0389 复用 0388 的精确 kernel/RAMDisk 与 Wi-Fi 参数，只改
`marble-audio=3` → `marble-audio=1` 并刷新身份。源代码规定 1 是非零（跳过 legacy APM/amp/tone），
但小于 2 时 native MarbleAudio DMA 初始化直接返回，不写音频 SMMU 路由；此轮不测试音频。
新镜像 122,892,288 B，SHA-256
`9e80e19fcba9edf3b003e416384637c718745390716a470611e719552a8a0f3e`，
`marbletime=1797690084`。10 个 kernel segments、RAMDisk、ADT mapping、CNTP NOP、冲突 marker、
588/590 B boot line 均静态验证通过。

即时 Recovery 预检通过：HFSX `HX`、4096 B blocks、free `393887`，pre-ring `278275/271`。
用户在本线程授权下一次启动后，仅执行一次 RAM-only `fastboot boot`；Sending/Booting 均 OKAY，
没有 flash 或分区写入。用户最初报告 Wi-Fi 看似连上后自行断开、状态栏图标仍为空心；随后
回收的身份匹配 ring 证明 WPA2 join、DHCP 和双向 ARP 均成功，`leave` 是 wifid 在新一轮
join 前的显式清理，不是意外 link-loss。0389 已消耗，不重跑；预算更新为 Wi-Fi **89/120**、
GPU **247/300**。

证据见
[`0389 criteria`](../../verify/touch-gpu-wifi-audio-0389-20261219/criteria.md)、
[`build`](../../verify/touch-gpu-wifi-audio-0389-20261219/build.md)、
[`static preflight`](../../verify/touch-gpu-wifi-audio-0389-20261219/static-preflight.json)、
[`device preflight`](../../verify/touch-gpu-wifi-audio-0389-20261219/preflight-launch.json)、
[`launch result`](../../verify/touch-gpu-wifi-audio-0389-20261219/result.md)。

## 2026-12-19 · 0389 ring 判决：Wi-Fi 底层连通通过，UI 图标契约未完成

0389 ring 身份匹配 `marbletime=1797690084`，SWEETLOG `total=322441/seq=259`。
`MarbleAudio: DMA prepare failed stage 0` 证明音频没有再写 CB74；Wi-Fi SMMU 从 step 1 到
step 7，随后完成 BME、MHI、BHI、MSI 与 `firmware-and-stack-ready`。`en0` up 后完成 5 次 scan，
发现 `CMCC-EDU` 等 AP。`wifid` 的 WPA2 join 请求为 `layout=592 ssid_len=8 key_len=32 cipher=6`，
结果 `join finished: result=0`，association result=1，状态 type 13 读回 4（UP）。
DHCP ACK 得到 `192.168.144.72`，DNS `192.168.144.25`，并持续看到双向 ARP。
这轮没有 `net-if-down`、`link lost`、SMMU reject 或 Wi-Fi runtime failure；底层 Wi-Fi
和网络路径通过。

空心图标对应 UI 契约缺口：ring 记录 `en0 is up ... caps=0`，并四次记录
`IO80211Interface uc type 0 refused (ioctl path)`。现有 0304 实现的
`IO80211Interface::newUserClient()` 明确返回 `kIOReturnUnsupported`，只提供 BSD ioctl
路径；真实 iPhone X registry 则有 `IO80211APIUserClient`（`IOUserUserClient`）实例。
0389 中的 `leave` 是 wifid 为新一轮 join 做的显式清理，随后 join/DHCP/ARP 成功，不能当作
无线链路意外掉线。0389 已消耗，不重跑。

下一步离线准备的最小 type-0 `IO80211APIUserClient` 生命周期候选现记录为 0385；
`en0 caps=0` 仍独立留待后续评估。候选范围和判据见
[`0385 criteria`](../../verify/wifi-ui-0385-20261220/criteria.md)。
