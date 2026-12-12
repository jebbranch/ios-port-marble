# 造一个 Apple 认识的 IOAudio2 设备（方案与前置条件）

日期：2026-12-12

## 已确认的事实

| 项 | 结论 | 怎么确认的 |
|---|---|---|
| `IOAudio2Device` 在不在我们内核里 | **在**，45 个符号 | `nm out/kernel.key1 \| grep -c IOAudio2Device` |
| `AppleAOPAudioController` | **在**，23 个符号 | 同上 |
| `IOAudioEngine` | 0 个符号（命名不同或未编入） | 同上 |
| 能不能重名定义 | **不能**，符号会冲突 | 上一条 |
| 有没有 `IOAudio2Device.h` | **KDK 里没有**，只有 `IOAudio2Family.kext` 二进制 | `find kdk -iname "IOAudio2*"` |

## 因此的做法

1. 从**苹果开源的 IOAudioFamily**（opensource.apple.com / GitHub 镜像）取
   `IOAudio2Device.h` / `IOAudioEngine.h`，放进我们的 include 路径（不要改 KDK）。
2. 写子类 `MarbleAudio2Device : public IOAudio2Device`，只做三件事：
   - `start()` 里不调苹果的重初始化，只 `registerService()` 并打日志
   - 建立**一个**输出 engine（`MarbleAudio2Engine`）声明为 speaker，格式 48k/S16/2ch
   - 记录 mediaserverd 的每一次 user client 调用（照 `MarbleHaptics.cpp` 的样板）
3. 验证目标（按顺序，每步一个 commit）：
   - a) 服务被 publish，ring 里出现 `MARBLE AUDIO2: published`
   - b) mediaserverd 来 open（`MARBLE AUDIO2: open pid=..`）
   - c) 拿到 selector 序列（这才是真正的接口清单）
   - d) 收到第一个 PCM buffer
4. 拿到 PCM 之后再决定后端：接进已有的 AudioReach（`marble_audio_periods.c` 那条
   WR/DONE 协议），或者直接推功放。

## 风险

- 苹果的 `IOAudio2Device::start()` 可能会强依赖平台 provider（AOP/MCA），
  所以子类里要**绕开**它的默认 start，自己控制生命周期。
- `IOAudio2Engine` 的生命周期和 mediaserverd 的查询时序耦合，先只做"能 open"，
  不要一上来就要求出声。

## 不要重走

- ❌ 补 DT `/product/audio`：ep4 已证明不是门槛（`docs/status/audio/audio-hal-bridge.md` §8）
- ❌ 找 coreaudiod / HAL 插件目录：iOS 上不存在（同版本真机已核）
- ❌ 等 AppleEmbeddedAudio 自己 match：它依赖 AOP+MCA+CS35L26，marble 没有（F7）

## 2026-12-12 15:23 头文件核查结果（改变第 1 步的做法）

macOS SDK 里有 `IOKit/audio/` 目录，但内容只有 **v1 API**：

```
IOAudioDevice.h  IOAudioEngine.h  IOAudioControl.h  IOAudioDefines.h  IOAudioDebug.h
```

**没有 `IOAudio2Device.h`。** 而我们内核里：`IOAudio2Device` 有 45 个符号，
`IOAudioEngine`（v1）**0 个**。也就是说：

- v1 的头文件有，但对应的类不在我们内核里 → 用不上
- 我们需要的 `IOAudio2Device` 头文件不存在于 SDK，kext 本体闭源

⇒ 第 1 步从"下载开源头文件"改成"**从 kernelcache 符号重建最小接口声明**"。

## 细化后的步骤（每步一个 commit，失败也提交）

### 第 1 步：重建 IOAudio2Device 的最小接口
- `nm out/kernel.key1 | grep IOAudio2Device` 拿到全部符号（构造/析构/vtable/start/stop/newUserClient）
- 只声明我们子类需要覆写的那几个（`start`、`stop`、`newUserClient`、构造析构）
- 落成 `iokit/Kernel/arm/hid/MarbleIOAudio2Min.h`，**明确标注这是按符号重建的，不是苹果原头**
- 验证：能编译通过一个空子类（`class X : public IOAudio2Device {}`）并链接

### 第 2 步：写 MarbleAudio2Device
- `start()` 不调用苹果的重初始化，自己 `registerService()`
- 打 `MARBLE AUDIO2: published`
- 验证：编译通过 + 镜像里 `strings` 能查到该 marker（门禁检查，不开机）

