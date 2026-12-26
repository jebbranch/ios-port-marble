# marble XNU —— iOS 16 内核跑在 Redmi Note 12 Turbo 上

把 Apple 开源的 **XNU 8796.141.3**（iOS 16 同期内核）和 **iPhone X 的 iOS 16.7.16 用户态**
跑到 **Redmi Note 12 Turbo（marble / SM7475 / Snapdragon 7+ Gen 2）**上。
启动方式是 **shim + `fastboot boot`，纯 RAM 运行**：不刷 boot、不写 userdata、不改 GPT。
测试结束内核自己复位，手机回到 TWRP/Android。

> 研究项目，仅供学习与实验。不分发 Apple 固件/用户态镜像；
> 不要把这套东西当作日常可用的手机系统。

**音频已出声（2026-12-09 起）：** 参考实现整体移植（AudioReach 板级层 + 两颗 AW88263 +
`/dev/marble-speaker`）在 boot345–357 打通；当前待办是**双扬声器分别处理**（听筒与扬声器
分开）。旧 HAL / IOAudio2 线的「暂停 73/120、无声」判决已归档到
[`docs/archive/audio/`](docs/archive/audio/audio-closeout.md)。

**Wi-Fi 已打通（2026-12-05，第 106 次开机）：开放网络与 WPA2-PSK 都能连上真实热点，拿到 DHCP 地址并挂到 `en0`。**

**GPU 执行了第一条 Metal 命令（2026-12-09）：Metal 的 `MTLBlitCommandEncoder` 填充
走完 metal2vulkan → Turnip → NativeAdreno ABI → 内核 `NativeAdrenoSubmit` → Adreno 725 的 CP，
读回值与提交值一致（`MARBLE SUBMIT: buffers=1 bytes=1148`）。**

**GPU 在 NativeMetal v2 ABI 上真机跑通（2026-12-21）**：0396 集成内核 +
Metal v2 payload 下，`native Metal initialization result=0`，
`MARBLE GPU LIVE1 calls=7011/7011 sub=1731/1731`，`QUERY` 17 / `DEVINFO` 16 /
`ABI: #n method=` 48 / `NMV2` 24 / `SUBMIT` 8。该 ABI 原本只在集成工作树里，现已固化为
补丁 `0402`（未推）；CI 内核仍是旧 stub，需要先复验。周期性 SMMU context fault 仍在。

蓝牙未做。
预算分三个独立计数：Wi-Fi **96/120**、GPU **254/300**、modem **16/500**；
12-21 晚三次 GPU play boot 由用户当场宣布豁免，不计入。本页最后更新 2026-12-26。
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
| 音频（HAL / TDM / 功放） | ✅ 已出声（参考 MarbleAudio 栈）。当前待办：双扬声器分别处理（听筒/扬声器分开）；旧 HAL / IOAudio2 判决已归档 [`docs/archive/audio/`](docs/archive/audio/audio-closeout.md) |
| Wi-Fi | 🟡 底层通：扫描 → WPA2 四次握手 → DHCP → ARP 全过（`10.212.125.48` / `192.168.179.48`）。**UI 契约未补**：`en0 caps=0`、`IO80211Interface uc type 0 refused`，状态栏图标仍是空心 |
| 蓝牙 | ⬜ 未开始（与 Wi-Fi 共用 QCA6490，固件/传输层未碰） |
| GPU（Adreno 725 / gen7 GMU） | ✅ **NativeMetal v2 ABI 真机跑通（2026-12-21）**，`LIVE1 calls=7011/7011`；前提是 0396 集成内核，CI 内核当日仍是旧 stub（`calls=0/0`）。该 ABI 已固化为补丁 `0402`（未推、未跑 CI）。周期性 SMMU context fault 未修 |
| 基带 / modem | 🟡 0416 已通过 MP_ASSIGN（动态 `0xa8e20000 + 0x280000` 授权 HLOS 3 + MSS_MSA 15 RW）、PAS4 30 段加载、AUTH、MPSS ready/handover、GLINK/QRTR HELLO 与两次 SERVREG 应答；RMTFS/QMI、DMS/UIM/NAS、SIM、射频、注册与数据面未开始；预算 **16/500**（见 [`STATUS.md`](docs/status/STATUS.md)） |

Wi-Fi 这条路的关键结论（换三次开机才拿到，写在这里省下一次）：iOS 16 的 `launchd` **不读** `/System/Library/LaunchDaemons`，任务表来自签名缓存；替换 `/usr/libexec/launchd_cache_loader` 会被**按签名身份**校验（用 `-i com.apple.launchd_cache_loader` 重签才过）；boot task 里**不能先 fork**，否则 loader 拿不到 launchd 端口（`abort: launchd port not valid`），要用 `posix_spawn`。细节见历史交接 [`docs/archive/wifi-station-handoff.md`](docs/archive/wifi-station-handoff.md)。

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
xnu/patches/               XNU 的全部移植补丁（当前到 0416）
shim/                      RAM-only 引导 shim（AArch64 裸机 + boot.img v4 打包）
scripts/                   取内核 / 打包 / 启动 / 拉日志 / Wi-Fi 构建
docs/README.md             文档分类说明（先看这个）
docs/handoff/              交接与可复现配方
docs/questions/            待决问题、外部讨论、互相冲突的要求
docs/status/               当前状态（STATUS.md）与唯一编年史（chronology.md）
docs/archive/              已归档的历史判决、过程记录与旧交接（含 BUILD-TREES）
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
| [`docs/status/chronology.md`](docs/status/chronology.md) | 唯一编年史：从 10-21 那句「不可能」到 0416（2026-12-26） |
| [`docs/status/STATUS.md`](docs/status/STATUS.md) | 当前状态、预算、下一道门（先看这个） |
| [`docs/archive/README.md`](docs/archive/README.md) | 已归档的历史判决与过程文档索引 |
| [`docs/archive/metal/metal-m0-2026-12-08.md`](docs/archive/metal/metal-m0-2026-12-08.md) | 历史：Metal 插件契约、那堵墙、后端接入与标记对照 |
| [`docs/reference/metal-bridge-ci.md`](docs/reference/metal-bridge-ci.md) | metal2vulkan 后端的 CI 构建（revisions / 日志 / 产物） |
| [`docs/handoff/START-HERE.md`](docs/handoff/START-HERE.md) | 当前验证过的构建与启动配方 |
| [`docs/archive/audio/audio-closeout.md`](docs/archive/audio/audio-closeout.md) | 历史：旧音频线（HAL/AudioReach，暂停 73/120）判决与证据索引 |
| [`docs/archive/audio/audio-hal-listen.md`](docs/archive/audio/audio-hal-listen.md) | 历史：0293→0298 / R1 的合并记录 |
| [`docs/archive/wifi-foxlinne-port.md`](docs/archive/wifi-foxlinne-port.md) | 历史：Wi-Fi 第一阶段移植 |
| [`docs/archive/gpu/gpu-status.md`](docs/archive/gpu/gpu-status.md) | 历史：GPU GMU/m2v 时代判决与日志索引 |
| [`docs/reference/haptics-abi-2026-10-30.md`](docs/reference/haptics-abi-2026-10-30.md) | 触感 ABI 与当前 gate |
| [`docs/archive/audio/smmu-dead-ends.md`](docs/archive/audio/smmu-dead-ends.md) | 历史：已证伪的 SMMU 路线 |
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
