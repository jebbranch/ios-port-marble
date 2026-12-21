# 当前状态

> 本页只回答「现在在哪、下一步是什么」。按时间的记录看 [`chronology.md`](chronology.md)；
> 可复现的构建与启动配方看 [`START-HERE.md`](START-HERE.md)。

## 一句话

0394 DPU page-flip 候选已完整构建、静态核验，并按授权完成唯一一次 RAM-only
`fastboot boot` handoff（Sending/Booting 均 `OKAY`）；设备已从 KEEPALIVE boot
回到 Recovery。匹配 ring 证明 DPU `ready=1` 并有 300 次 flip 计数，
无 latch timeout；但操作者目测普通 UI 滚动/拖动时黑色 gap 仍出现，因此视觉
目标未达成。ring 还显示 30Hz 配置下约 13–15 次拷贝/秒、平均 44.7ms，另有
一次约 4.07 秒 copy gap 与 framebuffer off/on/wake 同期；这是后续只读分析线索，
不是已证实根因。0394 不重跑，预算为 Wi-Fi **96/120**、GPU **254/300**。

0396 的只读 PAS 查询镜像已完成主机侧构建与最终静态预检，带 `marblereboot=1`。
仅查询 PAS 4/12，不启固件、不做 metadata/mem-setup；identity-matched ring 中
INFO 可用、PAS 4/12 均由 TZ 返回 unsupported（`x0=0, x1=0`），无 unknown/error，
`firmware=0`。查询线程同步 ring 并请求 PSCI reset，设备已回 Recovery。
中间版本因 SCM INFO 调用 convention、
旧 prelink 和缺少 PASQ 专用自动复位被否决；最终版使用标准 SMC64，并按本轮内核
重算 `prelink.rel`。Recovery/存储/ring 严格前检通过后，已在 2026-12-21
02:29:57–02:29:59 +08:00 完成唯一一次 RAM-only 启动，Sending/Booting 均
`OKAY`；新 ring 身份匹配且 PSCI reset marker 已记录，设备回到 Android 再由
标准 reboot 进入 Recovery。独立 PASQ 启动 **1/1**。
HFSX 仍完整，free blocks 未变。该诊断不自动重试；Wi-Fi/GPU/audio profile 均未启用，
原子系统预算不变。详见
[`0396 build`](../../verify/sensor-modem-0396/build.md) 与
[`0396 preflight`](../../verify/sensor-modem-0396/static-preflight.json) 与
[`0396 result`](../../verify/sensor-modem-0396/result.md)。

当前进行 0398 boot-args 收缩：`cpus=8` 固定为内核常量；serial/GICR/watchdog、
UFS root 选择/范围/写权限及 audio-install/Wi-Fi 诊断等级进入编译期
`MARBLE_FIXED_PROFILE`。matching boot-args 不再发到镜像，冲突值由打包器拒绝；
运行时 PE 解析也不能覆盖内核 profile。主机测试已验证无参数解析、冲突忽略、
跨非-marble构建隔离与短 cmdline；0398 隔离全量构建已推进到 source patch
和 bootstrap 阶段，但本机没有完成新的 kernel/image：首次手动 make 漏了 DXB
的 `BUILD_WERROR=0`，第二次按正确 flags 又被旧 DXB 的 bootstrap 依赖/环境
流程阻塞。profile 源文件本身没有编译错误，0396+0398 clean replay、strict
PE/profile ASan/UBSan 和打包器测试均通过。

按用户选择 A 已推送 `interrupt` 并完成 macOS 15 CI #522
（run `50727280010`，commit `90e4e07`）：Build 成功，但补丁准入失败。
已取回且核对 commit/digest 的公开诊断明确指出：0365 格式损坏、0396 的
`marble_adsp.c:43` 上下文不匹配；0398 显示已应用，但尚未执行 marker 门。
该失败 run 仍因旧 workflow 的 `always()` 发布了 kernel，**不能使用
kernel-latest 中这份产物**。已修复 0365 hunk 计数与 0396 ADSP 上下文，
使编号补丁可重放；新增离线回放测试逐项通过，0398 对集成源码反向/正向回放
一致。已补回 legacy 内核的 `CPUS` 环境覆盖并增加回归；固定 profile 仍只接受
`CPUS=8`。workflow 已改为发布失败关闭、`interrupt` 默认 iOS target / 隔离
release，并在 marker 门前运行严格 profile/PASQ 与补丁回放测试，不扩大 skip
allowlist。#523 的 Build、补丁/marker 门通过但 Collect 失败，发布被正确阻止。
#524（run `50734810781`、commit `c8f98cb`）在 iOS target 下完整通过，包括
Build、patch/marker gate、Collect 和 `kernel-profile` 发布。raw kernel SHA
`128653ea…b8de84e4` 与 release manifest 相符；唯一 CNTP 位于 `0x490388`，
仅此处改 NOP。已按新 kernel 重建 prelink：13 kexts / 391106 relocations，
uncatchable/missing/outside/extra 全 0。

