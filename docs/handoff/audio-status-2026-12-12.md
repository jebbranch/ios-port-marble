# 音频现状：为什么内核侧一直没声音（2026-12-12）

## 架构

```
用户态 HAL ──write──> /dev/marble-audio ──> marble_audio_periods (PCM WR/DONE)
                                              └─> AudioReach (ADSP) ──> 功放 ──> 扬声器
```

| 文件 | 职责 | 状态 |
|---|---|---|
| `marble_audio_bridge.c` | 建 `/dev/marble-audio`，HAL 的写入口 | **需 boot-arg `marblehalbridge=1`**，一直没传 |
| `marble_audio_periods.c` | PCM WR/DONE 协议（GPR，APPS→ADSP） | 已实现 |
| `marble_audio_stream.c` | 有界 HAL→AudioReach feeder | 已实现，但**显式不做功放**（注释：No amplifier/I2C/gain calls，恒定 /32 衰减） |
| `marble_audio.c` | 只读探测（cmddb / SCM probe） | 诊断用，不是发声路径 |
| `marble_adsp.c` | ADSP 固件加载、Q6 启动 | 已跑通（日志确认 25 个分区加载 + Q6 released） |

## 为什么没声音（三层，从下往上）

1. **入口没开**：`marblehalbridge=1` 没传 → `/dev/marble-audio` 不存在 → HAL 无从写起。
   日志证据：`MARBLE HAL` 出现 **0 次**（bridge 里唯一会打印的就是失败分支）。
2. **功放没接**：`marble_audio_stream.c` 明确不做 I2C/gain，而且恒定 /32 衰减。
   即使 PCM 到了 AudioReach，也不会推得动扬声器。
3. **采集与播放是两条路**：bridge 的注释写的是 capture-only，它是给调试看的；
   真正的播放要走 periods/stream 那条。

## 下一步（按顺序）

1. **传 `marblehalbridge=1` 重新打包** → 看 `MARBLE HAL:` / `MARBLE MARK: halbridge` 是否出现，
   以及 HAL 是否开始 write（这一步只验证入口，不改代码）
2. 若 HAL 开始写 → 接功放：移植 mayfly 的 AW88261 上电/增益时序，
   并把 `/32` 衰减改成按 ACF 校准值
3. 若 HAL 不写 → 说明用户态插件没装/没被 coreaudiod 加载，先解决插件

## 与"替换现有方案"的关系

现在的 capture-only bridge 只是**调试通道**，本来就不是发声方案。
把 periods/stream + 功放接起来后的播放路径，才是真正的"应用音频出扬声器"，
它会自然取代现有方案——因为它就是现有方案的下一段。

## 2026-12-12 14:14 实测 `marblehalbridge=1`

镜像：`images/shim-audio1.img`（只改启动参数，内核未变）

```
MARBLE MARK: halbridge v1 node=/dev/marble-audio ring=65536 capture-only   ✅ 节点建立
MARBLE HAL <计数> = 0                                                      ❌ HAL 从未写入
MARBLE AUDIO: HAL staged binary=0 plist=0 bytes=87408/937                   HAL 插件已安装
MARBLE CLIENTS 里 coreaudio 计数 = 0                                        ❌ coreaudiod 没在跑
```

三个事实：
1. `/dev/marble-audio` 建出来了 ✓
2. 安装器把 HAL 插件放下了（binary 87408 字节 + plist 937 字节）✓
3. **`coreaudiod` 完全没有用户客户端** → 它根本没启动，所以没人加载 HAL 插件

## 结论：卡在 coreaudiod 没起来

不是节点问题、不是插件没装，是**音频守护进程本身没跑**。
没有 coreaudiod，HAL 插件就没人加载，`/dev/marble-audio` 永远等不到写入。

下一步要查 coreaudiod 为什么不起：
- 它依赖 IOAudio2/AppleHDA 之类的音频驱动；我们没有任何音频 IOKit 驱动 → 可能直接退出
- 需要一次**进程列表 dump**（当前 dump 只覆盖"有用户客户端的服务"，看不到没连任何东西的进程）

实现：在已有的 registry dump 旁边加一个 `proc` 遍历，打印所有 BSD 进程名，
确认 coreaudiod 是否存在、是否存在又退出。

