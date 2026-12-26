# 当前状态

> 本页只回答「现在在哪、下一步是什么」。按时间的记录看 [`chronology.md`](chronology.md)；
> 可复现的构建与启动配方看 [`START-HERE.md`](../handoff/START-HERE.md)。

## 一句话

> 更新至 2026-12-26。逐轮记录见 [`chronology.md`](chronology.md)。

**现在能跑**：SpringBoard / 设置（CPU 软件渲染，黑色撕裂仍在）、触摸 + 按键、
UFS + HFS+ 读写 root、8 核 SMP、电池、关机、ADSP 控制面、Wi-Fi 底层
（扫描→WPA2→DHCP→ARP 全过）、**NativeMetal v2 ABI 上的 GPU 提交**。

**近期进展**
- 0416 MP_ASSIGN 单次 RAM boot 通过。HLOS 3 → HLOS 3 + MSS_MSA 15 的 RW 授权成功，`0xa8e20000 + 0x280000` 返回 `x0=0/x1=0`；随后 PAS4 30 段与 AUTH 成功，SMP2P phase3 的 `slave-kernel=0x6`、GLINK/QRTR HELLO 和两次 SERVREG_LOC 回复均有 ring 见证。设备返回 Recovery，HFSX 与 raw/text ring 检查通过，预算更新为 **16/500**。ready scorer 没有 clear-to-set fresh edge，GLINK 汇总有一个未分类 unknown OPEN。DMS/UIM/NAS、RMTFS/QMI、SIM、RF 和入网仍未完成。下一步先离线记录 unknown channel 名并修 RMTFS 未初始化 ALLOC_BUFF gate。见 [0416 result](../../verify/sensor-modem-0416/result.md)。
- 0406 独立复位实机通过。单次 RAM 启动完成 PAS4、30 段加载和 AUTH，
  ARM/RESET 各出现一次，设备自行回到 Android，操作者确认全程未操作。
  HFSX 和原始 ring 后检通过。自动返回 Android 或 Recovery 都满足判据。
  见 [0406 结果](../../verify/sensor-modem-0406/result.md)。
- 0407 实机完成同一 PAS4 生命周期并自行回 Recovery，HFSX 与 raw/text ring 后检通过。
  只读 SMP2P 观测窗口完整运行 151 次，但 phase 0–2 尚无 item 435，phase 3 的
  item 435 只有空的 16-entry header，没有 `slave-kernel`，因此 `fresh_ready=false`
  且结果为 `no_valid_smp2p_observation`。参考 `UniXNU-mh2lm` 的整链路实现后，
  下一步改为在 PAS4 之前完成 item 428、master-kernel、doorbell 和 GLINK 准备，
  再进入 AUTH/ready/QRTR/QMI。见 [0407 结果](../../verify/sensor-modem-0407/result.md)
  和 [整链路参考核对](../../verify/sensor-modem-0407/integration-reference.md)。
- 0408 首次执行主动 SMP2P 握手。PAS4 INIT 之前创建 item 428、写入
  `master-kernel` 并发送 MPSS doorbell 成功。随后 item 435 从不存在变为合法
  header，出现 `slave-kernel` value `0x6`，ready 与 handover 位均在，fatal 位未置。
  评分器结果为 `active_smp2p_ready_observed`。见 [0408 结果](../../verify/sensor-modem-0408/result.md)。
  下一步是沿同一整链路接入 GLINK version/channel handshake，再做 QRTR/QMI 服务发现。
- 0409 在同一条链上准备 GLINK item 478/479，发送 version 1，PAS4 和 SMP2P
  ready/handover 仍通过。当前 `version=1/0`，MPSS 尚未回 GLINK version ACK，
  item 480 也尚未出现。QRTR/QMI 仍未声明 ready。见 [0409 结果](../../verify/sensor-modem-0409/result.md)。
- 0410 在 AUTH 后对未确认的 GLINK version 做了一次有界重发，ring 得到
  `GLINK0410 retry=1 version=1/1`。MPSS 已确认 GLINK version 1，PAS4、SMP2P
  ready/handover 和自动复位仍通过。item 480、channel open、QRTR/QMI 尚未完成。
  见 [0410 结果](../../verify/sensor-modem-0410/result.md)。
- 0411 把 `IPCRTR` channel 和 QRTR callback 接到同一条链上。GLINK version ACK
  仍通过，但 item 480 未出现，`QRTR0411 started=0 services=0 glink-up=0`。
  QRTR/QMI 尚未解决，下一步调查 MPSS RX FIFO 发布和 channel open 方向。
  见 [0411 结果](../../verify/sensor-modem-0411/result.md)。
- 0412 改为 AP 主动 OPEN `IPCRTR` channel，结果仍是 item 480 缺失、
  `QRTR0411 started=0 services=0 glink-up=0`。前 7 个基础阶段已经闭环到
  GLINK version ACK、MPSS ready/handover 和自动复位，QRTR/QMI/CommCenter 留作下一阶段。
  见 [0412 结果](../../verify/sensor-modem-0412/result.md)。
- 0413 证据重审纠正了 RX 结论。item 480 实际已创建；旧日志保留的是初始化时 `rx=0/0`。0413 的 TX head/tail 是 `0x30/0x8`，MPSS 只消费首条 VERSION，IPCC 发送却写到了寄存器页基址。见 [0413 结果](../../verify/sensor-modem-0413/result.md)。
- 0414 将 MPSS 通知改到 `IPCC_SEND +0x0c`。实机收到 OPEN_ACK，`IPCRTR` 打开，节点 0 双向 HELLO 成功；发现两项远端服务，但没有 DMS/UIM/NAS。原始环形日志、HFSX 与 PAS4 检查通过。见 [0414 结果](../../verify/sensor-modem-0414/result.md)。
- 0415 的新 shim 在设备当次启动中发布了动态低地址交接。XNU 验证交接后，PAS4 INIT、MEM_SETUP、30 段加载和 AUTH 全部通过。MPSS ready/handover 为 `slave-kernel=0x6`。AP 的 SERVREG_LOC 收到并回复两次查询，MPSS 公布 SERVREG_NOTIF `0x42:0xb401` 和 SSCTL/SYSMON `0x2b:0x1202`。没有 DMS/UIM/NAS，且没有执行 RMTFS 共享或 QMI 服务读数。见 [0415 结果](../../verify/sensor-modem-0415/result.md)。
- 0405 实机完成 MPSS INIT、MEM_SETUP、30 段加载及 AUTH，三次调用均返回零。
  没有自动复位记录，整轮未通过。见 [0405 结果](../../verify/sensor-modem-0405/result.md)。
- GPU 在真机上跑通：`native Metal initialization result=0`、
  `MARBLE GPU LIVE1 calls=7011/7011 sub=1731/1731`（前提是 0396 集成内核）。
- CI 线闭环：`#525` 因回归测试自身缺陷失败 → 修测试 `4878eb0` → `#526` 7m16s 全绿。
- 该 ABI 已固化成 `0402-marble-gpu-native-abi-v2.patch`（16 文件 / +1092 −51），
  纯净重放后与集成快照逐字节相同。**未推送、未跑 CI、未上机。**
- **基带第一步过了**：0404 探针修好调用点后（`eec45dc`，CI #535），一次 RAM-only 上机拿到
  `MARBLE MODEM PASQ0404: init ret=0` —— TrustZone **接受**了 MPSS 的 `PAS_INIT_IMAGE`
  （随后 `shutdown ret=0`）。12-21「TZ 直接拒绝 PAS 4」的旧结论已被推翻。
  证据：`verify/sensor-modem-0404b/result.md`、`logs/ring-modem-pas-0404b-ci535.txt`。
- 0404c 的 PAS 99 阴性对照返回 `0xffcfffe5` 且未 shutdown；PAS 4 复现再次返回
  `init ret=0 r1=0`、`shutdown ret=0`。两个 ring 均身份匹配并自动复位回 Recovery。
  证据：[`0404c result`](../../verify/sensor-modem-0404c/result.md)。

**还卡着**：音频（`DMA prepare failed stage 0`，与 Wi-Fi 的 CB74/slot 6 二选一）、
基带（MPSS 已完成认证、MP_ASSIGN、SMP2P/GLINK/QRTR 和 SERVREG；DMS/UIM/NAS、RMTFS/QMI、SIM、射频和入网未验证）、
黑色撕裂（0394 视觉判据失败）、Wi-Fi 状态图标（`en0 caps=0`、
`IO80211Interface uc type 0 refused`）。

预算（三个独立计数）：Wi-Fi **96/120**、GPU **254/300**、modem **16/500**。
12-21 晚三次 GPU play boot 由用户当场宣布豁免，不计入任何计数。

