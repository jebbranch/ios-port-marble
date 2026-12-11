# marble XNU —— iOS 16 内核跑在 Redmi Note 12 Turbo 上

把 Apple 开源的 **XNU 8796.141.3**（iOS 16 同期内核）和 **iPhone X 的 iOS 16.7.16 用户态**
跑到 **Redmi Note 12 Turbo（marble / SM7475 / Snapdragon 7+ Gen 2）**上。
启动方式是 **shim + `fastboot boot`，纯 RAM 运行**：不刷 boot、不写 userdata、不改 GPT。
测试结束内核自己复位，手机回到 TWRP/Android。

> 研究项目，仅供学习与实验。不分发 Apple 固件/用户态镜像；
> 不要把这套东西当作日常可用的手机系统。

**音频出声了（2026-12-09，第 351–357 次开机）：参考项目的 AudioReach 板级层整体移植到我们自己的
GLINK 传输上——GENI SE15 I2C、两颗 AW88263、96 kHz TDM、用户态 HAL 经 `/dev/marble-speaker` 送 PCM。
冷启动约 2 分钟后（DSP 图就绪）直接有声，锁屏/解锁不丢声；`-15 dB` 固定余量，最大音量仍有轻微破音（未做本机调音）。**

**Wi-Fi 已打通（2026-12-05，第 106 次开机）：开放网络与 WPA2-PSK 都能连上真实热点，拿到 DHCP 地址并挂到 `en0`。**

**GPU 执行了第一条 Metal 命令（2026-12-09）：Metal 的 `MTLBlitCommandEncoder` 填充
走完 metal2vulkan → Turnip → NativeAdreno ABI → 内核 `NativeAdrenoSubmit` → Adreno 725 的 CP，
读回值与提交值一致（`MARBLE SUBMIT: buffers=1 bytes=1148`）。**

**GPU 越过内核与硬件初始化（2026-12-06）：GMU / GX / CP / ZAP / secure exit / CPU↔GPU 一致性全部通过，
SPI 332 中断接入；IOKit 的类布局已与 Apple 原版 iOS 内核对齐。**

蓝牙未做。总开机 357/500（Wi-Fi + GPU + 音频共用）。
按时间的记录看 [`docs/status/chronology.md`](docs/status/chronology.md)，当前状态看
[`docs/status/STATUS.md`](docs/status/STATUS.md)，可复现配方看 [`docs/handoff/START-HERE.md`](docs/handoff/START-HERE.md)。

## 当前状态

| 子系统 | 状态 |
|---|---|
| XNU early boot（16K 页 / GICv3 / vtimer / framebuffer） | ✅ |
| 启动到 SpringBoard / 设置 | ✅ CPU 软件渲染 |
| 触摸 / 按键 | ✅（触摸有已知限制） |
| UFS 读写、HFS+ root（userdata 尾部） | ✅ |
| 8 核 SMP | ✅（发热偏大） |
| 电池 | ✅ 基本实现（电流为负 = 充电、为正 = 放电） |
| 关机 | ✅ userland 关机会真正断电 |
| USB（枚举 / 部分传输） | 🟡 |
| ADSP（PAS + GLINK + AudioReach APM） | ✅ GLINK 通、图可 open/prepare/start、TDM 参数全 status 0 |
| 音频（HAL / TDM / 功放） | ✅ 真机出声（参考实现整体移植）：`marble-audio=3` 下板级层准备 SMMU stream 0x1801 + DMA，DSP 图 open/start 成功，两颗 AW88263（`id=2032`）由 GENI SE15 配置；用户态 HAL 覆盖 `AppleAOPAudioPlugin.driver` 写 `/dev/marble-speaker`。冷启动约 2 分钟后出声，锁屏/解锁立即恢复。详见 [`xnu/wip-20261209/AUDIO-README.md`](xnu/wip-20261209/AUDIO-README.md) |
| Wi-Fi | ✅ 扫描列出真实 AP，`authenticate → associate status=0`，DHCP 拿到地址（`10.212.125.48` / `192.168.179.48`），`configd` 挂到 `en0`。开放与 WPA2-PSK 均通过：四次握手由装进根卷的用户态守护进程完成 |
| 蓝牙 | ⬜ 未开始（与 Wi-Fi 共用 QCA6490，固件/传输层未碰） |
| GPU（Adreno 725 / gen7 GMU） | 🚧 **真有 GPU 提交了**；present 与对象图其余部分待补。另有**待修复**：周期性 SMMU context fault（故障地址为 64 位"野地址"，报错 VM 非 bank 属主，自愈靠 GPU 复位），高刷与稳定渲染被它拖住 | Apple 的 13 个 kext 已在本内核里装载并 start；Metal 侧第一次交出设备：`MTLCreateSystemDefaultDevice` 返回 `Marble Adreno 725`，`newCommandQueue` 返回队列，`acceleratorPort=0xa07`。插件契约四条（`_MTLDevice` 子类、`MTLDevice`、私有 `MTLDeviceSPI`、`initWithAcceleratorPort:` 非 nil）全部在真机上钉住。队列之后撞墙：崩进 `Metal.framework` 内部且不随接口移动，说明它要的是对象图而不是"长得像"。metal2vulkan 后端已在 CI 编出（231 个 `nmb_*`，13.5 MB 链进插件）并在真机加载执行。Turnip 已铺进 bundle、按 `0x4147` 打开、过掉内存类型闸门；插件补上真实 `MTLBuffer` 与编码器后，一次 blit fill 走完 CP（1148 字节 IB，读回 `0xab`），present（`0x4d000033`）仍为 0。见 [`docs/status/metal/metal-m0-2026-12-08.md`](docs/status/metal/metal-m0-2026-12-08.md)。 |
| 基带 / modem | ⬜ 未开实验；先决门是 306 MB `mpss_region` |

