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