0405 的 ADSP 关闭后跳过 GLINK 复位路径，最后确认设备已回 Recovery。
0406 保留原 PAS 流程和 ADSP 关闭设置，在 PAS 返回后由独立分支计时 15 秒，
记录身份并发起复位。本轮新身份 `marbletime=1798008600`，ring `79267/15`，
设备在启动命令后约 138 秒自行回到 Android，复位路径已实机验证。
卡在 PAS 内部时该分支仍无法执行。0406 无需重跑，下一步单独验证 SMP2P ready
和通信链路。0407 已证明只读映射能看到 AP↔MPSS 分区，但没有主动创建
outbound SMP2P item 428 或 ring IPCC，因此还不能区分 MPSS 未发布 entry 和
未完成 AP 侧握手。低地址 `0xf5000000` 的归属仍未证明。
见 [0405 判读](../../verify/sensor-modem-0405/ring-verdict.json)、
[0406 设备后检](../../verify/sensor-modem-0406/device-after.json) 和
[0406 静态检查](../../verify/sensor-modem-0406/static-preflight.json)。

0403 已完成一个安全的 modem slice：纯 QMI/RMTFS codec 只处理 caller-owned
file catalog/window，strict Clang、ASan/UBSan、clean replay 和 7 项 host gate
均通过；marker 为 `MARBLE RMTFS0403: qmi=1 bounded=1 hardware=0`。它不是
RMTFS ready、PAS ready 或 modem ready 证据。#528 暴露的 profile host stub
漏接已由 `9171bc4` 修复，CI #529 的 Build、patch/marker gate、Collect 和
`kernel-profile` 发布均通过；当前没有启动设备。

0404 的 CI #531 因旧的 `marble_audio_legacy_probe` 上下文跳过补丁，#532 暴露该问题，
#533 已全绿并确认 host stub 接线。随后修正标准 SMC64 SIP owner 字段和 MDT 边界，
#534（commit `bf660f2`）全绿并发布对应 kernel-profile。静态候选已完成，证据见
[`0404 criteria`](../../verify/sensor-modem-0404/criteria.md) 和
[`0404 static preflight`](../../verify/sensor-modem-0404/static-preflight.json)。
候选使用 Android 实测的低 CMA 地址 `0xf5000000`，成功后立即 `PAS_SHUTDOWN`。
静态门通过，但 `ownership_proven=false`，当时停在上机前，后续结果见 0404b 至 0405。

`tools/ci_replay.sh` 也已修正：历史 `work/chain-tree` 若缺少迁移后的文件，或包含
未落成编号补丁的直接编辑，不再被当成当前 patch series 的 byte-for-byte oracle。
脚本现在先做补丁应用审计；只有显式提供同源 `EXPECTED_ROOT` 才做逐字节比较，
不可比较时返回独立的 `2` 并说明原因。

## 2026-12-21–22 · GPU 打通、CI #526 全绿、0402 固化

- GPU：三次 play boot，第三枪用 0396 集成内核 + NativeMetal v2 payload 打通，
  `QUERY` 17 / `DEVINFO` 16 / `ABI: #n method=` 48 / `NMV2` 24 / `SUBMIT` 8 /
  `LIVE1 calls=7011/7011`。同 ring 音频仍停在 `DMA prepare stage 0`。
  证据 [`full-native-0396 result`](../../verify/full-native-0396-20261221/result.md)。
- CI：`#525` 挂在 `Verify our patches applied`（回归测试反向套 0398 的 hunk 失配，
  非内核缺陷），修测试 `4878eb0` 后 `#526` 全绿并发布 `kernel-profile`。
- 0402：把集成树的 Adreno740 v2 ABI 搬进补丁序列，纯净重放后逐字节一致；
  未推、未跑 CI。证据 [`0402 replay`](../../verify/gpu-native-abi-0402/replay.txt)。

## 2026-12-20 · 0385 UI user-client 实机结果与显示裁切根因

0385 针对 0389 的 `IO80211Interface uc type 0 refused`，只补 type-0
`IO80211APIUserClient` 的创建/生命周期与有界 selector 日志；所有 selector 仍返回
`kIOReturnUnsupported`。`en0 caps=0` 与已通过的 SMMU/BME/MHI/WPA2/DHCP/ARP 路径均未改。
候选 kernel、prelink、39-entry RAMDisk、payload 与 Android boot image 已本地完整构建，
静态核验通过；RAMDisk 相对 0388 仅 `prelink.rel` 随内核地址变化。

旧镜像产物已清理；其 122,896,384 B 大小见
[`0385 result`](../../verify/wifi-ui-0385-20261220/result.md)，
SHA-256 `66a1c5afd124bd2db73c47292f581c1fad85f1f9df39869d07ee57a348e8b81c`，
`marbletime=1797698666`，boot line 588/590 B。完整单次启动判据、
构建记录与静态报告见
[`criteria`](../../verify/wifi-ui-0385-20261220/criteria.md)、
[`build`](../../verify/wifi-ui-0385-20261220/build.md) 和
[`static preflight`](../../verify/wifi-ui-0385-20261220/static-preflight.json)。

0385 已按冻结判据启动一次并回收 ring。十次 type-0 open 均成功，
但 selector=0 仍未实现、`caps=0` 未改，因此空心图标仍是预期结果。
Wi-Fi 的显式 `leave`/rejoin 后仍完成关联、DHCP 与 ARP，没有意外链路丢失。
同一 ring 还证明了显示路径的裁切：1125x2436 逻辑画布被无缩放地中心裁到
1080x2400 面板，正好解释浏览器 UA 的 375x812 与键盘两侧按钮缺失。
完整判决见 [`result`](../../verify/wifi-ui-0385-20261220/result.md)。
0385 不重跑；预算已更新为 Wi-Fi **90/120**、GPU **248/300**。

## 2026-12-20 · 0386 framebuffer fit 实机结果与 0387 触控修正候选

0386 保留 1125x2436 / 375x812 用户态画布，新增整屏 fit 到 1080x2400 面板。
启动 ring 匹配 `marbletime=1797740429`，并出现唯一
`MARBLE FB FIT: logical=1125x2436 panel=1080x2400 mode=scale`。操作者报告触控
坐标不正确，界面无法测试。代码核对发现 0386 将物理触控坐标乘以逻辑尺寸比例后，
遗漏 HID 归一化所需的除法；因此不是面板触控采样或坐标来源偏移。

0387 只修 fit 模式下 HID 的 16.16 归一化为面板原始坐标除以面板宽高，
不再把 UIKit 逻辑尺寸乘进事件值。归一化边界测试、framebuffer fit 和 owner-fence
回归均通过；完整内核/prelink/镜像重新构建，静态校验包含唯一 fit/HID marker。
即时 Recovery 预检通过：HFSX `HX`、4096 B blocks、free `386109`，
pre-ring `321916/306`。判据、构建、静态和预检证据见
[`0387 criteria`](../../verify/wifi-ui-0387-20261220/criteria.md)、
[`build`](../../verify/wifi-ui-0387-20261220/build.md)、
[`static preflight`](../../verify/wifi-ui-0387-20261220/static-preflight.json)。
随后按用户授权仅启动一次 RAM-only 候选，Sending/Booting 均 `OKAY`；
当前等操作者完成界面测试并回 Recovery。0387 不可重跑，Wi-Fi/GPU 预算已计
**92/120**、**250/300**。启动交接见
[`result`](../../verify/wifi-ui-0387-20261220/result.md)。

## 2026-12-19 · 0389 Wi-Fi 底层连通通过，UI 图标契约待修

0389 镜像 SHA-256
`9e80e19fcba9edf3b003e416384637c718745390716a470611e719552a8a0f3e`，
`marbletime=1797690084`。预检通过后只执行一次 RAM-only `fastboot boot`，Sending/Booting
均 OKAY；回 Recovery 后 ring 身份匹配，SWEETLOG `total=322441/seq=259`。

`marble-audio=1` 的 stage-0 skip 见证出现，且无 SMMU conflict。Wi-Fi 从 SMMU step 1 走到
step 7，完成 MSI/BME/MHI/BHI/firmware-and-stack-ready；`en0` up，5 次 scan；`wifid`
发起 WPA2 join（`ssid_len=8 key_len=32 cipher=6`），`join finished: result=0`，状态读回
为 4（UP），随后 DHCP ACK `192.168.144.72`、DNS `192.168.144.25`、`configd en0 add address`
及多次双向 ARP。没有 `net-if-down`、`link lost` 或 runtime failure。0389 因此是当前范围内的
Wi-Fi 底层/网络连通通过。

剩余问题是 UI-facing IOKit 契约：`en0 is up ... caps=0`，并记录四次
`IO80211Interface uc type 0 refused (ioctl path)`。当前 `0304-marble-wifi-net-interface.patch`
明确让 `IO80211Interface::newUserClient()` 返回 `kIOReturnUnsupported`，而真实 iPhone X
registry 有 `IO80211APIUserClient` / `IOUserUserClient`。空心图标与此一致；ring 中的 `leave`
是 wifid 在重新 join 前的显式清理，之后 join/DHCP/ARP 持续成功，不是无线链路掉线证据。