Wi-Fi 这条路的关键结论（换三次开机才拿到，写在这里省下一次）：iOS 16 的 `launchd` **不读** `/System/Library/LaunchDaemons`，任务表来自签名缓存；替换 `/usr/libexec/launchd_cache_loader` 会被**按签名身份**校验（用 `-i com.apple.launchd_cache_loader` 重签才过）；boot task 里**不能先 fork**，否则 loader 拿不到 launchd 端口（`abort: launchd port not valid`），要用 `posix_spawn`。细节见 [`docs/handoff/wifi-station-handoff.md`](docs/handoff/wifi-station-handoff.md)。

## 安全规则（请先读）

1. **只允许 `fastboot boot`**。禁止 `flash` / `erase` / `format` /
   `set_active` / `oem` 写命令；不要碰 GPT / persist / modemst。
2. 知道怎么进 fastboot（Power + Vol Down）和恢复路径。
3. 只对**你自己的研究机**使用。本项目默认机器序列号 `2aa26095`。
4. 仓库不包含 Apple 的任何二进制；XNU 源码由 CI 从公开源构建。

### 已知存储风险

root 镜像写在 userdata 尾部，但 **f2fs 没有被缩小，GPT 也没有改**。
研究机日常还要开 Android，因此 f2fs 写满会覆盖尾部 root。当前没有机制阻止它，
只能开机前重读 HFS+ 卷头签名与 free 块数，发现被覆盖就重新分块写尾部。
详见项目根 `docs/08-dual-boot-plan.md` §2。

## 仓库不包含什么

本仓库是公开的**纯代码、补丁与文档**仓库，不包含任何 Apple、Qualcomm 或小米的二进制文件。
完整跑通需要你自备：

| 文件 | 来源 | 说明 |
|---|---|---|
| **D22AP 设备树** `d22ap.adt` | 你自己的 iPhone X（D22AP）iOS 16.7.16 IPSW | Apple 版权内容，不可再分发 |
| **ADSP 固件** `adsp2.mdt` + `adsp2.bNN` | 你自己的手机 `/vendor/firmware/` | Qualcomm / 小米专有固件 |
| **HFS+ iOS 用户态镜像** | 你自己的 iPhone X IPSW / 设备 | Apple 版权；仓库不提供，也不提供获取渠道 |
| Android NDK / Xcode+KDK / adb | Google / Apple 公开下载 | 工具链，公开可获取 |

来源、提取命令、放置位置与许可说明详见 [`docs/reference/required-assets.md`](docs/reference/required-assets.md)。
**请不要把上述专有文件上传到本仓库或任何公开渠道。**

## 仓库结构

```text
.github/workflows/xnu.yml  GitHub Actions：构建 XNU、marker 门、发布 kernel-latest
xnu/patches/               XNU 的全部移植补丁（当前到 0303）
shim/                      RAM-only 引导 shim（AArch64 裸机 + boot.img v4 打包）
scripts/                   取内核 / 打包 / 启动 / 拉日志 / Wi-Fi 构建
docs/README.md             文档分类说明（先看这个）
docs/handoff/              交接与可复现配方
docs/questions/            待决问题、外部讨论、互相冲突的要求
docs/status/               现状、编年史、音频/GPU/Metal 过程记录
docs/status/BUILD-TREES.md 两条编译线（dev / release）的布局与配方
docs/reference/            触感 ABI、厂商报文、资产与日志机制
docs/traces/               厂商 kprobe / GPR 抓包原始数据
```

## 从零构建与部署

### 0. 你需要

- 一台 bootloader 已解锁的 marble（Redmi Note 12 Turbo，SM7475）。
- macOS（Apple Silicon 或 Intel 均可）+ `adb` / `fastboot` / Python 3。
- 构建 shim 需要 **Android NDK**（`ANDROID_NDK_HOME` 指向 NDK 目录）。
- 构建 ADT 需要 Apple 的 **D22AP 设备树**：放到
  `research/ipsw-x/d22ap.adt`，或设置 `D22AP_ADT`。
- 手机端需要 root 才能抽取 ADSP 固件。
- 一个已写入 userdata 尾部的 HFS+ 用户态镜像。