### 第 3 步：开机验证能被 mediaserverd 看到
- 判据：ring 出现 `MARBLE AUDIO2: published`，且 **mediaserverd 的 open 计数 > 0**
- 若没有 open：查它等的到底是 `IOAudio2Device` 类匹配还是某个属性匹配（前史文档 §5 的
  `IOServiceFirstPublish` 记录显示它按类名等）

### 第 4 步：拿 selector 序列
- user client 里把每次 `externalMethod(selector)` 打出来
- 判据：ring 里有连续的 selector 列表 → 这就是 mediaserverd 的接口清单

### 第 5 步：建 speaker 输出 engine
- 48 kHz / S16 / 2ch，声明为 speaker
- 判据：mediaserverd 开始要 buffer（出现 IO 请求）

### 第 6 步：接 AudioReach
- 把拿到的 PCM 喂进 `marble_audio_periods.c`（已通的 WR/DONE 协议）
- 判据：DSP 侧收到非静音数据

### 第 7 步：功放
- 移植 AW88261 上电/增益时序（mayfly 参考）
- 判据：用户听到声音

## 风险与止损

- 第 1 步是逆行重建，**可能发现 IOAudio2Device 的构造需要苹果私有参数**，那时要改走
  "在 IOAudio2Device 的子类里完全接管 start"或者退回"自研非苹果栈"。
- 每个步骤都以"ring 里有对应证据"为止损点，拿不到证据就停下来改方案，不硬往下推。

## 2026-12-12 15:26 【推翻自己】假 IOAudio2 设备早就写好了

`iokit/Kernel/arm/hid/MarbleAudioProbe.cpp`（758 行，已在 `iokit/conf/files.arm64`
编译列表里）已经包含整套：

| 类 | 作用 |
|---|---|
| `MarbleAudioUCBase : IOUserClient` | 基类，逐次打印调用 |
| `AppleAOPAudioUserClient` | AOP 音频 user client |
| `AppleAOPAudioController : IOService` | **mediaserverd 等的那个服务** |
| `IOAudio2DeviceUserClient` | IOAudio2 的 user client |
| `MarbleAudioDevice : IOService` | 带 `marbleDeviceUID()` 的设备基类 |
| `IOAudio2Device : MarbleAudioDevice` | 同名设备类，UID = "Speaker" |

之前 `nm` 看到的那 45 个 `IOAudio2Device` 符号**就是我们自己的**，不是苹果的。

### 开关

```c
marbleaudioprobe=1        // 或 marbleexp 的 bit 1 (0x2)
```

没开时日志打 `MARBLE AUDIO: disabled`——我们之前每轮都是这个状态。

### 所以计划要改

不用写新代码，先**把开关打开**跑一轮，看这套假栈能不能被 mediaserverd 认。
原计划的第 1、2 步（重建头文件、写子类）**作废**。

## 2026-12-12 15:27 用户补充：这条路以前开过，次数很多，都没出声

用户明确：`marbleaudioprobe` 这条之前试过很多遍，**扬声器已经驱动成功、但听不到声音**。
说明假 IOAudio2 栈 + 功放驱动都不是没做过，缺的是"最后一段能听见"。

对照 `docs/status/audio/audio-hallisten-0298-2026-11-15.md` 的收尾状态：

- HAL → `/dev/marble-audio` 的非静音入流**已证明**（2026-11-13）
- DSP 侧确实收到过我们的 PCM（F10）
- AW88266 功放状态机离线验证 44 项通过
- **但"第 74 枪"（真机听感）没跑**：当时预算是 73/120，且要求完整构建与镜像冻结后才允许

所以严格说，"停下来"的原因是**判定条件没跑完**，不是"技术上证明不行"。

### 新的可查点

`marble_audio_stream.c` 第 3 行注释写着“Constant /32 attenuation”，
如果这个衰减真的生效，等效约 **-30 dB**——足够让正常音量听不见。
值得先确认它到底是"实际衰减"还是"静音判定阈值(peak < 32)"：
代码里 `stream_peak(...) < 32u` 是后者，没找到真正的除 32。

⇒ 下一步先读代码确认这一点，若不是实际衰减，再回到"第 74 枪"的判据。

## 2026-12-12 15:30 【找到真实根因】功放从来没收到 TDM 位时钟