0389 不重跑。0385 已完成单独的 type-0 user-client 离线候选，但没有改 capability 位；
其 selector 仍拒绝，目的是先观察真实请求并隔离判断。完整证据见
[0389 result](../../verify/touch-gpu-wifi-audio-0389-20261219/result.md)。

用户照片中的 panic 是 `shared_region_pager_data_return`，而 `handshake structure not
initialized` 是次级 KDP 报告信息；缺少完整回溯，尚不能确定触发 pageout 的对象/进程，
也不能把它归因于 Wi-Fi；0388 ring 未记录同一 panic 签名。

## 2026-12-19 · 0389 MarbleAudio 路由隔离启动记录

0389 使用与 0388 相同的内核、RAMDisk、Wi-Fi 配置和 GPU/touch profile，只将
`marble-audio=3` 改为 `marble-audio=1`，并更新 `marbletime=1797690084`。静态审计确认
image 122,892,288 B / SHA-256
`9e80e19fcba9edf3b003e416384637c718745390716a470611e719552a8a0f3e`；10 个 kernel segments、
RAMDisk 和 ADT mapping 匹配，boot line 588/590 B。Recovery 即时预检通过，free blocks `393887`，
pre-ring `278275/271`。只执行一次 RAM-only `fastboot boot`，Sending/Booting 均 OKAY，无刷写。
用户最初报告 Wi-Fi 看似连上后自行断开、状态栏图标仍空心；此后 ring 已回收并确认 join、
DHCP、ARP 均成功，`leave` 是 wifid 主动清理而非意外 link-loss。0389 不重跑。
预算 Wi-Fi **89/120**、GPU **247/300**。判据、构建、预检和结果见
[criteria](../../verify/touch-gpu-wifi-audio-0389-20261219/criteria.md)、
[build](../../verify/touch-gpu-wifi-audio-0389-20261219/build.md)、
[static preflight](../../verify/touch-gpu-wifi-audio-0389-20261219/static-preflight.json)、
[device preflight](../../verify/touch-gpu-wifi-audio-0389-20261219/preflight-launch.json)、
[launch result](../../verify/touch-gpu-wifi-audio-0389-20261219/result.md)。

## 2026-12-19 · 0388 实机定位到 slot 6 / CB74 冲突

0388 镜像 SHA-256 `a3278af6731fd108c4503bfd6635a9ac9fb1bcae2f34f834eefe22a74b063c65`，
大小 `122,892,288` B，`marbletime=1797668190`。它只增加 fail-closed SMMU route rejection
的冲突快照 marker，不换 bank、不覆盖任何 SMMU 路由、不放宽 BME。10 个 kernel segment、
RAMDisk segment、ADT mapping、prelink、marker 与 588/590 B boot line 全部静态通过；
六项 bundle host tests、PCI 6/6、WPA 6/6、join 14/14 与 XNU hook compile/link 通过。
即时 Recovery 预检通过：HFSX `HX`、4096 B blocks、free `386152`，pre-ring
`1161376/5994`。获授权后只执行一次 RAM-only `fastboot boot`，Sending/Booting 均 OKAY。
新 ring 的身份匹配，记录 PCI Command 安全通过与
`slot=6 reason=2 sid=0x1c01 bank=74 smr=0x80001801 s2cr=0x4a`；SMMU 在 step 1
以 `EBUSY` 退出，`en0` 仍未就绪，无 route install、BME enable 或固件/MHI ready 证据。
同一 ring 在 Wi-Fi 之前记录 `MarbleAudio: DMA stream=1801 ... bank=74` 和 DSP framework ready；
对应的 0388 integrated source 在 `marble-audio=3` 时由 `native_marble_audio_dma_prepare()`
先选 CB74、再写 SID `0x1801` 到 slot 6。因此这次候选 bank 冲突由本轮 MarbleAudio DMA
context 造成，Wi-Fi allowlist 又仅准 CB74。Wi-Fi 没有修复。post `278275/271` 小于 pre
`1161376/5994`，但源码确认 logger 的 total/seq 在每次 kernel boot 都重置；计数按 boot 记录，
身份与本轮 marker 才是新鲜度判据。0388 不重跑。下一轮只把
`marble-audio` 从 3 改为 1 的 0389 隔离轮已启动，操作者观察与待收 ring 见上节。0388 不重跑。
本轮启动后预算更新为 Wi-Fi **89/120**、GPU **247/300**。
判据/构建/静态报告见
[criteria](../../verify/touch-gpu-wifi-audio-0388-20261219/criteria.md)、
[build](../../verify/touch-gpu-wifi-audio-0388-20261219/build.md)、
[static preflight](../../verify/touch-gpu-wifi-audio-0388-20261219/static-preflight.json)、
[device preflight](../../verify/touch-gpu-wifi-audio-0388-20261219/preflight-launch.json) 与
[实机结果](../../verify/touch-gpu-wifi-audio-0388-20261219/result.md)。
见 [0387 判据](../../verify/touch-gpu-wifi-audio-0387-20261219/criteria.md)、
[构建记录](../../verify/touch-gpu-wifi-audio-0387-20261219/build.md) 和
[静态验证](../../verify/touch-gpu-wifi-audio-0387-20261219/static-preflight.json) 与
[启动记录](../../verify/touch-gpu-wifi-audio-0387-20261219/result.md)。

## 2026-12-19 · 0387 实机结果：Wi-Fi 仍失败，另有 shared-region pager panic