kernel/prelink 位于持久工作区 `out/fixed-profile-0398-ci524/`。0398 Android
boot-v4 image 已完整生成并由 profile-only checker 通过：107,896,832 B、
SHA-256 `256c0954…885b726`，boot-args 219/590 B，fixed marker kernel/image
各唯一一次，14 fixed keys 均不在 cmdline，10 个 kernel payload segments 与
CNTP-patched kernel 精确一致。image 不带 Wi-Fi/GPU/audio/Torch 资产或运行
开关，也不重复 `marblepasq=1`。没有访问或启动设备；下一步正好需要当前
Recovery/HFSX/ring 前检和用户确认一次 RAM-only `fastboot boot`。证据/冻结
标准见
[`0398 CI`](../../verify/fixed-profile-0398-ci/README.md)；
语义见 [`固定 profile`](../reference/marble-fixed-profile.md)。

基带可行性复核了用户提供的 UniXNU_marble sensor/cellular branch：参考树已有
完整 MPSS/PAS4/QcomBaseband/Xigua 实机路径，并记录 marble 设备达到 modem
stage 12、SIM/WDS、5G/IMS/DNS/HTTP。它不是当前 XNU8796/20H392 目标的直接
修复：本机 PAS4 query 仍是 unsupported，参考代码使用的 `0x9ee00000` CVP
scratch 与本地 owner gate 冲突，且依赖缺失的 MPSS/RMTFS 输入并耦合 ADSP。
没有复制代码、构建或启动。详情及下一步离线门见
[`UniXNU cellular review`](../../verify/sensor-modem-0395/unixnu-cellular-reference-review-20261221.md)。

基带安全实现切片已推进到 0401。0399 现在是严格的纯 MDT/MBN codec：
ELF32/ELF64 header/hash metadata、relocatable span/place、split `.bNN` 读取；
测试按 piece 编号取数据，逐字节验证 load/hash/gap 结果，并覆盖 null、截断、
hash/index、重叠、溢出和 8,192 个确定性 header mutation。0400 新增纯
SMEM partition/uncached allocation 与 SMP2P named-entry/SSR-ack codec，所有
读写都限于 caller-owned、已验证范围的 buffer；两者都不调用 PAS、不映射
MMIO、不 ring IPCC、不等待、不启动 MPSS/SLPI。0401 又加入来自参考仓、
经边界收紧的 GLINK FIFO/channel 与 QRTR/QMI/service-locator codec；它们只
处理 caller-owned FIFO/packet buffer，不接 IPCC doorbell 或 QMI service
runtime。strict Clang、ASan/UBSan、0399/0401 clean replay 和 profile host
gate 均通过，唯一 linked witnesses 是
`MARBLE MDT0399: codec=2 hardware=0` 与
`MARBLE QCOMIPC0400: smem=1 smp2p=1 hardware=0`、
`MARBLE GLINK0401: codec=1 hardware=0` 与
`MARBLE QRTR0401: qmi=1 servloc=1 hardware=0`。这些是代码可用性证人，
不是基带 ready 证据；低 PA ownership、MPSS 输入和本机 PAS4 unsupported 门
仍然关闭。证据见
[`modem codec result`](../../verify/modem-codecs-0399-0400/result.md)。
端到端缺口矩阵见
[`0401 port-gap matrix`](../../verify/sensor-modem-0395/port-gap-matrix-0401.md)。

用户已授权 modem 专项在硬上限 500 次内重复 RAM-only 启动；当前计数为
**0/500**。这只扩大测试次数，不改变 `fastboot boot`、不写分区、不绕过
PAS/TZ 和内存 ownership 的红线。设备当前未处于 fastboot，0399–0401
modem-enabled image 也尚未生成；预算和逐轮记录见
[`modem boot budget 0402`](../../verify/sensor-modem-0395/modem-boot-budget-0402.md)。

