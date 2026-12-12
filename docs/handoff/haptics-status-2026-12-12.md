# 触感现状与下一步（2026-12-12）

## 已有实现（比预期完整）

`iokit/Kernel/arm/hid/MarbleHaptics.cpp`（887 行）已经伪造了 Apple 的 AOP 触感服务：

| 伪造的 IOService | 作用 |
|---|---|
| `AppleSPUHapticsAudioDriver` | `IONameMatch = aop-haptics-audio`，触感音频端点 |
| `AppleSPUHapticsManagerDriver` | AOP 触感管理器 |
| `AppleAOPAudioButtonHapticDevice` | 按钮触感设备 |

日志证实链路已经起来：

```
MARBLE HAPTICS: AppleSPUHapticsAudioDriver registered
MARBLE HAPTICS: AppleSPUHapticsManagerDriver registered
MARBLE HAPTICS: AppleAOPAudioButtonHapticDevice registered
MARBLE HAPTICS: AppleHapticsSupportCallan::start provider=haptics-support-interface
MARBLE HAPTICS: AppleHapticsSupport chain AppleHapticsSupportCallan<-...<-OSObject
```

`AppleHapticsSupportCallan` 是 T8015 的触感实现类，**已经 attach 成功了**。

## 这印证了"触感走音频"

路径是 `CoreHaptics → AOP haptics-audio 端点 → AppleHapticsSupportCallan`，
和我们伪造的服务名一致。所以不需要另造 HAL，只需把这条链末端接上马达。

## 当前缺口

日志里**只有服务注册，没有任何实际触感请求**——说明还没触发过。
下一步是让触感真的发生一次，看请求长什么样：

1. 在 iOS 界面里触发一次触感（键盘点击音效、长按、控制中心开关都行）
2. 读 ring 里的 `MARBLE HAPTICS:` 后续行，看：
   - `externalMethod selector=?` —— 用户态调了哪个方法
   - `setProperties: ...` —— 送了哪些属性（波形/增益/时长）
   - `dumpBuffer` —— 是否有 PCM/波形缓冲区进来
3. 据此把请求翻译成 `g_haptics_try()` 的 SPMI 序列

## 已有可用的硬件出口

`bsd/dev/marble_glink.c`：`g_haptics_try()` 直驱 PM8350B (HAP520)，
44/44 有震感；`marble_vibe_sysctl` 可手动触发；`marble_haptics_kick()` 按键触发。

所以缺的真的只是"最后一跳"：把 AOP 端点的请求 → 马达。
