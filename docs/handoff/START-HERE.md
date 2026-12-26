# 从这里开始（marble / Redmi Note 12 Turbo，XNU 8796 + iOS 16）

> 当前状态看 [`STATUS.md`](../status/STATUS.md)，编年史看 [`chronology.md`](../status/chronology.md)，
> 操作守则看仓库根 [`AGENTS.md`](../../AGENTS.md)。
> 本文件只保留**当前验证过**的构建、启动与验证配方；旧实验参数不在这里复述。

## 1. 目标与边界

把 Redmi Note 12 Turbo（marble / SM7475）跑到 iOS 16.7.16 用户态。
启动方式只有一种：**shim + `fastboot boot`，纯 RAM 运行**。

- 不刷 boot、不改 GPT、不执行 bootloader 分区写操作。XNU 启动后会在 userdata 尾部
  读写已挂载的 HFSX root/ring，f2fs 与尾部 root 的重叠风险见当前状态页；
- 不主动 collapse GPU；
- 一次开机一个会话；
- 每次开机前完成本地验证，判据表先写死再开机。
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

MPSS 不走这里的通用 `scripts/mkimage.sh` / `boot_one.sh` 流程。0415 有独立、固定
的 firmware blob、0405 ADT、MPSS-specific cmdline、CNTP patch 和 shim low-PA handoff。
通用镜像脚本默认装 ADSP，`boot_one.sh` 的判读偏向音频；二者都没有 modem ring 身份、
HFSX、raw/text 一致性和 PAS/GLINK/QRTR 判决链。

- 已提交的重放补丁：`xnu/patches/0408` 至 `0416`；0413–0415 的逐轮增量回放在
  `verify/sensor-modem-0415/replay.txt`，完整 0408–0416 回放在
  `verify/sensor-modem-0416/replay.txt`。
- 本地 XNU build tree 在 `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/modem-0407-local`，
  由 `verify/sensor-modem-0407/build_local.sh` 生成内核，0415 和 0416 的 `rebuild.sh` 复用它。
- 逐轮镜像由各自轮次目录的 `rebuild.sh` 打包。0416 是最近一次实机候选并通过了
  MP_ASSIGN。`tools/build_modem_low_shim.sh` 校验动态 low-PA handoff。
- 0415 前置测试、判据和结果在 `verify/sensor-modem-0415/`。0416 的 host suite、ABI、
  build、replay、静态前检和冻结判据在 `verify/sensor-modem-0416/`。
- 0416 已实际通过 MP_ASSIGN `0x42000c16`、PAS4 30 段与 AUTH，设备返回 Recovery，
  启动预算为 16/500。新一轮仍须完整本地门和用户确认。详情见 `verify/sensor-modem-0416/result.md`。
- 设备前后检查使用 `tools/audio_hang_preflight.py` 的只读模式，日志用
  `scripts/pull_logs.sh` 抽取；之后还必须比对唯一 `marbletime`、raw ring 和解码文本，
  运行 `tools/check_modem_ready_ring.py` 和 protocol summary。pull 脚本自身不验证这些条件。
- 0415 已实测 MPSS 两条服务分别是 `0x42:0xb401` 和 `0x2b:0x1202`。仍未出现
  DMS/UIM/NAS；未完成 RMTFS、SIM、射频、注册、数据面或 `CommCenter`。
- 0416 已成功给 HLOS 与 MSS_MSA 共享动态 `0x280000` 区域。未知 GLINK OPEN 的 channel
  名称尚未记录；下一步先做有界诊断和 RMTFS ALLOC_BUFF fail-closed 主机验证。尚未接通
  RMTFS 服务或 QMI 数据，也未触碰 NV/modemst/persist/fsg 分区。

## 4. 当前验证过的能力

