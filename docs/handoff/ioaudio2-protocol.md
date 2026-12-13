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

## 2026-12-13：20H392 kernelcache 静态 ABI 交叉核对

用本地 `tools/prelink_info.py` / `tools/prelink_rehydrate.py` 还原
`work/iphone-x-recon/artifacts/kernelcache-20H392.macho` 中的
`com.apple.iokit.IOAudio2Family`，再用 Xcode 自带 ARM64 反汇编器核对
`IOAudio2DeviceUserClient::clientMemoryForType`（映射地址 `0xfffffff0059543fc`）：

- 按 `type >> 28` 分派。高位为 0 的 type 0/1 返回同一个 user-client 状态描述符；
  user-client 初始化在对象偏移 `+0x90` 建立 `0x10000` 字节缓冲区。
- 高位为 1 时，先取低 28 位，再交给设备的输出流映射方法；所以 stream 200 的真实
  请求类型是 `0x100000c8`，不是任意 `>=0x10000000` 的 type。
- 高位为 2/3 走其它映射方法，当前单 Speaker probe 不应把它们误当 PCM 输出缓冲。

这只确认了映射选择和长度契约；状态缓冲区内字段/所有权协议仍未从二进制或实测确认，
不写猜测的 sample cursor。现有 probe 已按此把 type 0/1 改成每个 user client 复用同一
状态描述符，并为 512 帧、S16 双声道（2048 B）预建一个 stream-200 缓冲区；仅允许
`0x100000c8` 映射，停止时只读记录非零样本数、峰值和 hash，不输出 PCM 内容。

**此刻只通过完整本地 XNU 编译，尚未打 IOAudio2 专属镜像/开机；仍没有 mediaserverd
PCM 映射或 AudioReach 输入证据。** 这些改动没有调用 `/dev/marble-speaker`，也没有启用
功放。下一道验证门是新镜像里出现 `type=0x100000c8` 映射及 stop witness；之后才把同一
IOAudio2 缓冲接入 bounded AudioReach feeder，并单独证明 PCM 帧、峰值、ownership 和 DONE。

## 0369 已确认 Speaker 映射

[实机记录](../../verify/ioaudio2-restore-20261213/result.md) 已取代上述待验证状态。
同一 mediaserverd 先映射 65536 B 状态页，再注册通知，随后映射 stream 200。启动后
还出现了一次 32 B 输入的 selector 3。输出 2048 B 的映射成功三次，未见 selector 0/1。
每次停用时缓冲为零。后续工作需分别证明播放时数据、提交边界与后端消费。