翻 `docs/status/audio/audio-hal-listen.md`，第 72 枪的判决写得很清楚：

```
HAL 非静音输入 3072 帧 / 701 非静音 / 峰值 17372        ✅
两颗 AW88266 ID 0x2032、安全值 0xf543 正确                ✅
第一颗清 PWDN 后 SYSST=0 → PLLS=0、CLKS=0                ❌
安全门拒绝 pre-play，attempted/sent/done = 0/0/0
```

原文结论：**"当前图 START 成功仍没有让 AW88266 看到 TDM bit clock"**。

没有位时钟 → 功放 DAC 不工作 → 送多少数据都是静音。
**这解释了为什么内核发 1 kHz 测试音也听不见。**

### 正解已经找到，而且已经修好

厂商真实播放路径需要一个 PRM 硬件时钟请求：

```
clock=0x204, rate=12288000, attr=4, root=0
必须在图 OPEN 前 request，STOP/CLOSE 后成对 release
request 失败时不得启功放、不得发 PCM
```

| 轮次 | 内容 | 结果 |
|---|---|---|
| 第 72 枪 | 定位"功放没时钟" | 判决成立（无声） |
| 第 73 枪 0297 | 补 PRM 时钟生命周期 | **回包解析失配** |
| 0298 | 修解析，离线 44 项/ASan/UBSan/-Werror 全过 | 等真机验证 |
| **第 74 枪** | 跑 0298 镜像 | **没跑**（预算 73/120，冻结前禁止） |

### 代码现状

0298 的实现在树里：`marble_glink.c` 的 `g_prm_vote_clock_ex`、
opcode `0x0100100f`、clock id `0x204` 都在。

⇒ 重打一个 `marblelisten=1` 的镜像即可跑第 74 枪，
判据见 `audio-hallisten-0298-2026-11-15.md` 末尾那 6 条。

## 2026-12-12 15:37 第 74 枪：**没有执行**

镜像 `images/shim-listen74.img`（`marblelisten=1` + `marblehalbridge=1`，
boot-args 已核实含 `marblelisten=1`，共 496 字节，未超限）。设备 15:32 启动。

日志 `logs/ring-listen74.txt`：

```
MARBLE MARK 总数 = 5
MARBLE MARK: ampguard v1 pass=1 skip=1 init=0 profiles=0 rstA=0 rstB=0
MARBLE MARK: halbridge v1 node=/dev/marble-audio
```

- `tdmcfg` / `listen v1` / `PRM 0x204` 相关 marker **一条都没有**
  → 音频图那一段根本没跑
- `ampguard ... init=0 profiles=0` → **功放没有初始化**，profile 没加载

所以这一轮"没声音"的原因是**功放压根没被配起来**，与第 72 枪（功放配置成功但没时钟）
不是同一个状态，第 74 枪的判据**未被检验**。

## 下一步

先解决 `init=0 profiles=0`：查 `marble_i2c.c` 里 `se15_aw_init()` 为什么没成功
（`pass=1` 说明只探测了 1 次，`skip=1` 说明 bit-bang 被跳过）。
这很可能是启动参数组合差异（这一版没带 `marbleamp*` 相关参数），不是代码回归。

## 2026-12-12 15:39 用户听到声音，但日志证明不是我们那套

用户在设置里拉铃声音量条时听到了声音。但这一轮的日志显示：

```
MARBLE AUDPROBE: IOAudio2Device start uid=Speaker
MARBLE AUDPROBE: gate flag=0 exp=0        ← 门是关的，服务未注册
MARBLE HAL（桥写入）= 0
MARBLE I2C: geni amp = 0                  ← 功放一次没碰
AW88 = 0
```

`AUDPROBE` 那 7 条是 `start()` 里的**无条件日志**（代码注释写明 "Unconditional,
ahead of the gate"），紧随其后的 `gate flag=0` 说明 `registerService()` 没执行。

⇒ **没有任何已记录路径能产生声音**。最可能是功放上电瞬态/爆音，或与音频栈无关的提示音。

### 单变量验证

只开 `marbleaudioprobe=1` 重打一版，再拉一次音量条：
- 有声音 + `registered` + `IOAudio2DeviceUserClient <- pid N, mediaserverd` ⇒ 我们这套通了
- 只有 `registered` 没有 open ⇒ 设备发布了但 mediaserverd 不认

## 2026-12-12 15:41 门打开后的实测：设备注册成功，但 mediaserverd 一次都没来 open

