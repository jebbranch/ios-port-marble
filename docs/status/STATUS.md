# 当前状态

> 更新至 2026-12-26。本页只回答「现在在哪、下一步是什么」。
> 按时间的完整记录见 [`chronology.md`](chronology.md)，可复现配方见 [`START-HERE.md`](../handoff/START-HERE.md)，
> 操作守则与踩坑见 [`AGENTS.md`](../../AGENTS.md)。已被取代的旧判决 / 过程文档在 [`docs/archive/`](../archive/README.md)。

## 一句话

**能跑**：SpringBoard / 设置（CPU 软件渲染）、触摸 + 按键、UFS + HFS+ 读写 root、8 核 SMP、
电池、关机、ADSP 控制面与数据面、**音频出声**（参考 MarbleAudio 栈）、Wi-Fi 底层
（扫描 → WPA2 → DHCP → ARP）、**GPU NativeMetal v2 ABI 提交**、**基带 MP_ASSIGN + PAS4 30 段 +
AUTH + MPSS ready + GLINK/QRTR + SERVREG 目录应答**（0416）。

**还卡着**：
- 基带：RMTFS / QMI、DMS / UIM / NAS、SIM、射频、注册、数据面、CommCenter 尚未开始；
  GLINK 有 1 个未知 OPEN channel 未记名（0416）。
- GPU：周期性 SMMU context fault 未修；`0402` 未推 CI 复验。
- Wi-Fi：底层通，UI 契约未补（`en0 caps=0`、type-0 selector 未实现 → 状态栏图标空心）。
- 显示：CPU 软件渲染下黑色撕裂 / 滚动 gap 仍在（0394 视觉判据失败；触控归一化修正见 chronology 0387）。
- 音频：已出声；待办是**双扬声器分别处理**（听筒与扬声器分开）。
- 存储风险：f2fs 未缩小，Android 写满会覆盖 userdata 尾部 root。

## 当前能力

| 子系统 | 状态 | 说明 |
|---|---|---|
| 启动到 SpringBoard / 设置 | ✅ | CPU 软件渲染；0386 起整屏 fit（1125x2436 → 1080x2400）；黑色撕裂 / 滚动 gap 仍在（0394 视觉判据失败） |
| 触摸 / 按键 | ✅ | Goodix GT9916R over SPI；多指与负载体验仍有限制 |
| UFS + HFS+ root | ✅ | root 在 userdata 尾部；风险见下 |
| 8 核 SMP | ✅ | `cpus=8` 编译期常量；发热偏大 |
| 电池 | ✅ 基本实现 | 电流为负 = 充电、为正 = 放电；0392 已证 usb-online 状态变化，UI 反馈未判 |
| 关机 | ✅ | userland 关机会真正断电 |
| USB | 🟡 | 枚举 / 配置 / 版本回复有证据；lockdown / FairPlay 本地服务仍未通 |
| 触感 | 🟡 | 输出侧与按键 / 开机震动已解决；UIKit / CoreHaptics 仍被 `backboardd` 用户态 gate 拦 |
| RTC | 🟡 | 时间来自 `marbletime` 启动参数；PMK8350 RTC 归 ADSP |
| ADSP | ✅ | 控制面与数据面已通（Graph / GLINK / TDM）；音频由 MarbleAudio 参考栈输出 |
| 音频 | ✅ 已出声 | 参考实现整体移植（`marble-audio=3`：AW88263 ×2、`/dev/marble-speaker`、SMMU SID `0x1801`，见 chronology 12-09）；**当前待办：双扬声器分别处理**。旧 AudioReach HAL / IOAudio2 路线已归档 |
| Wi-Fi | 🟡 底层通 / UI 未补 | 0389：扫描 → WPA2 四次握手 → DHCP → ARP 全过；UI：`en0 caps=0`，0385 只做到 type-0 open/close 记录、selector 仍返回 unsupported → 空心图标 |
| GPU / Metal | ✅ 提交通 | NativeMetal v2 ABI 真机跑通（12-21，`LIVE1 calls=7011/7011`）；ABI 已固化为 `0402`（未推、未跑 CI）；周期性 SMMU context fault 未修 |
| 基带 / modem | 🟡 见下节 | 0416：MP_ASSIGN、PAS4 30 段加载、AUTH、SMP2P ready、GLINK、QRTR、SERVREG 通过；RMTFS / QMI 等未开始 |
| 蓝牙 | ⬜ 未开始 | 与 Wi-Fi 共用 QCA6490，固件与传输层未碰 |
| 传感器 / SLPI | 🟡 仅主机协议层 | SSC / QMI codec 主机测试通过；未接入内核、SLPI transport / firmware 或 CoreMotion |