候选镜像
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0387-20261219/touch-gpu-wifi-audio-0387-20261219.img`
为 122,892,288 bytes，SHA-256
`5508b2685defa0b60e93bc9dcd0235f109f138d1f3366702dd2fbe41b0b7304d`，
`marbletime=1797617160`。保留触摸 IRQ、GPU/Metal、Wi-Fi 与更新音频 HAL；
Metal 重复安装 payload 按既有约定省略。boot line 为 588/590 bytes，ramdisk
39 entries / 91,997,932 bytes。静态镜像门、预链接、XNU hook、Wi-Fi PCI/WPA/join
host tests 均通过；这些本地结果未能预告实机上的 SMMU stream mapping 冲突。启动后 ring
身份匹配且计数推进。PCI Command 两次均为 `before=after=0x100002 action=0 errno=0`；
SMMU snapshot 随后 `errno=16` / step 1 失败，WPA `en0` 控制端点报 `ENOENT`，没有
interface-up 或扫描/关联/DHCP 证据。用户照片另显示
`shared_region_pager_data_return: should never get called`；具体脏页来源和 Wi-Fi/panic
之间的因果仍未知。0387 已计入预算，不重跑。判决及逐项证据见
[0387 criteria](../../verify/touch-gpu-wifi-audio-0387-20261219/criteria.md)、
[build](../../verify/touch-gpu-wifi-audio-0387-20261219/build.md)、
[static preflight](../../verify/touch-gpu-wifi-audio-0387-20261219/static-preflight.json)、
[实机结果](../../verify/touch-gpu-wifi-audio-0387-20261219/result.md)。

## 2026-12-18 · 0386 启动交接

0385 的 loader panic 根因已在本地构建中修复：loader shim 正确签名并精确嵌入新内核；
不能复用 0384/0385 内核或 prelink。0386 只执行一次 `fastboot boot`，系统完成用户态启动。
Wi-Fi 实测失败：station driver 在控制端点缺失时返回 `ENOENT`，随后内核在 SMMU step 1
发现 PCI Command 不满足“memory decode 开、BME 关”，以 `EBUSY` 失败关闭；当前日志未保留原始
Command 值。设备已回 Recovery，0386 不重跑。先本地追踪检查间状态并补服务就绪判据。
0385 的 ring 和判决见 [0385 实测](../../verify/touch-gpu-wifi-audio-0385-20261218/result.md)；
0386 的证据见 [启动记录](../../verify/touch-gpu-wifi-audio-0386-20261218/result.md)。

## 2026-12-18 · 0385 实机失败与 loader 根因

`marbletime=1797600519` 的 ring 身份匹配，`total=46,599/seq=5`。它记录
`wpa=1`、loader shim install error `0`（50,904 B）、WPA installer `staged=1`，
以及 HAL binary/plist 写入错误码 `0/0`。operator-reported panic 文本没有进入 ring；
与此前 50,904 B loader identity 失败记录相符。新的 full shim 已在本地编译签名
（69,568 B，待嵌入），但尚未进入候选内核。详见 [0385 result](../../verify/touch-gpu-wifi-audio-0385-20261218/result.md)。

## 2026-12-18，0383 Q 实机核验与离线追踪

同版 `fairplayd.H2` 启动路径查询 `com_apple_driver_FairPlayIOKit`。P 镜像的 20H392 预链接清单没有此 bundle；
原版 kernelcache/参考 I/O Registry 中存在且 active。离线模拟在合成空匹配时返回 0、非空时继续到 `IOServiceOpen`，
原先仅是路径线索；0383 Q 已通过真实 IOKit 日志确认 marble 上 29 次查询均为零匹配。

0382 内核已有按进程过滤的 `marbleiolog`，0383 Q 仅启用该诊断且保留 LD1 对照。
离线预链接尝试仍因 34 个不可安全捕获的重定位值被拒绝；不得绕过检查。详见
[本地准备](../../verify/native-metal-0383-20261218-q/local-result.md)、
[实测](../../verify/native-metal-0383-20261218-q/result.md)和
[冻结判据](../../verify/native-metal-0383-20261218-q/criteria.md)。

## 2026-12-16，0382 P 本地准备完成

既有 O 的阻塞样本和 L/M/O 的 288 次 `exit(0)` 不足以判定消息是否送达。0382 增加两进程限量 IPC 阶段、
UID/PID 生命周期与退出寄存器记录，不改变服务结果或配对流程。标准链和干净 0381 基线重放相同，
严格 stub、ASan/UBSan、完整内核构建、USB/SMP2/PE 和旧镜像回归通过。独立预链接及完整 RAMDisk 相同。
本轮新增启动 0 次；下一步需要设备。见 [本地审计](../handoff/lockdown-ipc-0382-audit.md)。

## 2026-12-15，0381 O 定位到本地服务初始化期间的等待

0380 的 [m1 配置](../handoff/boot-profile-m1.md) 首次在实机得到验证，494 B 参数和 CFG1 八项符合预期。
O 轮 USB 两次协商成功，62078 能连接，QueryType 等待 24 秒收到 0 B。设备的 18 个本地连接累计写入 5522 B，
回复计数为零。两个线程分别在两次采样中保持相同的调用栈。`fairplayd.H2` 的配置和文件都在，单次进程快照未见该进程。
同轮 `launchd.log` 有 24 次运行后 `exit(0)`，首轮约 1.30 秒，其余中位数 22.658 毫秒。收发、自动复位和信任提示未确认。
见 [服务诊断](../handoff/usb-lockdown-20H392.md)。

## 2026-12-15，0379 M 向 iOS 发布 USB 连接状态

0378 L 已回 Recovery。62078 能连接，QueryType 等待 24 秒收到 0 字节。设备记录 26 次本地连接，回复计数为 0。
M 增加 LINK1 和 FLOW1，区分接口状态发布、本地请求写入、回复入队和 USB IN 完成。`marbletime=1797304270`，
保留 90 分钟自动复位设置。11:32:21 完成一次交接，操作者报告无信任提示。Mac 端两次报服务超时。
11:39:30 已重新枚举为 Redmi，未见自动复位标记。日志身份匹配。LINK1 五次发布成功，FLOW1 记录到 17 次
写入后无回复，未达到 RUN1 输出阈值。见 [M 轮实测](../../verify/native-metal-0379-20261215-m/result.md)。

## 2026-12-15，0378 L 修正 USB 首选配置和日志等级

保持 K 的描述符，首选配置从描述符派生，允许主机选择日志等级。`marbletime=1797298048`，
`marblereboot=1 marbleadspdelay=5400000`。两次选中配置 5，重连后 usbmuxd 独占接口 1，已验证 USB 列表和 Connect。
操作者未报告看到信任提示。尚无服务类型、机型和版本回复。见 [L 轮实测](../../verify/native-metal-0378-20261215-l/result.md)。

## 2026-12-15，0377 K 两次完成 USB 配置和版本回复

0375 增加独立 UI/GPU 心跳，0376 采样提前唤醒中断，0377 修正 USB 物理端点并分离 mux 与 ECM。
Mac 两次以 480 Mbps 识别 iPhone，重连恢复配置 5。usbmuxd 反复报 `kIOReturnNotFound`，未读到机型或版本。
回收 ring 身份 `1797295231` 匹配。两次均停在 VERSION 回包完成后，`c0/45` 返回的配置偏好无效。
初期卡顿随后缓解，194 对独立心跳未见同一 GPU 调用持续停滞。四次亮屏有新帧，未进入系统休眠。
见 [K 轮实机记录](../../verify/native-metal-0377-20261215-k/result.md)。

## 2026-12-15，0374 J 八核浅休眠验证

保留 I 的 120 Hz 软件定时器和用户态，改由目标核保存上下文并进入等待。新增 PM S1、POWER1、WAKE1。
06:56:19 同端口枚举为 iPhone，配置 5 仍报 `0xe00002d6`。操作者确认线缆始终连接，06:57:55 主机侧
端口事件后重新枚举失败。ring 身份 `1797288332` 匹配，6 次亮屏均有全屏新帧。最后一次 PM 恢复后仍有
2096 次成功拷贝。打开时钟后界面失去响应，最后一条 RATE1 后仍有 52 行 HID，尚无阻塞点证据。
见 [J 轮实机记录](../../verify/native-metal-0374-20261215-j/result.md)。本轮不重复启动。

## 2026-12-15，0373 NativeMetal I 交互验证

I 保持 H 的 Metal 用户态、固件和同步逻辑，改用 8333 µs 定时器。镜像 `marbletime=1797271083`，
02:04:45 主机枚举到 iPhone，配置 5 仍报 `0xe00002d6`。身份和 RATECFG 匹配。35 个窗口拷贝速率
中位数为 54.42 次/秒，峰值 60.75。息屏后有电源键和 HID 记录，缺少 PM 退出、亮屏与新帧。I 不重跑。
详见 [I 轮实机记录](../../verify/native-metal-0373-20261215-i/result.md)。

## 2026-12-15，0372 NativeMetal H 60 Hz 交互验证

H 只把 G 的 `marblefb_hz=30` 改为 `marblefb_hz=60`，因此 `fFlushTicks=1`；0372 内核、用户态、
预链接、GPU 固件、surface 持有和 owner fence 均未变。镜像 `marbletime=1797268110`，
SHA-256 `53915c3fdd9b6c3bbcf66218295f297a4129a688724e3574e97c66f2cc4ab07f`。01:17:06 同端口
枚举为 iPhone，主机配置 5 仍报 `0xe00002d6`。已回 Recovery，ring 身份匹配。105 个 RATE1 窗口
中位数 48.99 次拷贝/秒，最高 57.00 次/秒，`bad=2 busy=0 drop=652`。用户仍见残帧和偶发割裂。
见 [H 轮实机记录](../../verify/native-metal-0372-20261215-h/result.md)。

## 2026-12-15，0372 NativeMetal G 交互验证

G 保持 F 的 30 Hz 和用户态，默认关闭提交时的递归命令流扫描和快照，增加持锁、等锁及屏幕拷贝统计。
已回 Recovery。`marbletime=1797266755` 匹配，IB1 与 LOCK1 均 `scan=0`。未拷贝比例由 F 的
20.87% 降至 0.0189%，194 个 RATE1 窗口的拷贝速率中位数为 29.92 次/秒。操作者反馈明显改善。
见 [G 轮实机记录](../../verify/native-metal-0372-20261215-g/result.md)。

## 2026-12-14，0371 NativeMetal F 交互观察

已回 Recovery。`marbletime=1797262884` 与完整 ring 窗口匹配。1320 次成功拷贝平均 1.83 ms，
最长 3.42 ms。16 个未拷贝样本均在重试 32 次后仍取不到 GPU 锁。保留 surface 持有和 fence 检查，
下一轮将实机构建树的递归命令扫描改为按需诊断。详见 [F 轮判决](../../verify/native-metal-0371-20261214-f/result.md)。

## 2026-12-14，0370 NativeMetal E 交互观察

已手动回 Recovery。`marbletime=1797247139` 匹配，E 的 `marblefb_hz=30` 和 2-tick
刷新节拍均已由启动参数与 ring 证明。backboardd 完成回调抽样到第 2048 次，显示驱动至少
收到 2000 次换帧请求，未见合成服务崩溃或 SMMU 故障快照；操作者在控制中心下拉、打开 App、
返回桌面等密集 UI 更新中仍见卡顿和花屏。30 Hz 单独不足以解决问题。见
[E 轮交互记录](../../verify/native-metal-0370-20261214-e/result.md)。下一轮保持 30 Hz，
先验证 surface in-use 持有与 GPU fence 延后显示。

## 2026-12-14，0370 NativeMetal D 交互观察

已手动回 Recovery。`marbletime=1797245962` 匹配，`backboardd` 绘制完成样本到第 1024 次，
显示驱动收到至少 1000 次换帧请求，未见合成服务崩溃或 SMMU 故障快照。下一轮只改变
`marblefb_hz`，另看首次上滑和黑闪。见 [D 交互记录](../../verify/native-metal-0370-20261214-d/result.md)。

## 2026-12-14，0370 NativeMetal C

`marbletime=1797245293`。解析 20H392 AIR 常量采样器引用后，`fixed_frag_lph_cph` 特化成功。
`backboardd` 首 16 条提交共 66 个 draw。6 个完成样本均成功，另有 6 条 BGRA 全屏换帧请求。
SpringBoard 3 次提交成功，两进程均无崩溃记录。手机定时复位回 Android。下一步用同驱动交互验证。

## 2026-12-14，0370 NativeMetal B

`marbletime=1797244144`。9 个 PID 的附件 0、1 均记录到 551 → 94，随后都在 AIR 转换的
`unsupported load result type` 处中止。未见 `backboardd` 绘制提交。两次 blit 通过，手机已回
Recovery。下一步用 20H392 QuartzCore 的真实着色器定位读取类型。

## 2026-12-14，0370 NativeMetal A725 实机 A

镜像 `native-metal-0370-20261214-a`，SHA-256
`e199514e8a135ab8c7838f12633829bd148a7becebb6a99dc80a8020275d3bdc`，ring 身份匹配。
原生插件初始化返回 0；两个 method 5 blit 各得到非零 fence、completed status 4、无错误，
同一 shared buffer 读回分别精确匹配 `ab` 与 `54`，`bad=0 guard=0`。这是真实 Adreno 725
执行和读回证据。`backboardd` 先收到预编译库不支持，再走运行时建管线，最后在
`display_overdrive_lut_gen_lph` 所用像素格式 551 被拒后以 SIGABRT 退出。未验证系统合成。
`g_gpu_probe` 在 ADSP 延迟后进入预期的定时复位分支。已回 Recovery，A 不重跑。

20H392 两份表确认 551 为 `RGB10A8_2P_XR10_sRGB`。下一轮仅改变此格式的映射，保留同一内核和原有负载。

## 0370 音频采样（2026-12-13）

`mediaserverd` 已成功映射 IOAudio2 Speaker 流。0370 固定 S16 后，17000 次采样仍全零，
其中 107 次处于激活状态。未见 StartIO。下一步隔离历史 HAL，核对实际路由。

## 0370 格式已修正，旧设备节点仍被查找

PID 28 在原生 Speaker 映射前查找过 `/dev/marble-speaker`，未找到节点。映射成功三次，
本轮仅见 selector 3 和 6。详见[采样与路由判决](../../verify/ioaudio2-s16-20261213/result.md)。

## 前一轮（2026-12-13，0369 恢复后已通过流映射）

`sweetwpa=0` 后 `restore=0`，iOS 进入桌面。`mediaserverd[28]` 成功注册通知并三次完成
`0x100000c8` 的真实 VM 映射。16 次停用快照均为零，未见引擎启动。操作者手动重启回
Recovery。旧 HAL 安装器虽已停用，两处旧插件配置仍留在根卷上。详见
[映射判决](../../verify/ioaudio2-restore-20261213/result.md)。

## 前一轮（2026-12-13，IOAudio2 0369，启动依赖阻断了映射验证）

0367 候选没有收到 `0x100000c8` 请求；复核 20H392 CoreAudio 开连接路径后发现，它会在
映射前注册通知，而 XNU 基类默认返回 `kIOReturnUnsupported`。0369 为 IOAudio2 user client
实现 type 0 通知注册的成功/替换/关闭/释放生命周期，并在 `mapClientMemory64` 后记录真实
目标 PID、类型、map 是否成功及映射字节数。PCM 仍按 client 独立分配，只为 Speaker 的
stream 200 接受 `0x100000c8`。通知成功本身不是 map 成功证据。

完整本地 XNU build 与 host tests 已通过；候选镜像
`images/audio2-notify-0369-20261213.img` SHA-256
`e735baa83e60d3164146ac3fd8340c3e681a2438172b4537037f7501cf35c249`，kernel SHA-256
`f844b3d42a07d19318b8abfc86d3fcc47d899d908cf753facbaeceb2fcdfd45d`，cmdline 573 字节，
`marbletime=1797142739`。已读本地、GitHub 上的 IOAudio2 对照和 AppleWiki 协议资料；
不同版本/设备实现只用作 ABI 线索，不直接移植。

**本候选已启动一次，禁止重跑。** 内置 WPA 写入无签名 loader，Metal 已关闭，launchd
在启动 mediaserverd 前 panic。Recovery 下的 `.real` 备份与原版 20H392 文件一致。
下一候选仅增加 `sweetwpa=0`，让现有恢复逻辑回写原版 loader。见
[实机判决](../../verify/ioaudio2-notify-20261213/result.md)。

## 最新（2026-12-12，HAL hang 修复）

`marblebringup=2` 的 OOB OPEN hang 已完成第一轮修复验证：profile 默认参数现在
传到实际 S1/IOVA/SHM 消费者，HAL 入口不能绕过 guard；额外协议 owner 被拒绝。
保持 RX parser/intent/try_lock 不变，OPEN、CLOSE、UNMAP 实机全部 `status=0`；
完整控制生命周期与最多 30 个数字 buffer 也已通过：30/30 DONE、reject/fault=0，
随后按 `marblereboot=1` 主动复位返回正常 Android。本任务新增启动共 2 次。
测试输入是内核正弦，不是 HAL 用户态 PCM；功放关闭，尚无新的出声结论。
下一阶段按用户选择走 IOAudio2/mediaserverd 映射缓冲路线；较早实验到过
stream 200 激活，但尚未观察到音频缓冲映射或真实 PCM。旧 AudioServerPlugIn/
`/dev/marble-speaker` 播放栈不纳入本轮。
见 [修复与证据](../handoff/audio-hang-repair-2026-12-12.md)。
下文旧“音频暂停 73/120”不再代表本次授权及当前阶段；12 月 9 日参考音频栈出声
记录在 chronology，与这次 bounded HAL 控制链路分开计证据。

## 最新（2026-12-08）

**Metal 第一次交出了设备。** iOS 16.7 的 `MTLCreateSystemDefaultDevice()` 返回
`Marble Adreno 725`（boot235），`newCommandQueue` 也返回队列（boot236），
`acceleratorPort=0xa07`（非 0，SkyLight 才有资格走 Metal 合成）。

插件契约只有四条，前三条各对应一条断言：是 `_MTLDevice` 子类、声明符合 `MTLDevice`
（`MTLAddDevice` 834 行）、声明符合私有的 `MTLDeviceSPI`（835 行）、
`-initWithAcceleratorPort:` 返回非 nil。`class_addProtocol` 就够——`conformsToProtocol:`
读协议表不读方法表。

**再往下是那堵墙**：队列之后 Metal 要的是对象图。补完 `setSubmissionQueue:` /
`setCompletionQueue:` 之后，崩点落进 `Metal.framework` 自己的 `__TEXT`
（`0x181a39c18`，`ldr x8,[x0]`，`x0=0`），而且给队列补真实状态后**同一地址同一指令**——
崩点不随接口变化移动，说明不是缺方法。

于是转后端。CI（`metal-bridge` 工作流）按上游 pin 编出 metal2vulkan 的 C 桥：
`libadreno_metal_bridge.a`，130,795,032 B，**231** 个 `nmb_*`，`-dead_strip` 后 13.5 MB
链进插件（镜像 103 → 116 MB）。boot241 在真机上证明它**加载并执行**：
`type 0x4d000041` 出现在探针、backboardd、mediaserverd 及其每次 respawn 里；
失败标记读出来是 "Vul"——`nmb_last_error()` 以 "Vulkan" 开头。

**下一道门**：Turnip（`libvulkan_freedreno.dylib`，mesa freedreno + 上游的 Darwin 后端，
pin `c823a83e8f`），以及把内核侧一律回 0 的 accelerator client 换成 AdrenoPM4 的上下文/ring。
预算 **241/300**。详见 [`metal-m0-2026-12-08.md`](metal/metal-m0-2026-12-08.md) 与
[`metal-bridge-ci.md`](../reference/metal-bridge-ci.md)。

## 上一轮（2026-12-07）

**Apple 的 GPU 闭包 kext 已经在我们内核里装载、校验并 start。**
20H392 kernelcache 的 13 个 kext 不再靠"逐个 kext 拷自己的段"，而是**整片搬运 48 MB 预链接区**
（Apple 把多个 kext 的 `__TEXT`/字符串/`__DATA_CONST` 合到共享页，逐 kext 拷会丢掉类名字符串和超类元类），
重定位 **391,106** 条；跨 kext 外部符号 stub 在原版 kernelcache 里是 0 且符号表被剥，
用 **KDK 里同名 macOS kext 的符号表** + 调用点签名配对还原后绑定；内核内建的 IOSurface 与
AppleImage4/AMFI 从闭包剔除。

实机结果（boot183/184）：`MARBLE KEXT: OK … validate passed` 共 7 个
（corecrypto、CoreTrust、IOSlowAdaptiveClockingFamily、IOStorageFamily、IOReportFamily、
AppleARMPlatform、CoreAnalyticsFamily），`OSMetaClass` 能构造 `IOReportHub`，
用户态一路到 **launchd → sandbox → configd → mediaserverd → containermanager → backboardd**，
ring 1809 行、无内核 panic。

**IOGPUFamily 已装载、未 start**：它在等一个可匹配的 GPU provider。GMU/GX/CP/ZAP 那段仍在
`marblegpu=2` 路径上，下一步就是给它一个 provider。

沿途修掉：ktrace 的 dso 断言、PRNG 二次注册、AppleImage4 的 mix-n-match 策略 panic、
`register_kmod` 的 NULL kmod_info。**第一遍校验读到段 `vmaddr=0` 的根因仍未定**，目前靠
"校验前重放 reloc 表"绕过。预算 **184/300**。

详见 [`PRELINK-2026-12-07.md`](metal/PRELINK-2026-12-07.md)。


iOS 16.7.16 用户态已能在 Redmi Note 12 Turbo 上以 RAM-only 方式启动到 SpringBoard 与设置；
触摸、按键、UFS/HFS+ 根、8 核 SMP、电池和关机已验证。**音频暂时停止在 73/120**；
**Wi-Fi 功能已可用**：第 111 次开机手动加 IPv4 DNS 后 Safari 打开百度、HTTPS/SSL 通过；
设置页 IPv4/网关仍空，属于 SystemConfiguration 显示问题；手动 DNS 尚未持久化。
预算上限已由操作者提到 **300**（Wi-Fi + GPU 共用），已用 **155/300**，下一次是 #156（#155：kext 开始加载，卡在 kmod_info 归属；#156 已备好 13 份私有副本）。
GPU 从"第二优先"走到 **kext 加载边界**：`0312` 的 GMU-first 栈在实机上跑通 GMU/GX/CP/ZAP/secure exit/
CPU↔GPU 一致性（`scratch=a7257475`），SPI 332 中断接入。
`OSKextLoadKextWithIdentifier("com.apple.iokit.IOGPUFamily")` 返回 `0xdc008011`，按源码解码是
**`kOSKextReturnDeferred`**——identifier 不在内核 kext 列表里，内核把加载请求发给用户态 kextd 后立刻返回，
iOS 上没有 kextd 来接。**它不是 ABI 拒绝，vtable 问题要等 kext 真被 load 才会暴露。**
已取得 iPhone X **20H392** 的 kernelcache（`xnu-8796.142.1.703.8`，与本仓库同代）：
239 个 prelink kext，IOGPUFamily 65.60.1，闭包 20（**13 个真 kext** + 7 个 kpi），
导出符号表完整（5,873 条带地址）。
`xnu_target=ios` 构建变体（只换 `-DXNU_TARGET_OS_OSX` → `-DXNU_TARGET_OS_IOS`）**已实机启动到 iOS 用户态**：
launchd → backboardd → SpringBoard 全部起来，130 KB ring 日志无一条 panic，
IOKit `_RESERVED*` vtable 占位槽 **455 → 0**，与 Apple 原版 iOS 内核一致。
沿途按顺序修掉五类 macOS-only 假设（0314 jetsam 编译门、0315 符号集、0316 MAC 策略注册早于
`machine_lockdown`、0317 `MACH_VM_MAX_ADDRESS` 用错平台宏、0318 共享缓存属主 uid 99）。
下一步：prelink 分两段推进——第 1 段（`0320`）已实机通过：48 MB kext 镜像映射进
`__PRELINK_TEXT`/`__TEXT` 之间的洞，18,599 条指向内核的指针按离线表重绑，slide=0，无 panic；
第 2 段（`0321`）把 `prelink.plist` 作为合成 `__PRELINK_INFO,__info` 递给 `getsectbynamefromheader`，
让 `OSKext` 真的看到这 13 个 kext。`#389` CI 已绿（`20beb42`），第 2 段已实机通过（#150）：`can't perform kext scan` 消失、系统到 backboardd。
剩下的是 7 个 `com.apple.kpi.*` 伪 kext 条目缺失，阻塞 IOGPUFamily 的依赖解析。

