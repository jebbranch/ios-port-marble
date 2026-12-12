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

## 2026-12-12 16:54 实测：参数是"直接按标量传"，不是结构体

打三个槽位的原始值（`logs/ring-slot1.txt`）：

```
MARBLE AUDIO2: setStreamActive stream=0 active=0 p1=0xc8 p2=0x1 p3=0xfffffe301b2f7790
MARBLE AUDIO2: setStreamActive stream=0 active=0 p1=0xc8 p2=0x0 p3=0xfffffe301b237790
```

- **p1 = 0xc8 = 200** → streamId，正好是我们 Speaker 节点声明的 stream ID
- **p2 = 1 / 0** → active（1=激活，0=停止）
- p3 是内核对象指针，本调用不用

⇒ `IOExternalMethod` 派发时把标量**直接放在前两个槽位**，而不是传一个
`IOExternalMethodArguments *`。这也解释了之前的 panic：把 reference 当结构体解引用了。

### 意义

mediaserverd **确实在激活我们的 Speaker 输出流（stream 200）**。
协议走到这里，下一步它就会来映射 `0x10000000 + 200` 的缓冲区并往里写 PCM。

### 教训

遇到 `IOExternalMethod` 的自定义 handler，先打原始槽位值，不要假设是
`IOExternalMethodArguments *`。这个移植里 `_shim_io_connect_method_scalarI_scalarO`
走的正是"标量直传"路径。

## 2026-12-12 17:01 完整启停周期确认，但缓冲区还没被映射

`logs/ring-scal1.txt`：

```
6 × MARBLE AUDIO2: setStreamActive stream=200 active=1
6 × MARBLE AUDIO2: setStreamActive stream=200 active=0
```

**mediaserverd 在我们的 Speaker 流（200）上完成了 6 次完整启停。**
调用前的日志也印证了参数形状：

```
sel=6 sin=2 sout=0   in[0]=0xc8   in[1]=0x1
```

### 还没到的部分

- `map requested type=0` 出现 71 次，**全部是 type 0**（状态页）
- **没有任何 `type=0x100000c8`（流缓冲区）的请求**
- `start` / `end`（selector 0/1）一次都没调

映射请求的顺序显示：Speaker 激活之后，它转去 map **Hawking** 和 **Actuator**
这两个节点的 type 0——也就是它在遍历我们发布的所有节点。

### 下一步要试的

1. **用真正的音乐播放**（不是音量条预览）：预览是短音，可能不走缓冲区
2. 若仍不映射：检查 `output streams` 里是否还缺键（真机那条还有 `controls`、
   `input streams`、`SpeakerCalibrationData` 等）
3. 或者它在等 `start`（selector 0）：我们目前没收到，说明它认为设备还没 ready