| 能力 | 状态 | 说明 |
|---|---|---|
| 启动到 SpringBoard / 设置 | ✅ | CPU 软件渲染，无 GPU 驱动 |
| 触摸 / 按键 | ✅ | Goodix GT9916R over SPI；多指与负载体验仍有限制 |
| UFS / HFS+ root | ✅ | root 在 userdata 尾部；f2fs 重叠风险见 [`STATUS.md`](../status/STATUS.md) 的「已知风险」小节 |
| 8 核 SMP | ✅ | `gicrstride=0x40000`；发热偏大 |
| 电池 | ✅ | 本机电流为负 = 充电、为正 = 放电 |
| 关机 | ✅ | userland 关机会真正断电 |
| ADSP 控制面 / 数据面 | ✅ | `GRAPH_OPEN/PREPARE/START`、`DATA_BUFFER done status=0` |
| Wi-Fi 底层 / UI | 🚧 | 0389 的关联、DHCP、ARP 通过；0385 确认 type-0 open 可用但 selector/caps 尚未实现。0386 fit 缩放启用但触控转换错误；0387 已修正并通过静态门，待单次 Recovery 测试 |
| 音频出声 | ⏸ 未证 | 音频暂停在 73/120；0298 只完成离线验证 |

## 5. 音频数据面参考配置（当前暂停，不要自动重开）

> 音频已暂停。下面只保留数据面已知-good 的参数形状，**不是下一轮启动指令**。
> 重新开启前必须重新构建完整内核与镜像，并通过所有本地门。

```bash
D22AP_ADT=$D22AP_ADT CPUS=8 GPU_PROBE_LEVEL=0 \
  ./scripts/mkimage.sh marblebufs=30 \
  marblepcm=1 marbles1=1 marbleiova=1 \
  marbles1va=0x1FFE8000 marblenolpass=1 marbleshmhi=1 marbleshmflag=4 \
  marbles1ap=3 marbleampfirst=1
```

数据面成立必须同时看到：

```text
MARBLE MARK: s1ap leaf=0x7c1
MARBLE GLINK: graph_start rsp … status=0
MARBLE I2C: geni amp 0x34 r=0 id=0x2032 …
MARBLE GLINK: data_buffer: dst=0x40bd done status=0
```

注意：

- `marbleshmhi=1` 把 SHM_MAP 地址高字当 **stream index** 发，不是地址位；
- `marbleshmflag=4` 不是 offset 模式：`property_flag = 1 << (mem_pool_id-1)`，pool=3 得 4；
- `marbleampfirst=1` 把 PA 配置挪到开图之前；
- `marbleampverify=1` 的 GENI 读回有已知两层坏（pad mux 被 bit-bang 切走、芯片 NACK），不要重复踩。

## 6. Wi-Fi 当前入口

当前判决以 [`docs/status/STATUS.md`](../status/STATUS.md) 为准：0389 的底层 Wi-Fi
已通过关联、DHCP、ARP；0385 确认 type-0 `IO80211APIUserClient` 可以打开，但
selector 仍拒绝且 `en0 caps=0`，所以空心图标问题尚未修复。0386 证明逻辑画布 fit
marker 生效，但触控公式错误且本轮无法测试。0387 只修触控归一化，候选、静态报告、
冻结判据和 Recovery 预检见 [`verify/wifi-ui-0387-20261220`](../../verify/wifi-ui-0387-20261220/)。

```bash
# 1. 首次构建时预置 Wi-Fi 依赖与固件；已有锁定依赖则不重复拉取
for s in linux freebsd supplicant prepare; do
  python3 tools/prepare_wifi_dependencies.py "$s"
done
python3 tools/fetch_wifi_firmware.py

# 2. 受控本地构建：普通内核 + 全新输出目录 → <new-output-dir>/kernel.wifi
WIFI_CLANG=/abs/.../clang WIFI_LLVM_BIN=/abs/.../bin \
  bash scripts/build_wifi_dxb.sh /abs/path/to/plain-kernel /abs/path/to/new-output-dir
```