## 子系统

| 子系统 | 状态 | 当前位置 |
|---|---|---|
| 启动到 SpringBoard / 设置 | ✅ | 首次 2026-10-23 15:11 进桌面；CPU 软件渲染 |
| 显示 / 触摸 / 按键 | ✅ | Goodix GT9916R over SPI；多指与负载体验仍有限制 |
| UFS 读写 + HFS+ 根 | ✅ | root 位于 userdata 尾部；f2fs 未界定，Android 写满会覆盖，见下文 |
| 8 核 SMP | ✅ | 8/8 起核；代价是发热偏大 |
| 电池 | ✅ 基本实现 | capacity / vbat / temp 单位正确；**本机电流为负 = 充电、为正 = 放电** |
| 关机 | ✅ | userland 关机会真正执行断电 |
| USB | 🟡 | 枚举与控制请求有证据，稳定数据传输未收口 |
| 震动 | 🟡 | 按键与开机震动已解决；UIKit / CoreHaptics 接入 iOS 系统层面未解决 |
| RTC | 🟡 | 显示时间来自启动参数；PMK8350 RTC 归 ADSP，AP 写入被拒 |
| ADSP：PAS / GLINK / GPR / APM | ✅ | 控制面与数据面已通；声音未证明 |
| 音频（HAL / TDM / 功放） | ⏸ 暂停 | 第 73 轮判为 PRM 回包解析失配；0298 已离线修好绑定，尚无新内核/镜像/开机 |
| Wi-Fi | ✅ 功能可用（手动 DNS） | **boot111：手动给 CMCC-EDU 加两个 IPv4 DNS 后 Safari 打开百度并显示“百度一下，你就知道”，HTTPS/SSL 通过**；说明扫描/关联/WPA2/DHCP/IPv4 路由/ARP 都正常，缺的只是 DNS 下发。设置页 IPv4/网关仍空，是 SystemConfiguration service state 的显示问题；`com.apple.wifi.manager` 在 configd 用户域仍查不到。手动 DNS 未写入 `preferences.plist`（`DNS: {}`），下次开机大概率要重填。keychain 仍空，密码保存挂起。探针跑在 system bootstrap/network namespace（setuid 也不切换），不能代表用户域。下一步收尾：自动/持久化 DNS、设置页显示；主线转 GPU。 |
| 蓝牙 | ⬜ 未开始 | 与 Wi-Fi 共用 QCA6490，固件与传输层未碰 |
| GPU | 🚧 M0/M1 到手，卡在 Metal 对象图与 Vulkan 驱动 | `MTLCreateSystemDefaultDevice` 返回 `Marble Adreno 725`（boot235），`newCommandQueue` 返回队列（boot236），`acceleratorPort=0xa07`。插件契约四条全部验证：`_MTLDevice` 子类 + `MTLDevice` + 私有 `MTLDeviceSPI` + `initWithAcceleratorPort:` 非 nil。队列之后崩进 `Metal.framework` 内部且不随接口移动（对象图，不是缺方法）。metal2vulkan 后端已在 CI 编出（231 个 `nmb_*`，13.5 MB 链进插件）并在真机加载执行（`0x4d000041`），失败标记 `Vul` = 缺 Vulkan 驱动。下一道门：Turnip + AdrenoPM4。 |
| 基带 / modem | 🟡 MPSS 固件加载、ready 和 QRTR 服务目录通过 | 0415 用 shim 动态交接低内存，PAS4 30 段和 AUTH 成功，`slave-kernel=0x6`，IPCRTR/QRTR HELLO 与两次 SERVREG 查询有应答。未验证 RMTFS、DMS/UIM/NAS、SIM、射频、注册或数据面。 |
| 传感器 / SLPI | 🟡 协议层仅主机可用 | 已固定外部分支 commit 并原样导入 SSC/QMI codec；strict + ASan/UBSan 主机测试覆盖 framing、SUID、report/sample/proximity 与畸形边界。未接入内核、SLPI transport/firmware、IOHID 或 CoreMotion；运行态仍未开始 |