### 1. 构建 XNU 内核（GitHub Actions）

Fork 本仓库后：

- 仓库 → **Actions** → `xnu` → **Run workflow**
  - `macos_version`: `15`
  - `kernel_config`: `DEVELOPMENT`
  - `machine_config`: `MARBLE`
- 等 30–60 分钟。成功后 release `kernel-latest` 会滚动更新，
  产物 `kernel.development.marble`。

> 一定要用 `fetch_kernel.sh` 处理过的内核：它会校验 sha256，并把
> EL1 不可用的 `CNTP_CTL_EL0` 改成 NOP。直接 boot 原始产物会触发
> `Undefined kernel instruction`。

### 2. 从手机抽取 ADSP 固件

```bash
SERIAL=2aa26095 ./scripts/extract_adsp_fw.sh
# 默认写到 ./adsp-fw/（adsp2.mdt + adsp2.bNN）
```

### 3. 生成 RAM-only 启动镜像

```bash
D22AP_ADT=/path/to/d22ap.adt ADSP_FW_DIR=$PWD/adsp-fw ./scripts/mkimage.sh
# 输出 images/shim-iosroot-adsp.img
```

内部流程：`mkfwblob.py` 打包固件 → `mkpayload.py` 生成 XNU payload →
`shim/build_xnu.sh` 编译 shim 并封成 boot.img v4。

### 4. 启动（不写任何分区）

```bash
SERIAL=2aa26095 ./scripts/boot_ram.sh images/shim-iosroot-adsp.img
```

内核跑完（若 cmdline 带 `marblereboot=1`）会自己复位；手机通常落在 TWRP/recovery。

### 5. 取回日志

```bash
SERIAL=2aa26095 ./scripts/pull_logs.sh run1
# logs/raw/ring-run1.bin + logs/ring-run1.txt
```

原理见 [`docs/reference/marblelog.md`](docs/reference/marblelog.md)。

## 文档入口

| 文档 | 用途 |
|---|---|
| [`docs/status/chronology.md`](docs/status/chronology.md) | 唯一编年史：从 10-21 那句「不可能」到 12-08 |
| [`docs/status/STATUS.md`](docs/status/STATUS.md) | 当前状态、预算、下一道门 |
| [`docs/status/metal/metal-m0-2026-12-08.md`](docs/status/metal/metal-m0-2026-12-08.md) | Metal 插件契约、那堵墙、后端接入与标记对照 |
| [`docs/reference/metal-bridge-ci.md`](docs/reference/metal-bridge-ci.md) | metal2vulkan 后端的 CI 构建（revisions / 日志 / 产物） |
| [`docs/handoff/START-HERE.md`](docs/handoff/START-HERE.md) | 当前验证过的构建与启动配方 |
| [`docs/status/audio/audio-closeout.md`](docs/status/audio/audio-closeout.md) | 音频当前判决与证据索引 |
| [`docs/status/audio/audio-hal-listen.md`](docs/status/audio/audio-hal-listen.md) | 0293→0298 / R1 的合并记录 |
| [`docs/handoff/wifi-foxlinne-port.md`](docs/handoff/wifi-foxlinne-port.md) | 当前 Wi-Fi 移植 |
| [`docs/status/gpu/gpu-status.md`](docs/status/gpu/gpu-status.md) | GPU 当前判决与原始日志索引 |
| [`docs/reference/haptics-abi-2026-10-30.md`](docs/reference/haptics-abi-2026-10-30.md) | 触感 ABI 与当前 gate |
| [`docs/status/audio/smmu-dead-ends.md`](docs/status/audio/smmu-dead-ends.md) | 已证伪的 SMMU 路线 |
| [`docs/reference/required-assets.md`](docs/reference/required-assets.md) | 自备文件与许可 |

## 参与项目

这是一个仍在进行中的研究项目，一个人踩不完所有的坑。欢迎：

- 手里有同款机器的朋友：实机复现、抓日志、读寄存器、验证补丁；
- 做 XNU / IOKit / 驱动移植的同学：提交补丁和代码评审；
- 有 Qualcomm 平台或 PMIC/RPMh/SMMU 经验的人：指出文档里的错误。

开 Issue 请贴：现象、`logs/ring-*.txt`、启动参数、镜像标识 `marbletime`。
发 PR 请改 `xnu/patches/`、脚本或文档，一个 PR 尽量只做一件事；
失败的尝试也请写进 `docs/`，下一个人才不会重走。

Issues and pull requests in English are welcome too.

## 许可与声明

- 本仓库的补丁、shim 与脚本按仓库 LICENSE 发布。
- XNU 源码版权归 Apple，按其开源许可使用；构建过程从公开源拉取。
- Qualcomm/Xiaomi 固件、Apple 用户态镜像不在仓库内，需从你自己的设备提取。
- 仅供研究，不提供任何担保；因使用导致的设备损坏/数据丢失由使用者自负。
