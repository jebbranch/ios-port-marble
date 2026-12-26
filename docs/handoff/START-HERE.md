# 从这里开始（marble / Redmi Note 12 Turbo，XNU 8796 + iOS 16）

> 当前状态看 [`STATUS.md`](../status/STATUS.md)，编年史看 [`chronology.md`](../status/chronology.md)，
> 操作守则看仓库根 [`AGENTS.md`](../../AGENTS.md)。
> 本文件只保留**当前验证过**的构建、启动与验证配方；旧实验参数不在这里复述（旧记录在 [`docs/archive/`](../archive/README.md)）。

## 1. 目标与边界

把 Redmi Note 12 Turbo（marble / SM7475）跑到 iOS 16.7.16 用户态。
启动方式只有一种：**shim + `fastboot boot`，纯 RAM 运行**。

- 不刷 boot、不改 GPT、不执行 bootloader 分区写操作。XNU 启动后会在 userdata 尾部
  读写已挂载的 HFSX root/ring，f2fs 与尾部 root 的重叠风险见当前状态页；
- 不主动 collapse GPU；
- 一次开机一个会话；
- 每次开机前完成本地验证，判据表先写死再开机；
- 开机预算独立计数（Wi-Fi / GPU / 基带）与每次设备授权以 [`STATUS.md`](../status/STATUS.md) 为准。
- `cpus=8` 是内核常量；serial/GICR/watchdog/UFS root 范围与写权限、
  audio-install/Wi-Fi 诊断参数来自编译期 Marble profile，不通过 cmdline 调节。
  改配置必须重编内核；详情见 [`marble-fixed-profile.md`](../reference/marble-fixed-profile.md)。

## 2. 你需要

- 一台 bootloader 已解锁的 marble（Redmi Note 12 Turbo，SM7475）；
- macOS + `adb` / `fastboot` / Python 3；
- Android NDK（设置 `ANDROID_NDK_HOME`）；
- Apple 的 D22AP 设备树：`research/ipsw-x/d22ap.adt`，或设置 `D22AP_ADT`；
- 手机 root，用于抽取 ADSP 固件；
- 已写入 userdata 尾部的 HFS+ iOS 用户态镜像；
- 自备文件的来源与许可见 [`required-assets.md`](../reference/required-assets.md)。

## 3. 构建与启动

```bash
export D22AP_ADT=$HOME/Desktop/marble-ios/work/xnu/research/ipsw-x/d22ap.adt
export ADSP_FW_DIR=$HOME/Desktop/marble-ios/work/adsp-fw
cd $HOME/Desktop/marble-ios/work/xnu-gh

# 1. 取 CI 产物，校验 sha256，并把 CNTP_CTL_EL0 改成 NOP
GH_REPO=<你的用户名>/ios-port-marble ./scripts/fetch_kernel.sh

# 2. 从手机抽 ADSP 固件
SERIAL=2aa26095 ./scripts/extract_adsp_fw.sh

# 3. 生成 RAM-only 启动镜像
D22AP_ADT=$D22AP_ADT ADSP_FW_DIR=$ADSP_FW_DIR ./scripts/mkimage.sh

# 4. RAM-only 装载镜像；内核运行会写 userdata 尾部 HFSX root/ring
SERIAL=2aa26095 ./scripts/boot_ram.sh images/shim-iosroot-adsp.img

# 5. 取回本轮 ring 日志
SERIAL=2aa26095 ./scripts/pull_logs.sh run1
```

### 交互轮 / 日志轮

```bash
# 停在 iOS 里等人操作
KEEPALIVE=1 bash scripts/mkimage.sh marblehap=1
SERIAL=2aa26095 bash scripts/boot_interactive.sh images/shim-iosroot-adsp.img

# 自动复位并自动拉日志
bash scripts/mkimage.sh <args...>
SERIAL=2aa26095 bash scripts/boot_one.sh images/<img> <label>
```

### MPSS 基带专用路径

