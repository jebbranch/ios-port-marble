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