0396 同轮查询 PAS 12 也返回 `x0=0,x1=0`；这只表示 TZ 报告该 PAS 不支持，
不能据此说传感器硬件不存在，也不代表 SSC/QMI codec 的主机测试变成运行态支持。

0395 是纯主机审计，不接触设备。检查器、合成测试、FDT/ADT 结果和移植边界见
[`sensor-modem-0395 plan`](../../verify/sensor-modem-0395/plan.md) 与
[`static audit`](../../verify/sensor-modem-0395/static-audit.json)。
内存证明范围、最终 ADT `RAMDisk` 属性与只读查询的前置条件已更正，后续以
[`0395 correction`](../../verify/sensor-modem-0395/correction.md) /
[`v2 audit`](../../verify/sensor-modem-0395/static-audit-v2.json) 为准。

## 音频：停在哪儿

- 数据面 2026-11-02 已通：S1 叶子 `AP` 位修正后 `DATA_BUFFER done status=0`，1200 buffer 正常复位。
- 856 B A 形式图（含 `PCM_DEC` + `PCM_CNV`）能 open/start、能推 120 帧，DSP 归还缓冲；三次有效听测均无声。
- HAL capture 与 30-period HAL → AudioReach 连续流已通过（`30/30/30`，六条控制应答全 0）。
- 第 72 轮有效无声定位到功放没有 TDM 时钟（`SYSST=0`、PLL 全 0）。
- 第 73 轮不是 PRM 拒绝：0297 等错了应答类型。正确应答是 `0x02001002` + `0x0800102c`；0298 已离线修好绑定。
- **当前不做音频开机**。重新开启前必须重新构建完整内核与镜像，并通过全部本地门。