## 基带最新：0416（2026-12-26）

单次 RAM-only 启动通过，证据见 [`verify/sensor-modem-0416/result.md`](../../verify/sensor-modem-0416/result.md)：

- **MP_ASSIGN 成功**：动态低地址交接 `0xa8e10000`，在 `low+0x4000` 写入并逐字节回读参数，
  调用 `0x42000c16 / ARGINFO 0x1117`，把 `0xa8e20000 + 0x280000` 从 HLOS VMID 3 授权给
  HLOS 3 与 MSS_MSA 15（RW）；返回 `x0=0, x1=0, x2=0`，无 busy / continuation。
- 随后 **PAS4 INIT、MEM_SETUP、30 个 MDT 段、AUTH_AND_RESET 全部成功**；
  SMP2P phase 3 item 435 `slave-kernel=0x6`（ready + handover 位在，无 fatal）。
- **GLINK VERSION_ACK / IPCRTR OPEN_ACK / FIFO drain、QRTR node 0 双向 HELLO、
  两条 SERVREG_LOC 目录应答**（`0x42:0xb401`、`0x2b:0x1202`）通过；自动 `PSCI SYSTEM_RESET`
  回 Recovery，HFSX 与 raw/text ring 一致。modem 预算 **16/500**。
- 判读边界：ready scorer 151 采样无 clear-to-set baseline（`fresh_ready=false`），
  只记「直接读到有效 `slave-kernel=0x6`」；GLINK 汇总 1 个 unknown OPEN、channel 名未打印。
- **仍未验证**：RMTFS / QMI（`ALLOC_BUFF` 等）、DMS / UIM / NAS、SIM、射频、注册、数据面、CommCenter。
- **下一步**：离线加有界 channel-name 见证并核对 RMTFS `ALLOC_BUFF` fail-closed 行为，再决定新一轮。

## 下一步（按优先级）

1. **基带（当前主线）**：见上；0417 尚未冻结。
2. **GPU**：`0402` 推送并跑 CI 复验（需用户明确同意 push）；之后处理周期性 SMMU context fault。
3. **Wi-Fi UI 契约**：实现 `IO80211APIUserClient` type-0 的 selector 与 `en0 caps=0`；0385 仅记录 open/close，不能改坏已通的底层路径。
4. **音频**：双扬声器分别处理（扬声器与听筒各自 topology / profile / 安全门，不得共用或乱调增益）。
5. **显示**：黑色撕裂 / 滚动 gap（0394 判据失败；cadence / wake 线索见 chronology 0394）。

## 预算（三个独立计数）

| 项 | 已用 / 上限 |
|---|---|
| Wi-Fi | **96 / 120** |
| GPU | **254 / 300** |
| 基带 modem | **16 / 500** |

12-21 晚三次 GPU play boot 由操作者当场宣布豁免，不计入任何计数。

**纪律**：只允许 `fastboot boot`，禁止 `flash` / `erase` / `format` / `set_active` / `oem` 写命令；
不主动 collapse GPU；一次开机一个会话；每次开机前完成本地验证、判据表先 commit；boot-args ≤ 590 B；
`CNTP_CTL_EL0` 恰好 1 处 NOP。完整守则见 [`AGENTS.md`](../../AGENTS.md)。

## 已知风险：f2fs 与尾部 root 重叠

root 镜像写在 userdata 尾部，但 **f2fs 没有被缩小、GPT 也没有改**：f2fs 仍声明占有整块 224.2 GiB，
Android 写满就会覆盖 root。研究机日常还要开 Android，这是活的风险。
目前只能开机前重读 HFS+ 卷头签名与 free 块数，被覆盖就重新分块写尾部；长期方案（改 f2fs 超级块可用块数，
或自动预检 / 重写流程）都未做。详见项目根 `docs/08-dual-boot-plan.md` §2。

## 文档与证据

| 文档 | 用途 |
|---|---|
| [`chronology.md`](chronology.md) | 唯一编年史（按时间，含每轮结论） |
| [`START-HERE.md`](../handoff/START-HERE.md) | 当前验证过的构建 / 启动 / 验证配方（含 MPSS 专用路径） |
| [`AGENTS.md`](../../AGENTS.md) | 操作守则、踩坑、已验证事实 |
| [`docs/archive/README.md`](../archive/README.md) | 已归档的历史判决与过程文档（音频旧线、GPU 旧线、Wi-Fi 旧交接、旧状态快照） |
| [`wifi-ui-contract-0389.md`](../handoff/wifi-ui-contract-0389.md) | Wi-Fi UI 契约当前交接 |
| `verify/<round>/`、`logs/ring-*.txt` | 每轮判据、构建、预检、ring 与判决证据 |