MPSS 不走这里的通用 `scripts/mkimage.sh` / `boot_one.sh` 流程。0415 起有独立、固定的
firmware blob、0405 ADT、MPSS-specific cmdline、CNTP patch 和 shim low-PA handoff。
通用镜像脚本默认装 ADSP，`boot_one.sh` 的判读偏向音频；二者都没有 modem ring 身份、
HFSX、raw/text 一致性和 PAS/GLINK/QRTR 判决链。

- 已提交的重放补丁：`xnu/patches/0408` 至 `0416`；完整 0408–0416 回放在
  `verify/sensor-modem-0416/replay.txt`，各轮增量回放在各自 `verify/sensor-modem-04xx/`。
- 本地 XNU build tree 在 `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/modem-0407-local`，
  由 `verify/sensor-modem-0407/build_local.sh` 生成内核，后续轮次 `rebuild.sh` 复用它。
- 逐轮镜像由各自轮次目录的 `rebuild.sh` 打包。**0416 是最近一次实机候选并通过了
  MP_ASSIGN**（见 `verify/sensor-modem-0416/result.md`）；0417 尚未冻结。
- 0415 已实测 MPSS 两条服务为 `0x42:0xb401` 和 `0x2b:0x1202`；0416 已完成 MP_ASSIGN
  并复用同一 PAS4/GLINK/QRTR/SERVREG 链路。仍未出现 DMS/UIM/NAS；未完成 RMTFS、SIM、
  射频、注册、数据面或 `CommCenter`。
- 设备前后检查使用 `tools/audio_hang_preflight.py` 的只读模式，日志用
  `scripts/pull_logs.sh` 抽取；之后还必须比对唯一 `marbletime`、raw ring 和解码文本，
  运行 `tools/check_modem_lifecycle_ring.py` 和 protocol summary。pull 脚本自身不验证这些条件。

### GPU / NativeMetal

`0402` 已把 NativeMetal v2 ABI 固化为编号补丁（尚未推送、未跑 CI）；当前公共 CI
内核仍是旧 stub。该 ABI 在 0396 集成内核上的真机证据见
`verify/full-native-0396-20261221/` 与 `verify/gpu-native-abi-0402/`；周期性 SMMU
context fault 未修。需要 GPU 时先读 [`STATUS.md`](../status/STATUS.md) 与上述证据，
不要复用旧 `metal/` 时代配方（已归档到 [`docs/archive/`](../archive/README.md)）。

## 4. 当前验证过的能力

| 能力 | 状态 | 说明 |
|---|---|---|
| 启动到 SpringBoard / 设置 | ✅ | CPU 软件渲染；0386 起整屏 fit（1125x2436 → 1080x2400）；黑色撕裂仍在（0394 判据失败） |
| 触摸 / 按键 | ✅ | Goodix GT9916R over SPI；多指与负载体验仍有限制 |
| UFS / HFS+ root | ✅ | root 在 userdata 尾部；f2fs 重叠风险见 [`STATUS.md`](../status/STATUS.md) 的「已知风险」 |
| 8 核 SMP | ✅ | 编译期 `cpus=8`；发热偏大 |
| 电池 | ✅ 基本实现 | 本机电流为负 = 充电、为正 = 放电；0392 证数据源变化，UI 反馈未判 |
| 关机 | ✅ | userland 关机会真正断电 |
| ADSP 控制面 / 数据面 | ✅ | `GRAPH_OPEN/PREPARE/START` 等已通；音频经 MarbleAudio 参考栈输出 |
| 音频 | ✅ 已出声 | 参考 MarbleAudio 栈（AW88263 ×2、`/dev/marble-speaker`）；**待办：双扬声器分别处理**（不得乱调增益） |
| Wi-Fi 底层 / UI | 🟡 | 0389 扫描→WPA2→DHCP→ARP 全过；UI 契约未补（`en0 caps=0`、type-0 selector 未实现 → 空心图标），见 [`wifi-ui-contract-0389.md`](../handoff/wifi-ui-contract-0389.md) |
| GPU / Metal | ✅ 提交通 | NativeMetal v2 ABI（`0402` 已固化、未推 CI）；周期性 SMMU fault 未修 |
| 基带 / modem | 🟡 | 0416 已过 MP_ASSIGN、PAS4 30 段、AUTH、SMP2P ready、GLINK/QRTR、SERVREG；RMTFS/QMI、DMS/UIM/NAS 等未开始 |