## Wi-Fi：当前主线

- 来源：FoXLinne `UniXNU_marble`，固定 commit `7a0d68f…`，BSD-2-Clause-Patent。
- 0299：纯只读 handoff survey；第 74 轮实机通过，未写 Wi-Fi 寄存器、未触发 DMA。
- 0300：QCA6490 上电、PCIe Gen2 ×1 链路与端点身份；只构建，未上机。
- 0301：修正 TCS IRQ 窗口与 C 接口；0300 明确禁用。
- 0302：把 ath11k/manifest、固件、DMA 路由与 SMMU 配置核心打进同一个可重定位内核对象；109 个无线栈对象，Clang 19 通过。
- 0303：`marblewifi=3` 诊断路径仅在 PCIe 身份通过后进入；候选 SMMU bank 取 IDR1 合法范围与准入列表交集，目前仅 CB74，被占用就退出。**这不代表已取得独占或有 Wi-Fi DMA 成功证据**。
- 第 75 次（2026-12-01）已识别 QCA6490/PCIe 端点，无内核 panic；runtime 在 MSI 预检处以 `errno=45`（`ENOTSUP`）退出，尚未进入 SMMU 配置或 DMA。
- MSI 预检已修正为接受合法 64-bit MSI capability，让 ath11k 后端自行尝试 32-vector 到单 vector fallback，并记录 `msi-cap`。修改后的当前源码已完成新一轮完整 XNU 链接：
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-08/kernel.wifi`，31,352,280 bytes，arm64 原始 Mach-O；SHA-256 `ff17c1087de6c3c9c5423cc154cf8b8db89a9057576a8da4859dac531b2c646d`。三个 Wi-Fi 入口符号、runtime/handoff/PCIe/MSI markers 在位；109 个 bundle 对象审计通过。
- 旧的 `wifi-0303-20261201.img` 已用于第 75 次，包含修正前的 MSI 预检，不能复用。第 76 次使用本地候选：
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-candidate-20261202/wifi-0303-msi-20261202.img`，65,122,304 bytes，SHA-256 `50a4f0b319b3ef9b0fccf45d552d889e613351b4d1178b10b158ee4d18dfadc1`；镜像参数错写为 `unentitled_ios_simulator=1`，内核 tunable 是 `unentitled_ios_sim_launch=1`。第 76 轮报告 `namespace 9 / code 0xe (EXEC / WRONG_PLATFORM)`，与拼写错误导致平台 bypass 未启用相符；Wi-Fi runtime 只到 `phase2 milestone=1`，MSI fallback、SMMU/DMA 和固件传输均没有设备证据。随后使用新建工具 `tools/build_wifi_msi_image.py` 重新打包 boot77：
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-boot77-candidate-20261202-final/wifi-0303-msi-boot77.img`，65,122,304 bytes，SHA-256 `c27ca14a258b84aa87a6bace41d2ba1b4afdc8bf5053b0d31a7bebc4f3a47854`，`marbletime=1796193033`，boot-args 435 bytes。正确 tunable 恰好一次且错拼缺席，10 个 kernel segments、shim/image body 和 payload 关系均验证通过。boot77 判据已冻结于提交 `9d91bdd`；身份/HFSX/pre-ring 核验后，用户明确说「直接启动吧」，只执行一次 `fastboot boot`，Sending/Booting 均 OKAY。设备随后回到 recovery，已只读拉取新 ring：total=106288、seq=52，身份匹配且计数前进。launchd、SpringBoard/backboardd 已运行，窗口内无同类内核 panic；Wi-Fi 仍以 `errno=45 milestone=5` 退出，无 `msi-cap`、`map-smmu` 或传输 witness。本轮判为 MSI capability 门失败，且原始 BAR `0x60400004` 不满足冻结表的字面值（掩码地址匹配）。具体 guard 操作数尚无日志，不能把它当作 MSI 硬件或 SMMU/DMA 失败。预算 **77/120**；不重复启动，下一步仅本地调查剩余 capability guard。详见 [`boot77 result`](../../verify/wifi-msi-boot77-plan/result.md)。
- 构建入口、产物定义与分发边界见 [`wifi-ci-handoff.md`](../handoff/wifi-ci-handoff.md)；移植细节见 [`wifi-foxlinne-port.md`](../handoff/wifi-foxlinne-port.md)。
- 后续本地调查已完成：参考板级 walker 没有本地的 64-bit MSI guard；导入 allocator 也没有按 MMC 限制 vector，不能把参考的 retry 路径等同于正确 fallback。当前仅补拒绝原因/offset/raw/errno 并同步 ring，原准入条件未放宽。新诊断内核 `dxb-build-09-caps/kernel.wifi` 已完整链接；boot78 候选为 `wifi-caps-boot78-candidate-20261202/wifi-0303-msi-boot78.img`（均在同一本地构建卷），SHA-256 `79517abdd6e99804e8f411a6f30ffa2c087dea7fae508b0357f7d3ae8211ddad`，`marbletime=1796204471`。16 个真实 walker 主机场景及 ASan/UBSan、109 对象审计、93 累计 marker + 新 marker、CNTP 与封装检查均通过。独立判据见 [`boot78 criteria`](../../verify/wifi-caps-boot78-plan/criteria.md)，本地证据见 [`local result`](../../verify/wifi-caps-local-20261202/result.md)。**尚未做本轮设备前置核验或启动，预算仍 77/120**；下一轮须新的明确启动授权。
- 2026-12-03 boot78 前置门通过后执行一次启动：新身份 ring `marbletime=1796204471`、`total=104660`、`seq=58`，确认 `MARBLE WIFI CAPS: reject=msi-32bit offset=0x50 raw=0x10a7005 errno=45`（QCA6490 MSI 为 32-bit 32-vector + PVM）。预算 **78/120**，详见 [`boot78 result`](../../verify/wifi-caps-boot78-plan/result.md)。随后已移除多余的 `msi-32bit` 检查，并将 Wi-Fi 固件剥离到本地 `RAMDisk` 走 GitHub Actions 构建。
- 2026-12-03 boot79（Actions run `47030393475` + 本地 CNTP 补丁 + `RAMDisk MARBLEFW1`）前/后置检查及单次 `fastboot boot` 完成：新身份 ring `marbletime=1796271084`、`total=115569`。实机已通过 `msi-cap a=0x50 b=0x5`、`map-smmu`、`smmu-banks a=0x4b b=0x1`、128 MiB 连续 DMA 分配（`map-dma-wc a=0x8 b=0x49400000`）与 `CB74`/`slot 6` 路由规划（`smmu a=0x1 b=0x4a0080` → `a=0x2 b=0x4a0006`），在 `SW_WIFI_SMMU_CONTEXT_CHECK` 因 `CB74` `SCTLR != 0` 拒绝（`smmu-rejected a=0x10 b=0x2`，`errno=16`）。预算 **79/120**，详见 [`boot79 result`](../../verify/wifi-msi-boot79-plan/result.md)。
- 2026-12-03 boot80（Actions `#308` run `47041830680`）完成：新身份 ring `marbletime=1796276452`、`total=122234`。实机全通 `CB74`（`slot=6`）SMMU 配置（steps `1,2,3,5,6,7`）、`msi-poll-setup`、`bhi-state a=0 b=0`、`bme-enable a=0x4a b=0x6` 与 `mhi-start`，随后 `nw_wifi_start()` 在 stage 0 失败 `driver-start-failed a=0xfffffff0 b=0`（`-16` / `-EBUSY`），定位到 `marble_wifi_runtime.c` 漏调用 `nw_wifi_control_transport_set()`。预算 **80/120**，详见 [`boot80 result`](../../verify/wifi-smmu-boot80-plan/result.md)。
- 2026-12-03 boot81（Actions `#309` run `47047041325`）完成：新身份 ring `marbletime=1796279143`、`total=55566`。实机通过 `nw_wifi_control_bind` 进入 `ath11k_pci_init()` → `mhi_fw_load_handler()`，并验证 `marblereboot=1` `PSCI SYSTEM_RESET` 在约 2.5 分钟内自动复位；因 `marble_wifi_firmware_get()` 未借出固件返回错误，导致 `Error loading firmware: -2` 与 `failed to power up mhi: -110`（`stage=1`）。预算 **81/120**，详见 [`boot81 result`](../../verify/wifi-mhi-boot81-plan/result.md)。
- 2026-12-03 boot82（Actions `#310` run `47065825241`）完成：引入 `marblewififw`/`marblewifimhi`/`marblewifidrv`/`marblewifireset` 参数化与 `FWDIAG`/`FWFAIL`/`MHI1`/`MHI2` 诊断；新身份 ring `marbletime=1796287283`、`total=56299`、`seq=43`。实机第 381 行捕获 `MARBLE WIFI FWDIAG: pre m=3 s=1 dt=1/0(0)`，结合 `pexpert/pexpert/device_tree.h` 确认 XNU `SecureDTLookupEntry` / `SecureDTGetProperty` 成功返回 `kSuccess = 1`（失败为 `-1`），而 `marble_wifi_firmware.c` 错检查 `!= 0` 导致提前返回 `-ENOENT`。预算 **82/120**，详见 [`boot82 result`](../../verify/wifi-fw-boot82-plan/result.md)。
- 2026-12-03 boot83（Actions `#311` run `47071590638`）完成：**`MARBLE WIFI: runtime exit errno=0 milestone=5`（全流程实机通过）**。修复 `marble_wifi_firmware.c` 的 `XNU_DT_SUCCESS` (`1`) 判定后，新身份 ring `marbletime=1796289586`、`total=57276`、`seq=42` 证实 `fw-inv a=0x2fbf b=0x3` 扫描到全部 `MARBLEFW1` 固件、`firmware-borrow` 借出 `amss.bin`/`board-2.bin`/`m3.bin`、`bhi-transfer a=0x80000` 与 `msi-observed a=0x1` 命中、`bhi-state a=0x2` 进入 Mission Mode、`firmware-and-stack-ready a=0x4 b=0x2d`（`stage=4`、45 次 MSI）并正常退栈释放。预算 **83/120**，详见 [`boot83 result`](../../verify/wifi-fw-boot83-plan/result.md)。
- 2026-12-03 boot84（Actions `#313` run `47088394286`）完成：`0304-marble-wifi-net-interface.patch` + `marblewifinet=1 marblewifireside=60` 实机成功加载 `MarbleWifiNet`、`org.unixnu.wifi.control`、`en0`（`mac=00:03:7f:12:6c:51`，`102` 信道）并在 60 秒驻留期处理 `wifid` 发出的 133 条 `Apple80211` 请求（期间零崩溃）；因 `nw_wifi_scan()` 仅向 control 通道发 `NW_CONTROL_SCAN_REQUEST` 等待 supplicant 回 `NW_CONTROL_SCAN`，故无用户态 supplicant 时 `scans=0`，且 60 秒退出阶段调用 `net_set_events_op(NULL)` 传入 `NULL` 给 `_nw_wifi_set_events()` 触发空指针 panic（`pc=0xfffffe0007b0d528` / `lr=0xfffffe0007bf819b`）。预算 **84/120**，详见 [`boot84 result`](../../verify/wifi-net-boot84-plan/result.md)。已修好 `marble_wifi_runtime.c`（禁传 `NULL` + `self_scan_sess` 自驱 `NW_CONTROL_INFO`→`NW_CONTROL_SCAN`）。
- 2026-12-03 boot85（Actions `#314` run `47097699341`）完成：**`errno=0 milestone=5` 无 panic 完整退出并自动 `PSCI SYSTEM_RESET` 回 Android**。`en0`（`mac=00:03:7f:12:15:96`）稳定运行 60 秒并处理 145 条 `wifid` `Apple80211` 请求，`self-scan-attach`/`sent` 已送达 `cfg80211`，因未带 `NW_CONTROL_ATTR_SCAN_SSIDS` 被 `rdev-ops.h:463` `WARN_ON_ONCE(!n_ssids && ssids)` 返回 `-EINVAL`（`a=0x1`）；已在 `marble_wifi_runtime.c` 补充 33B 通配 SSID 属性。预算 **85/120**，详见 [`boot85 result`](../../verify/wifi-net-boot85-plan/result.md)。
- 2026-12-03 boot86（Actions `#315` run `47102273194`）完成：**首次实机射频空扫命中周围真实热点 `MARBLE WIFI AP: 2e:bb:ac:af:cb:07 ch=6 rssi=-23 ssid=CMCC-EDU`（`self-scan-finish a=0 b=0x1`、`scan-complete a=0x1 b=0x1`）**；扫完立即 `nw_wifi_control_detach()` + `nw_wifi_power(1)` 后触发 `MARBLE Wi-Fi shim reported a fatal error` panic（无同步最后一行日志），设备回到 recovery。预算 **86/120**，详见 [`boot86 result`](../../verify/wifi-net-boot86-plan/result.md)。已更新 `marble_wifi_runtime.c`（保留会话仅在用户态连接或退出时 detach + `halt()` 打印最近 `level<=3` 错误行）推 `#316`。
- 2026-12-03 boot87（Actions `#316` run `47111129443`）完成：**Milestone 1 全部判据 PASS（`errno=0 milestone=5`）**。保留 `self_scan_sess` 期间，实机 `en0`（`mac=00:03:7f:12:c9:15`，102 信道）+ `org.unixnu.wifi.control` + `IO80211` 完成真机空扫发现热点 `NVRE17289249`（`64:db:8b:ec:bd:69 ch=1 rssi=-60`），稳定服务 iOS `wifid` 的 149 条 `Apple80211` 请求满 60 秒（`net-reside-done a=0x1 b=0x1`），随后零崩溃退栈并通过 `PSCI SYSTEM_RESET` 自动复位回 Android。预算 **87/120**，详见 [`boot87 result`](../../verify/wifi-net-boot87-plan/result.md)。