完整 0394 判据、构建记录和静态报告见
[`criteria`](../../verify/wifi-ui-0394-20261220/criteria.md)、
[`build`](../../verify/wifi-ui-0394-20261220/build.md) 和
[`static preflight`](../../verify/wifi-ui-0394-20261220/static-preflight.json)、
[`matched ring`](../../logs/ring-wifi-ui-0394-20261220.txt)、
[`launch result`](../../verify/wifi-ui-0394-20261220/result.md)。

0393 纯计时诊断已完成：匹配 ring 证明充电状态在约 3 秒轮询中正确切换，
`IOPMPowerSource::updateStatus()` 最长 638 微秒；插拔状态切换附近 UI 帧持续推进。
末尾另有约 2 秒画面停更，但当时充电状态保持接入，ring 在恢复前结束，不能把它
认作用户报告的约 5 秒插拔迟滞。暂不改 battery mapping；若状态栏充电图标仍迟缓，
下一段未测边界是发布后的 UI/client 处理。黑色撕裂另行处理。预算为
Wi-Fi **95/120**、GPU **253/300**。

0392 对照 ring 已回收并证明 USB-online 随拔线变 0、重连变 1；但用户报告插拔
前后设备响应慢。ring 在 USB 离线区间附近有 5.35 秒帧间隔，现有证据不能证明
电池通知是原因。0393 不改 battery mapping，只新增 poll gap、publish 耗时和
`IOPMPowerSource::updateStatus()` 耗时见证。黑色撕裂仍未解决，仍需另行审计
marble DPU 前后缓冲和页翻转。

详细证据见
[`0392 criteria`](../../verify/wifi-ui-0392-20261220/criteria.md)、
[`build`](../../verify/wifi-ui-0392-20261220/build.md)、
[`static preflight`](../../verify/wifi-ui-0392-20261220/static-preflight.json)、
[`device preflight`](../../verify/wifi-ui-0392-20261220/preflight-launch.json)、
[`result`](../../verify/wifi-ui-0392-20261220/result.md) 和
[`ring`](../../logs/ring-wifi-ui-0392-20261220.txt)。

0393 单次启动及充电响应实测见
[`criteria`](../../verify/wifi-ui-0393-20261220/criteria.md)、
[`build`](../../verify/wifi-ui-0393-20261220/build.md)、
[`static preflight`](../../verify/wifi-ui-0393-20261220/static-preflight.json)、
[`device preflight`](../../verify/wifi-ui-0393-20261220/preflight-launch.json)、
[`result`](../../verify/wifi-ui-0393-20261220/result.md) 和
[`ring`](../../logs/ring-wifi-ui-0393-20261220.txt)。

0388 已确认 PCI Command 两次安全通过；SMMU snapshot 以 `EBUSY` 失败关闭，并记录
`slot=6 reason=2`、候选 `CB74`、`SMR=0x80001801`、`S2CR=0x4a`。同一 ring 在 Wi-Fi 前记录
MarbleAudio 已用 SID `0x1801`、CB74 建立 DMA context；slot 6 冲突来自本轮音频路径。`en0`
控制端点仍未就绪，Wi-Fi 不可用。0388 post `total/seq=278275/271` 低于 pre-ring
`1161376/5994`；精确构建源码确认 SWEETLOG 的 total/seq 每次 kernel boot 都从零开始，所以
这是预期的 boot-local 计数，不是旧 ring 证据。0388 的唯一 marbletime 与本轮 marker 仍有效，
不重跑 0388。

## 2026-12-20 · 0385 UI user-client 实机结果与显示裁切根因

0385 针对 0389 的 `IO80211Interface uc type 0 refused`，只补 type-0
`IO80211APIUserClient` 的创建/生命周期与有界 selector 日志；所有 selector 仍返回
`kIOReturnUnsupported`。`en0 caps=0` 与已通过的 SMMU/BME/MHI/WPA2/DHCP/ARP 路径均未改。
候选 kernel、prelink、39-entry RAMDisk、payload 与 Android boot image 已本地完整构建，
静态核验通过；RAMDisk 相对 0388 仅 `prelink.rel` 随内核地址变化。