## 2026-12-12 14:39 进程 dump 两次都没拿到：ring 覆盖 + 早期崩溃

1. **第一次（ring-procs1）**：设备跑了 9 分钟才回 recovery，Wi-Fi 扫描日志
   （`MARBLE WIFI NET: scan result ...`）把 ring 里 60 秒处的 dump 覆盖了，
   `MARBLE CLIENTS` / `MARBLE PROCS` 都是 0。**结论：读 dump 必须开机后 2 分钟内回 recovery。**
2. **第二次（ring-procs2）**：ring 只有 2030 行、停在与 ADSP 加载阶段，并有
   ```
   CRASH dasd[299] sig 6 code 0x0 ... Process[299] crashed: dasd. Too many corpses being created.
   ```
   系统在早期就没走完（SPMI 初始化未完成 → dump 线程根本没启动）。
   同一镜像上两次都是好启动，判断为**偶发**，不是 dump 代码问题。

### 下次注意
- 读 dump 要在开机后 **2 分钟内**回 recovery
- 若 ring 停在 ADSP 加载段 + 有 dasd crash，直接重刷，别当成回归

## 2026-12-12 15:06 【定位完成】coreaudiod 和 hapticd 都没启动

设备内 dump 拿到（按键触发，`logs/ring-key1.txt`）：`MARBLE CLIENTS` 242 条、
`MARBLE PROCS` 452 条。

进程名单里有：`mediaserverd(30)`、`assistantd(31)`、`audioclocksyncd(135)`、
`SpringBoard`、`backboardd` 等等。

**没有 `coreaudiod`，没有 `hapticd`，也没有任何崩溃记录**——它们不是崩溃退出，
而是**从来没有被 launchd 启动**。

### 一个澄清

`MARBLE AUDIO: HAL staged binary=0 plist=0 bytes=87408/937` 里的 `=0` 是**错误码**，
0 表示成功。函数最后返回 `(binary_error == 0 && plist_error == 0) ? 0 : ...`。
所以 **HAL 插件确实已经装好**（87408 字节二进制 + 937 字节 plist）。

### 所以音频和触感是同一个根因

```
HAL 插件已装 → 但没有 coreaudiod 去加载它 → 无音频设备 → 无声
没有 hapticd → 没有任何触感请求 → 无震动
```

这不是"内核没写对"，而是**两个守护进程没起来**。

### 下一步

查 `com.apple.audio.coreaudiod` / `com.apple.hapticd` 的 launchd job 为什么不跑：
- 从 20H392 的根镜像里读它们的 plist（同版本 iOS，我们有 iPhone X 的资产）
- 重点看 `RequireHasEntitlement`、`HardwareDependent`、`KeepAlive`、`MachServices`
- 若是"按需启动"（Mach service 触发），那只要有一个客户端连接就会拉起，
  说明问题在更上层（没有客户端）
- 若是崩溃在 dyld 阶段（无 crash report），需要看 `logd` 的早期日志

## 2026-12-12 15:14 【更正】coreaudiod / hapticd 在真机上也不存在

用户建议直接查真机（同版本 iOS 20H392，iPhone X，root SSH 可读）：
用 `pymobiledevice3 usbmux forward 2222 22` 自建隧道（i4Tools 的通道没开时可用）。

真机实测：

```
launchctl list           → 559 个 job
  com.apple.timesync.audioclocksyncd   ✅ 753
  com.apple.audio.toolbox.reporting    ✅ 767
  coreaudiod                            ❌ 不存在
  hapticd                               ❌ 不存在
/Library/Audio/Plug-Ins/HAL/            ❌ 不存在
/System/Library/Audio/Plug-Ins/         ❌ 不存在
```

**所以"coreaudiod/hapticd 没起来"不是我们的缺陷——iOS 16 上根本没有这两个东西。**
上一轮的根因判断作废。

## iOS 的真实音频/触感架构

- 音频：`mediaserverd` + 内核里的 Apple 音频驱动（IOAudio2 / AppleHDA），
  kext 都在 kernelcache 里，`/System/Library/Extensions` 不存在
- 触感：内核 `AppleHapticsSupport` + AOP，没有独立守护进程

## 因此我们的空档在哪