- 2026-12-05 boot88–106（`#317`–`#339`）完成：**Wi-Fi 端到端打通**。88/89 补齐 `wifid` 的 ioctl（`102 EOPNOTSUPP` 清零）；90 定位重入扫描；93 控制面首次真正发帧；94 发现 `nw_cfg80211_begin_attempt()` 在驱动 worker 线程上 `dev_close` 自死锁（join 拖 30 秒）；95/96 开放网络首次走到 DHCP 与双向 ARP。之后把用户态守护进程装进根卷：iOS 16 的 launchd **不读** `/System/Library/LaunchDaemons`（任务表来自签名缓存），所以替换 `launchd_cache_loader` 并**按签名身份**重签；boot task 里**不能先 fork**（`launchd port not valid`），改用 `posix_spawn`；配置必须是该构建编译进去的字段；驱动接口名是 `en0`。**第 106 次开机：开放与 WPA2-PSK 都连上，`result=0` + DHCP。** 预算上限由 120 提到 150。详见 [`boot106 result`](../../verify/wifi-join-boot106-plan/result.md) 与 [`wifi-station-handoff.md`](../handoff/wifi-station-handoff.md)。

## 已知风险：f2fs 与尾部 root 重叠

root 镜像写在 userdata 尾部，但 **f2fs 没有被缩小，GPT 也没有改**，所以 f2fs 仍声明占有整块 224.2 GiB；
Android 写满就会吃掉 root。研究机日常还要开 Android，因此这是**活的风险**，不是理论问题。

目前没有机制阻止它，只能事后发现：开机前重读 HFS+ 卷头签名与 free 块数，发现被覆盖就重新分块写尾部。
长期方案二选一（都还没做）：把 f2fs 超级块的可用块数改到 root 之前，或建立自动预检/重写流程。
详见项目根 `docs/08-dual-boot-plan.md` §2。

## 预算与纪律

- 总开机预算 **155/300**（操作者把上限从 150 提到 300，Wi-Fi + GPU 共用）；Wi-Fi 第 106 轮已达成扫描 → 关联 → 四次握手 → DHCP，第 109 轮确认 DHCP/DNS/默认路由/ARP 都在，当前卡在 SystemConfiguration 对 `com.apple.wifi.manager` 的绑定；音频暂停在 73。
- 只允许 `fastboot boot`；禁止 flash / erase / format / set_active / oem 写命令。
- 一次开机一个会话；每次开机前完成本地验证；判据表先写死再开机。
- 不主动 collapse GPU；没有用户明确许可不开 GPU 枪。