镜像 `images/shim-probe2.img`（`marbleaudioprobe=1`），日志 `logs/ring-probe2.txt`：

```
MARBLE AUDPROBE: gate flag=1 exp=0
MARBLE AUDPROBE: aop keys published bit2=0 cpf=0 isps=0 MISSING
MARBLE AUDPROBE: AppleAOPAudioController registered
MARBLE AUDPROBE: IOAudio2Device registered uid=Speaker
MARBLE AUDPROBE: AppleEmbeddedAudioDevice registered uid=Codec
MARBLE AUDPROBE: AppleActuatorSecondaryAudio registered uid=Actuator
```

`MARBLE CLIENTS` 共 242 条（dump 正常执行），其中匹配
`IOAudio2|AOP|Actuator|Embedded` 的条目数 = **0**。

⇒ **服务都发布成功了，但 mediaserverd 从来没打开过任何一个。**

同一轮：拉铃声音量条**没有声音**（门开与不开都一样）。

### 结论

"发布一个苹果名字的服务，iOS 就会来用"这件事在音频上**不成立**（与触感那次不同）。
mediaserverd 不认我们的设备，原因候选：

1. **时序**：它在启动早期按 `IOServiceFirstPublish` 等过一轮，我们的注册发生在窗口之后
2. **属性缺失**：`aop keys ... MISSING` 说明它要的 AOP 属性键没齐
3. 它在别处已经判定"没有音频硬件"，之后不再扫描

下一步应先把 1 排除：让这些服务在 mediaserverd 之前就 publish（目前挂在 SPMI 初始化之后，
可能太晚），或者在 publish 时补上 MISSING 的那几个 AOP 键。

## 2026-12-12 15:44 更正：mediaserverd 以前确实 open 过我们的设备

`iokit/KernelConfigTables.cpp` 的注释写着：

> A working iPhone X has eleven IOAudio2Device nodes and mediaserverd holds eight
> IOAudio2DeviceUserClient instances, while **three boots of this probe published
> one node and got one open** — so 8-vs-1 was a statement about how many nodes
> existed, not about the client's intent.

⇒ "发布 1 个节点 → 拿到 1 次 open" 是**已实测过的事实**。
所以 15:41 那轮 0 次 open，最可能是**按键 dump 的时机太早**（mediaserverd 还没起来），
不是设备不被认。

另外确认：这些服务挂在 `IOResources` 下（`KernelConfigTables.cpp` 的匹配表），
启动在内核第 108 行——**时序不是问题**（比用户态早得多），假设 1 排除。

### 重跑条件

同一个镜像，开机后**等 90 秒**再按音量键触发 dump，然后回 recovery 读。

## 2026-12-12 15:52 【重大】mediaserverd 确实打开了我们的 IOAudio2Device

上一轮 0 次 open 是**我自己的 dump 截断**（`found >= 120` 就 break）。把上限提到 400 后
（`images/shim-cap1.img`，`logs/ring-cap1.txt`，342 条客户端）：

```
MARBLE CLIENTS: IOAudio2DeviceUserClient <- pid 30, mediaserverd   （多条）
MARBLE CLIENTS: AppleSPUHapticsAudioUC <- pid 59, backboardd
MARBLE CLIENTS: AppleAOPButtonHapticsServiceUserClient <- pid 59, backboardd
```

⇒ **iOS 的音频栈接受我们的假设备**，mediaserverd（pid 30）持有多个
`IOAudio2DeviceUserClient` 实例。

### 顺带更正触感

`AppleSPUHapticsAudioUC` / `AppleAOPButtonHapticsServiceUserClient` 由 **backboardd(59)**
打开——所以触感的服务**是被使用的**。今天早上"从没被打开"的结论同样是 dump 截断造成的假象。

### 当前状态

- open ✓
- `externalMethod` 计数仍为 **0** → 客户端只是持有连接，还没有发起调用
  （因为设备没有 engine/stream，没有可播放的通道）

下一步：给 `IOAudio2Device` 造一个 engine/stream，让它开始发 IO 请求，
那时 `externalMethod` 才会出现 selector 序列。

## 2026-12-12 16:00 【突破】补上 output streams 后，mediaserverd 开始调用我们的设备

镜像 `images/shim-str1.img`。改动：给 Speaker 节点补上真机同款属性
（`output streams` 里 LPCM 48k/16bit/2ch，stream ID 200，`sample rate` 定点 48k，
`output latency` 40，`device name` CS35L26）。数值照抄 `ioservice.txt:13094`。

