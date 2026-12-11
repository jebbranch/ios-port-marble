# HakiOS 触感实现（cotunjr/hakios-xnu-kernel, mayfly-port）

来源：`drivers/haptic/hakios.haptic.c`（AW86927，POCO X5 Pro）
顺带：`drivers/camera/hakios.torch.c`（手电筒，未取）

## 它的做法：不是 UIKit 触感，是"音频驱动振动"

- 内核侧：**BSD 字符设备** `/dev/hakios-haptic`（`cdevsw_add` + `devfs_make_node`，0666），
  **没有 ioctl/sysctl**，只有 `write()`
- 用户态：AudioServerPlugIn（`userland/src/audio_plugin.c`）把 PCM 写进来
- 驱动对 PCM 求峰值，用状态机 `IDLE → TAP → LOOP → REST` 映射成波形播放：
  - 短促点击（≥8ms 且 <60ms）→ 波形 1 单次
  - 持续（>60ms）→ 波形 11 循环，上限 1000ms，之后休息 1000ms
  - 增益按峰值线性映射（0x50~0x80），每 20ms 跟随一次
- 启动参数分级：`haptic=1` 只读、`2` 释放复位、`3` 配置+载波、`4` 播一次、`5` 实时服务
- 每次寄存器写都读回校验，失败即复位芯片放弃

## 对我们的意义

**这不是 iOS 原生触感**（UIKit/CoreHaptics 不会产生音频），所以它解决的是"声音带动马达"。
真正要让系统触感生效，还是要让 iOS 的触感栈找到我们的驱动。

但它给了三个可复用的东西：
1. 字符设备 + 用户态插件的整体结构（`/dev/xxx` + AudioServerPlugIn）
2. 波形/增益的状态机写法（TAP/LOOP/REST、峰值跟随、超时保护）
3. "每次写读回校验、失败复位"的健壮性模式

## 我们的现状（对照）

`bsd/dev/marble_glink.c`：
- `g_haptics_try()` 直驱 PM8350B (HAP520)，44/44 有震感
- `marble_vibe_sysctl` 用户态可触发
- `marble_haptics_kick()` 按键触发

缺的是"IOS 触感栈 → 我们驱动"的那一跳。下一步要查 iOS 侧到底找什么服务
（`IOHIDEventService`？`AppleHaptics`？），而不是照抄 HakiOS 的音频方案。