## 5. 音频（参考 MarbleAudio 栈，已出声）

现行路线：保留既有 `marble_glink.c` 传输层，叠加 FoXLinne 的 MarbleAudio 板级层与
AudioReach 协议栈；HAL 走 `/dev/marble-speaker`（32 字节头 + 48 kHz 立体声复制成两对
PCM32 / 96 kHz 采样保持），固定 -15 dB 余量，SMMU SID `0x1801` / IOVA `0x30000000`。
完整机制、boot345–357 逐轮结论与复现命令见 [`chronology.md`](../status/chronology.md)
「2026-12-09（晚）Audio：参考实现整体移植，真机出声」。

**约束**：

- 不得乱调增益（会烧扬声器或听筒）；不要用旧 `marblevol`、正增益或听筒 profile 互套。
- 扬声器与听筒必须各自 topology / profile / 安全门；**当前待办：双扬声器分别处理**。
- 旧 AudioReach HAL / IOAudio2 / `MarbleAudioProbe` 路线及配方属于历史，已归档到
  [`docs/archive/audio/`](../archive/audio/audio-closeout.md) 与
  [`docs/archive/status-log.md`](../archive/status-log.md)，不是当前指令。

## 6. Wi-Fi 当前入口

当前判决以 [`STATUS.md`](../status/STATUS.md) 为准：**0389 底层 Wi-Fi 已通过关联、DHCP、ARP**；
0385 确认 type-0 `IO80211APIUserClient` 可以打开并记录 open/close，但 selector 仍被拒绝且
`en0 caps=0`，所以空心图标问题尚未修复。契约范围与下一步见
[`wifi-ui-contract-0389.md`](../handoff/wifi-ui-contract-0389.md)。

**约束**：没有端点 marker 不进 DMA；没有 owner 授权不放 BME；不照抄参考机 bank/slot；
不得修改/破坏已通的底层关联、SMMU 路由、WPA、DHCP、ARP 路径。旧 Wi-Fi 构建配方与
0303 / boot77–78 候选交接已归档到 [`docs/archive/`](../archive/README.md)
（`wifi-ci-handoff.md`、`wifi-station-handoff.md`、`wifi-foxlinne-port.md`）。

## 7. 开机前验证

```bash
# CNTP_CTL 必须恰好 NOP 1 处
# boot-args ≤ 590 字节，超长 mkimage.sh 直接失败
LC_ALL=C grep -ac "marblebufs=30" images/<img>
LC_ALL=C grep -ac "<本补丁的 marker 字面量>" images/<img>
LC_ALL=C grep -ac "marbletime=<本轮值>" images/<img>

# 拉完 ring 先对身份
grep -m1 -o "marbletime=[0-9]*" logs/ring-<label>.txt
```

两类假信号：

- 裸 grep 到 flag 名不等于它在 cmdline 里（可能命中 `PE_parse_boot_argn` 的常量串）；
- `%#x` 打印 0 时输出是 `0` 不是 `0x0`，数故障值要用 `=[0-9a-fx]*`。

## 8. 文档索引

| 文档 | 用途 |
|---|---|
| [`STATUS.md`](../status/STATUS.md) | 当前状态、预算、下一道门 |
| [`chronology.md`](../status/chronology.md) | 唯一编年史 |
| [`docs/archive/README.md`](../archive/README.md) | 已归档的历史判决与过程文档索引 |
| [`wifi-ui-contract-0389.md`](../handoff/wifi-ui-contract-0389.md) | Wi-Fi UI 契约当前交接 |
| [`marble-fixed-profile.md`](../reference/marble-fixed-profile.md) | 编译期固定启动 profile |
| [`haptics-abi-2026-10-30.md`](../reference/haptics-abi-2026-10-30.md) | 触感 ABI 与 gate |
| [`marblelog.md`](../reference/marblelog.md) | ring 日志布局与提取 |
| [`required-assets.md`](../reference/required-assets.md) | 自备文件与许可 |
| [`AGENTS.md`](../../AGENTS.md) | 操作守则、踩坑、已验证事实 |
