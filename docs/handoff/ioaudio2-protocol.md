# IOAudio2Device 协议（从 Apple Wiki 抄下来的权威表）

来源：https://theapplewiki.com/wiki/Dev:IOAudio2Device

## Selector 表

| Selector | 动作 | 输入 | 输出 |
|---:|---|---|---|
| 0 | start | - | - |
| 1 | end | - | - |
| 2 | setControlValue | uint32 controlId, uint32 value | - |
| 3 | acknowledge config change | ? | struct IOAudio2DeviceEvent |
| 4 | setSampleRate | uint64（定点 32.32） | - |
| 5 | setStreamFormat | uint32 streamId, AudioStreamBasicDescription | - |
| 6 | **setStreamActive** | uint32 streamId, uint32 active | - |

**我们实测 mediaserverd 反复调的就是 selector 6** —— 它在激活输出流。

## 内存映射（这是拿到 PCM 的关键）

| Type | 内容 |
|---|---|
| 0 | `struct IOAudio2DeviceStatus`（一页） |
| `0x10000000 + streamId` | 该流的音频缓冲区；大小 = 服务属性 `io buffer frame size` × 采样字节数 |

```c
struct IOAudio2DeviceStatus {
    uint64_t bufferSampleStart;  // 缓冲区起始的样本号
    uint64_t bufferTime;         // 缓冲区起始时间戳（mach_absolute_time）
    uint64_t ???;
};
```

惯例：streamId **1 = 输入（录音）**，**2 = 输出（播放）**。

## 驱动侧行为

- 音频开始后，驱动周期性从输出缓冲区读数据播放
- 读完把数据**清零**（用户态不喂就是静音）
- 一轮走完，`bufferSampleStart += 缓冲区样本数`，`bufferTime = now`
- 输出缓冲区格式通常是 **16-bit PCM 立体声**

## 通知

通过 `IOConnectSetNotificationPort` 注册，事件结构：

```c
struct IOAudio2DeviceNotification { uint32 refCon; uint32 numEvents; IOAudio2DeviceEvent events[]; };
struct IOAudio2DeviceEvent { uint32 id; uint32 type; /* 4cc */ uint32 args; };
```

| type | 时机 |
|---|---|
| `'goin'` | start 之后 |
| `'halt'` | end 之后 |
| `'prop'` | 属性变化 |
| `'cval'` | 控制值变化（controlId, newValue） |
| `'conf'` | 任何配置变化 |

## 我们要做的（按顺序）

1. 实现 selector 6：记录 `streamId/active`，返回成功
2. 实现 selector 0/1：start/end，并发出 `'goin'`/`'halt'` 通知
3. 实现 `clientMemoryForType`：type 0 给一页 status，`0x10000000+2` 给输出缓冲区
4. 加属性 `io buffer frame size`（例如 512）
5. 启动一个周期性读取：从缓冲区取 PCM → 喂给 AudioReach
6. 功放（AW88261）在 stream active 时上电