镜像
[`shim-xnu.img`](../../out/wifi-ui-0385-20261220/shim-xnu.img)，122,896,384 B，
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
预算 **241/300**。详见 [`metal-m0-2026-12-08.md`](metal-m0-2026-12-08.md) 与
[`metal-bridge-ci.md`](metal-bridge-ci.md)。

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

详见 [`PRELINK-2026-12-07.md`](PRELINK-2026-12-07.md)。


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
| 基带 / modem | 🟠 TZ 不支持 PAS 4 | 0396 identity-matched ring 中 INFO 可用，PAS 4 返回 `x0=0,x1=0`；无固件 bring-up。低 PA ownership 和其他启动门仍未证，不尝试认证绕过 |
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
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-boot77-candidate-20261202-final/wifi-0303-msi-boot77.img`，65,122,304 bytes，SHA-256 `c27ca14a258b84aa87a6bace41d2ba1b4afdc8bf5053b0d31a7bebc4f3a47854`，`marbletime=1796193033`，boot-args 435 bytes。正确 tunable 恰好一次且错拼缺席，10 个 kernel segments、shim/image body 和 payload 关系均验证通过。boot77 判据已冻结于提交 `9d91bdd`；身份/HFSX/pre-ring 核验后，用户明确说「直接启动吧」，只执行一次 `fastboot boot`，Sending/Booting 均 OKAY。设备随后回到 recovery，已只读拉取新 ring：total=106288、seq=52，身份匹配且计数前进。launchd、SpringBoard/backboardd 已运行，窗口内无同类内核 panic；Wi-Fi 仍以 `errno=45 milestone=5` 退出，无 `msi-cap`、`map-smmu` 或传输 witness。本轮判为 MSI capability 门失败，且原始 BAR `0x60400004` 不满足冻结表的字面值（掩码地址匹配）。具体 guard 操作数尚无日志，不能把它当作 MSI 硬件或 SMMU/DMA 失败。预算 **77/120**；不重复启动，下一步仅本地调查剩余 capability guard。详见 [`boot77 result`](../verify/wifi-msi-boot77-plan/result.md)。
- 构建入口、产物定义与分发边界见 [`wifi-ci-handoff.md`](wifi-ci-handoff.md)；移植细节见 [`wifi-foxlinne-port.md`](wifi-foxlinne-port.md)。
- 后续本地调查已完成：参考板级 walker 没有本地的 64-bit MSI guard；导入 allocator 也没有按 MMC 限制 vector，不能把参考的 retry 路径等同于正确 fallback。当前仅补拒绝原因/offset/raw/errno 并同步 ring，原准入条件未放宽。新诊断内核 `dxb-build-09-caps/kernel.wifi` 已完整链接；boot78 候选为 `wifi-caps-boot78-candidate-20261202/wifi-0303-msi-boot78.img`（均在同一本地构建卷），SHA-256 `79517abdd6e99804e8f411a6f30ffa2c087dea7fae508b0357f7d3ae8211ddad`，`marbletime=1796204471`。16 个真实 walker 主机场景及 ASan/UBSan、109 对象审计、93 累计 marker + 新 marker、CNTP 与封装检查均通过。独立判据见 [`boot78 criteria`](../verify/wifi-caps-boot78-plan/criteria.md)，本地证据见 [`local result`](../verify/wifi-caps-local-20261202/result.md)。**尚未做本轮设备前置核验或启动，预算仍 77/120**；下一轮须新的明确启动授权。
- 2026-12-03 boot78 前置门通过后执行一次启动：新身份 ring `marbletime=1796204471`、`total=104660`、`seq=58`，确认 `MARBLE WIFI CAPS: reject=msi-32bit offset=0x50 raw=0x10a7005 errno=45`（QCA6490 MSI 为 32-bit 32-vector + PVM）。预算 **78/120**，详见 [`boot78 result`](../verify/wifi-caps-boot78-plan/result.md)。随后已移除多余的 `msi-32bit` 检查，并将 Wi-Fi 固件剥离到本地 `RAMDisk` 走 GitHub Actions 构建。
- 2026-12-03 boot79（Actions run `47030393475` + 本地 CNTP 补丁 + `RAMDisk MARBLEFW1`）前/后置检查及单次 `fastboot boot` 完成：新身份 ring `marbletime=1796271084`、`total=115569`。实机已通过 `msi-cap a=0x50 b=0x5`、`map-smmu`、`smmu-banks a=0x4b b=0x1`、128 MiB 连续 DMA 分配（`map-dma-wc a=0x8 b=0x49400000`）与 `CB74`/`slot 6` 路由规划（`smmu a=0x1 b=0x4a0080` → `a=0x2 b=0x4a0006`），在 `SW_WIFI_SMMU_CONTEXT_CHECK` 因 `CB74` `SCTLR != 0` 拒绝（`smmu-rejected a=0x10 b=0x2`，`errno=16`）。预算 **79/120**，详见 [`boot79 result`](../verify/wifi-msi-boot79-plan/result.md)。
- 2026-12-03 boot80（Actions `#308` run `47041830680`）完成：新身份 ring `marbletime=1796276452`、`total=122234`。实机全通 `CB74`（`slot=6`）SMMU 配置（steps `1,2,3,5,6,7`）、`msi-poll-setup`、`bhi-state a=0 b=0`、`bme-enable a=0x4a b=0x6` 与 `mhi-start`，随后 `nw_wifi_start()` 在 stage 0 失败 `driver-start-failed a=0xfffffff0 b=0`（`-16` / `-EBUSY`），定位到 `marble_wifi_runtime.c` 漏调用 `nw_wifi_control_transport_set()`。预算 **80/120**，详见 [`boot80 result`](../verify/wifi-smmu-boot80-plan/result.md)。
- 2026-12-03 boot81（Actions `#309` run `47047041325`）完成：新身份 ring `marbletime=1796279143`、`total=55566`。实机通过 `nw_wifi_control_bind` 进入 `ath11k_pci_init()` → `mhi_fw_load_handler()`，并验证 `marblereboot=1` `PSCI SYSTEM_RESET` 在约 2.5 分钟内自动复位；因 `marble_wifi_firmware_get()` 未借出固件返回错误，导致 `Error loading firmware: -2` 与 `failed to power up mhi: -110`（`stage=1`）。预算 **81/120**，详见 [`boot81 result`](../verify/wifi-mhi-boot81-plan/result.md)。
- 2026-12-03 boot82（Actions `#310` run `47065825241`）完成：引入 `marblewififw`/`marblewifimhi`/`marblewifidrv`/`marblewifireset` 参数化与 `FWDIAG`/`FWFAIL`/`MHI1`/`MHI2` 诊断；新身份 ring `marbletime=1796287283`、`total=56299`、`seq=43`。实机第 381 行捕获 `MARBLE WIFI FWDIAG: pre m=3 s=1 dt=1/0(0)`，结合 `pexpert/pexpert/device_tree.h` 确认 XNU `SecureDTLookupEntry` / `SecureDTGetProperty` 成功返回 `kSuccess = 1`（失败为 `-1`），而 `marble_wifi_firmware.c` 错检查 `!= 0` 导致提前返回 `-ENOENT`。预算 **82/120**，详见 [`boot82 result`](../verify/wifi-fw-boot82-plan/result.md)。
- 2026-12-03 boot83（Actions `#311` run `47071590638`）完成：**`MARBLE WIFI: runtime exit errno=0 milestone=5`（全流程实机通过）**。修复 `marble_wifi_firmware.c` 的 `XNU_DT_SUCCESS` (`1`) 判定后，新身份 ring `marbletime=1796289586`、`total=57276`、`seq=42` 证实 `fw-inv a=0x2fbf b=0x3` 扫描到全部 `MARBLEFW1` 固件、`firmware-borrow` 借出 `amss.bin`/`board-2.bin`/`m3.bin`、`bhi-transfer a=0x80000` 与 `msi-observed a=0x1` 命中、`bhi-state a=0x2` 进入 Mission Mode、`firmware-and-stack-ready a=0x4 b=0x2d`（`stage=4`、45 次 MSI）并正常退栈释放。预算 **83/120**，详见 [`boot83 result`](../verify/wifi-fw-boot83-plan/result.md)。
- 2026-12-03 boot84（Actions `#313` run `47088394286`）完成：`0304-marble-wifi-net-interface.patch` + `marblewifinet=1 marblewifireside=60` 实机成功加载 `MarbleWifiNet`、`org.unixnu.wifi.control`、`en0`（`mac=00:03:7f:12:6c:51`，`102` 信道）并在 60 秒驻留期处理 `wifid` 发出的 133 条 `Apple80211` 请求（期间零崩溃）；因 `nw_wifi_scan()` 仅向 control 通道发 `NW_CONTROL_SCAN_REQUEST` 等待 supplicant 回 `NW_CONTROL_SCAN`，故无用户态 supplicant 时 `scans=0`，且 60 秒退出阶段调用 `net_set_events_op(NULL)` 传入 `NULL` 给 `_nw_wifi_set_events()` 触发空指针 panic（`pc=0xfffffe0007b0d528` / `lr=0xfffffe0007bf819b`）。预算 **84/120**，详见 [`boot84 result`](../verify/wifi-net-boot84-plan/result.md)。已修好 `marble_wifi_runtime.c`（禁传 `NULL` + `self_scan_sess` 自驱 `NW_CONTROL_INFO`→`NW_CONTROL_SCAN`）。
- 2026-12-03 boot85（Actions `#314` run `47097699341`）完成：**`errno=0 milestone=5` 无 panic 完整退出并自动 `PSCI SYSTEM_RESET` 回 Android**。`en0`（`mac=00:03:7f:12:15:96`）稳定运行 60 秒并处理 145 条 `wifid` `Apple80211` 请求，`self-scan-attach`/`sent` 已送达 `cfg80211`，因未带 `NW_CONTROL_ATTR_SCAN_SSIDS` 被 `rdev-ops.h:463` `WARN_ON_ONCE(!n_ssids && ssids)` 返回 `-EINVAL`（`a=0x1`）；已在 `marble_wifi_runtime.c` 补充 33B 通配 SSID 属性。预算 **85/120**，详见 [`boot85 result`](../verify/wifi-net-boot85-plan/result.md)。
- 2026-12-03 boot86（Actions `#315` run `47102273194`）完成：**首次实机射频空扫命中周围真实热点 `MARBLE WIFI AP: 2e:bb:ac:af:cb:07 ch=6 rssi=-23 ssid=CMCC-EDU`（`self-scan-finish a=0 b=0x1`、`scan-complete a=0x1 b=0x1`）**；扫完立即 `nw_wifi_control_detach()` + `nw_wifi_power(1)` 后触发 `MARBLE Wi-Fi shim reported a fatal error` panic（无同步最后一行日志），设备回到 recovery。预算 **86/120**，详见 [`boot86 result`](../verify/wifi-net-boot86-plan/result.md)。已更新 `marble_wifi_runtime.c`（保留会话仅在用户态连接或退出时 detach + `halt()` 打印最近 `level<=3` 错误行）推 `#316`。
- 2026-12-03 boot87（Actions `#316` run `47111129443`）完成：**Milestone 1 全部判据 PASS（`errno=0 milestone=5`）**。保留 `self_scan_sess` 期间，实机 `en0`（`mac=00:03:7f:12:c9:15`，102 信道）+ `org.unixnu.wifi.control` + `IO80211` 完成真机空扫发现热点 `NVRE17289249`（`64:db:8b:ec:bd:69 ch=1 rssi=-60`），稳定服务 iOS `wifid` 的 149 条 `Apple80211` 请求满 60 秒（`net-reside-done a=0x1 b=0x1`），随后零崩溃退栈并通过 `PSCI SYSTEM_RESET` 自动复位回 Android。预算 **87/120**，详见 [`boot87 result`](../verify/wifi-net-boot87-plan/result.md)。

- 2026-12-05 boot88–106（`#317`–`#339`）完成：**Wi-Fi 端到端打通**。88/89 补齐 `wifid` 的 ioctl（`102 EOPNOTSUPP` 清零）；90 定位重入扫描；93 控制面首次真正发帧；94 发现 `nw_cfg80211_begin_attempt()` 在驱动 worker 线程上 `dev_close` 自死锁（join 拖 30 秒）；95/96 开放网络首次走到 DHCP 与双向 ARP。之后把用户态守护进程装进根卷：iOS 16 的 launchd **不读** `/System/Library/LaunchDaemons`（任务表来自签名缓存），所以替换 `launchd_cache_loader` 并**按签名身份**重签；boot task 里**不能先 fork**（`launchd port not valid`），改用 `posix_spawn`；配置必须是该构建编译进去的字段；驱动接口名是 `en0`。**第 106 次开机：开放与 WPA2-PSK 都连上，`result=0` + DHCP。** 预算上限由 120 提到 150。详见 [`boot106 result`](../verify/wifi-join-boot106-plan/result.md) 与 [`wifi-station-handoff.md`](wifi-station-handoff.md)。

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