我们的移植里 **没有 Apple 的音频 IOKit 驱动**（IOAudio2/AppleHDA 那套），
`mediaserverd` 找不到可用的输出设备，所以：
- 不会有音频设备 → 无声
- 既然没有设备，HAL 插件那套思路在 iOS 上也不成立（那是 macOS 的机制）

下一步真正该做的：确认 mediaserverd 通过哪个 IOKit 服务找音频设备
（IOAudio2Device 的 user client），再决定是伪造该服务还是移植驱动。

## 2026-12-12 15:20 真机内核里的音频栈（我们要对齐的目标）

从同版本 kernelcache（20H392）的符号统计：

| 类 | 出现次数 | 作用 |
|---|---|---|
| `AppleSecondaryAudio` | 40 | 次级音频路径 |
| `AppleEmbeddedAudio` | 27 | **嵌入式音频主驱动** |
| `AppleAOPAudio*`（Service/DeviceNode/Provider/Firmware/LPMicInDevice） | 32/25/23/15/29 | AOP 音频（麦克风、低功耗） |
| `AppleARMDMAAudioDevice` / `AppleARMIISAudioDevice` | 30/20 | DMA / I2S 引擎 |
| `AppleCSCodecMikeyBusAudio` | 19 | 苹果自家 MikeyBus 编解码器 |
| `AppleUSBAudio` | 35 | USB 音频 |

结构是：`AppleEmbeddedAudio` 作为主驱动，向上给 mediaserverd 提供设备；
向下接 `AppleARMIISAudioDevice`（I2S）+ 编解码器（MikeyBus）。

## 为什么我们的移植没有音频设备

这些类在我们内核里**是存在的**（同为苹果 kernelcache），但它们靠**设备树节点**匹配：

- `arm-io/i2s*`（I2S 控制器节点）
- 编解码器节点（`codec` / MikeyBus）
- AOP 相关节点

marble 的设备树里**没有这些苹果专有节点**（我们是高通平台，音频走 Q6/AudioReach），
所以这些驱动一个都 match 不上 → mediaserverd 看不到任何输出设备 → 无声。

## 两条路

1. **伪造平台节点/服务**：让 `AppleEmbeddedAudio` 能 attach 到一个虚拟 I2S 引擎，
   我们把它的 PCM 收下来，转给 AudioReach 或直接推功放。
   工作量中等，但能复用苹果整条用户态链路（音量、路由、AudioToolbox 全免费）。
2. **完全自研**：自己做一个 IOAudio2 设备给 mediaserverd 用。工作量大得多。

初步倾向第 1 条：只要给 `AppleEmbeddedAudio` 一个能匹配的 provider，
上层几乎不用改。

## 2026-12-12 15:22 重要：之前的调查已经把这件事做通了 90%

`docs/status/audio/audio-hal-bridge.md`（2026-11-02，2026-11-13 更新）是这条线的完整前史，
其中已复核的关键结论：

1. **`/product/audio` 不是门槛**：ep4 实验补了该节点，mediaserverd 仍然解析不到；
   文档 §8 明确写"已补，ep4 证明不是门槛"。
2. **mediaserverd 是活的**（F1–F4），它缺的是"下面没有任何它认识的音频设备"。
3. **苹果认的那个设备依赖 AOP + MCA + CS35L26，marble 物理上没有**（F7）。
4. 因此路线只能是：**自己造一个 Apple 认识的 IOAudio2 设备**，把 PCM 灌进已经打通的
   AudioReach（F10：DSP 真收到过我们的 PCM）。
5. **"发布一个苹果名字的驱动，iOS 用户态真的会来 open"已被证明过一次**（F11，
   `AppleSPUHaptics*` 被打开过）——不是推测。

也就是说今天我从 kernelcache 推出来的方向（伪造 provider 让 AppleEmbeddedAudio 匹配），
前人已经用实验否掉了"补 DT 就行"这条，**正解是造 IOAudio2 设备**。

## 下一步（明确）

按 F9 的样板（`MarbleHaptics.cpp`：发布服务 + user client + 把每次调用打出来）
写一个最小 IOAudio2Device：先只让它被 mediaserverd open 并打出 selector，
再决定后面怎么把 PCM 接进 AudioReach。