0299 已完成只读 handoff；0301 冻结镜像未启动，只作历史对照。第 75 轮曾启动旧 0303 镜像，
确认 QCA6490/PCIe 端点且无 panic，但 MSI 预检以 `ENOTSUP` 在 SMMU/DMA 前退出。
修正后的最新 raw kernel 已本地完成链接：
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-08/kernel.wifi`。
它是 31,352,280-byte arm64 Mach-O，**不是启动镜像**。基于副本重新定位 CNTP 并打包的本地候选为
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-candidate-20261202/wifi-0303-msi-20261202.img`
（65,122,304 bytes；SHA-256 `50a4f0b319b3ef9b0fccf45d552d889e613351b4d1178b10b158ee4d18dfadc1`；
`marbletime=1796182798`；boot-args 434 B）。第 76 轮已用该候选一次，panic 与镜像参数
`unentitled_ios_simulator=1` 拼错相符；XNU tunable 是 `unentitled_ios_sim_launch=1`。该候选不可复用。
已用 `tools/build_wifi_msi_image.py` 重新打包 boot77：
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-boot77-candidate-20261202-final/wifi-0303-msi-boot77.img`
（65,122,304 bytes，SHA-256 `c27ca14a258b84aa87a6bace41d2ba1b4afdc8bf5053b0d31a7bebc4f3a47854`，
`marbletime=1796193033`）。静态门核实正确 key 恰好一次、错拼不存在；10 个 kernel segments 和 Android/shim/payload 关系通过。
boot77 判据已冻结在 `verify/wifi-msi-boot77-plan/criteria.md`；随后完成设备前置核验，并按用户授权仅启动一次。
设备已回 recovery，新 ring 身份匹配、total=106288、seq=52；launchd 和 SpringBoard/backboardd 已运行，
但 Wi-Fi 仍以 `errno=45 milestone=5` 退出，无 `msi-cap` 或 SMMU/DMA witness。原始 BAR `0x60400004`
与冻结字面值不同，掩码地址匹配；本轮按原判据记失败。预算 **77/120**；不复用该候选或自动重试。
完整判决见 [`boot77 result`](../../verify/wifi-msi-boot77-plan/result.md)。公共 CI 只出普通内核。带固件的构建、产物定义与分发边界见
[`wifi-ci-handoff.md`](wifi-ci-handoff.md)，移植与诊断判据见
[`wifi-foxlinne-port.md`](wifi-foxlinne-port.md)。
`kernel.wifi` 是原始 Mach-O。先对其副本做 CNTP 补丁，再显式以 `KERNEL` 指向该
副本打包；不要走 §3 的普通 Release 内核下载步骤。本候选已通过 payload 重建、镜像 body、
93 个累计 marker、Wi-Fi 符号、MSI/runtime 字串、109 对象 bundle、adapter 字节一致性及
相关 host/replay 测试。真实 MSI vector 分配、SMMU/DMA 与固件传输仍未验证；开机前仍须为新一轮
冻结并提交独立判据表，不能复用第 75 轮判据。
**没有端点 marker 不进 DMA；没有 owner 授权不放 BME；不能照抄参考机 bank/slot。**

boot77 后的新本地诊断候选已完成完整链接与封装：
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-caps-boot78-candidate-20261202/wifi-0303-msi-boot78.img`，
SHA-256 `79517abdd6e99804e8f411a6f30ffa2c087dea7fae508b0357f7d3ae8211ddad`，`marbletime=1796204471`。
它仅增加 capability 拒绝日志，不放宽 64-bit/MSI、SMMU/DMA 门；尚未启动，预算仍 **77/120**。
构建复现与验证见 [`local result`](../../verify/wifi-caps-local-20261202/result.md)，下一轮见
[`boot78 criteria`](../../verify/wifi-caps-boot78-plan/criteria.md)，须新一轮前置核验与明确启动授权。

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
| [`audio-closeout.md`](../status/audio/audio-closeout.md) | 音频当前判决与证据索引 |
| [`audio-hal-listen.md`](../status/audio/audio-hal-listen.md) | 0293→0298 / R1 合并记录 |
| [`audio-hal-bridge.md`](../status/audio/audio-hal-bridge.md) | iOS 音频架构与 ABI |
| [`wifi-foxlinne-port.md`](wifi-foxlinne-port.md) | 当前 Wi-Fi 移植 |
| [`gpu-status.md`](../status/gpu/gpu-status.md) | GPU 当前判决 |
| [`haptics-abi-2026-10-30.md`](../reference/haptics-abi-2026-10-30.md) | 触感 ABI 与 gate |
| [`smmu-dead-ends.md`](../status/audio/smmu-dead-ends.md) | 已证伪的 SMMU 路线 |
| [`marblelog.md`](../reference/marblelog.md) | ring 日志布局与提取 |
| [`required-assets.md`](../reference/required-assets.md) | 自备文件与许可 |