结果（`logs/ring-str1.txt`）：

```
MARBLE AUDPROBE: streams published on Speaker      ✅ 属性生效
legacy method 调用数 = 36   （此前一直是 0）        ✅ 客户端开始说话
全部是 method[6]，来自 pid 30 (mediaserverd)
legacy trap = 0
```

### 意义

**这是整条 iOS 音频链第一次真正向我们的设备发起请求。** 之前的 open 只是建立连接，
现在是它按 IOAudio2 协议在问东西。

### 下一步

`method[6]` 是它要的第一样东西。我们目前对所有 selector 返回 NULL，所以它重试了 36 次。
要实现 selector 6 并返回合法数据，再看它是否推进到下一个 selector。
方法：先返回 kIOReturnSuccess + 清零的输出缓冲，观察它是否前进（协议探路法）。

## 2026-12-12 17:05 回到 ampguard 主线：listen 路径 panic 在 g_drain

镜像 `images/shim-listen75.img`（`marblelisten=1 marblehalstream=1 marbletdmvendor=7`）。
日志 `logs/ring-panic2.txt` 最后一行：

```
MARBLE MARK: halstream guard v2 pass=0 s1ap=0
```

然后 panic。符号化（对 `out/kernel.scal1`）：

```
pc 0xfffffe00075ef88c -> _g_drain +0x124
lr 0xfffffe00075eab54 -> _g_client_pump +0x100
```

**崩在 glink 音频泵自己的代码里，不是今天新写的 IOAudio2 代码。**

### 判断

`halstream guard v2 pass=0` 说明 glink 侧的前置条件没满足，
但 `g_client_pump` 仍然进了 `g_drain()`；`g_drain` 里循环调用 `g_rx_one()`，
在通道没就绪时大概率解引用了空指针。

### 下一步（安全修复）

1. 在 `g_client_pump` 入口检查 guard 结果，`pass=0` 时直接返回，不进 drain
2. 或让 `g_rx_one()` 在 `g_rx_*` 为空时返回 -1 而不是解引用
3. 修完再看 `tdmclk v2 request rc=` 是否出现——那才是第 74 枪要验的 PRM 时钟

### 注意

今天上午那次 listen74（漏了 `marblehalstream=1`）没有 panic，只是音频图没跑；
补上该参数后音频图真的跑起来，才暴露出这个 drain 崩溃。**这是前进，不是退步。**

## 2026-12-12 17:13 【主线突破】守卫通过，音频图跑起来，两颗功放初始化成功

镜像 `images/shim-listen77.img`，boot-args 补齐了 `g_hal_guards()` 的**全部条件**：

```
marblehalbridge=1 marblepcm=1 marbledescsep=1 marbles1=1 marbleiova=1 marbleshmhi=1
marbletdmvendor=7 marbles1ap=3   (+ marblelisten=1)
```

日志 `logs/ring-listen77.txt`：

```
MARBLE MARK: listen v1 awcfg-sent=1                              ← 音频图第一次真正跑
MARBLE MARK: ampguard v1 pass=2 skip=1 init=1 profiles=2 rstA=1 rstB=1
```

`init=1 profiles=2` = **两颗 AW88266 都加载了 profile**，`rstA=1 rstB=1` = 复位已释放。
这是 11 月 8 日收尾以来第一次在真机上把功放真正配起来。

### 关键教训（写进 guard 的语义）

`g_hal_guards()` 有三组条件：
- `zero[]`：`marblebatt marblei2c marbleamp marblegpu marbleexp ...` 必须 **0**
- `one[]`：`marblehalbridge marblepcm marbledescsep marbles1 marbleiova marbleshmhi` 必须 **1**
- 附加：`marbletdmvendor=7`、`marbles1ap=3`、`marbleshmflag=4`、`marbleshmflag size 0/0x5000`

之前每轮 `pass=0` 都是因为 `one[]` 里那六个没给。**`marblehalstream` 不是这组里的**。

### 还没到的

- `MARBLE MARK: tdmclk v2 request rc=` **没出现** → 0298 的 PRM 时钟请求这条路径没被执行
- 没有 panic（这次日志完整）

下一步：查 `g_prm_vote_clock_ex()` 的调用条件（0298 说它必须在图 OPEN 前请求），
确认它为什么没被走到。
