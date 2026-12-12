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
