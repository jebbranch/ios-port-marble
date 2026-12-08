# 阶段② 的第一版地图：backboardd 对 AGXAccelerator 的调用序列

来自 boot222–226 的 `MARBLE ABI:` 日志（`0354` 起）。

## 谁、什么时候

- `backboardd` 打开 `AGXAccelerator`（type 1），在它自己的 framebuffer/surface 调用之间；
- `runningboardd` 也会打开 `IOGPU`（type 1），走同样的序列（sel 2 → 0 → 4 → 34）；
- 我们的探针 `marblemetalprobe` 调 `MTLCreateSystemDefaultDevice` 在**这之前**，仍是 nil，
  说明 Metal.framework 自己的路径与 CoreAnimation 的路径是两回事。

## 序列（`0355`–`0358` 逐步放行后观测到）

| selector | 入参 | 出参 | 观测 |
|---|---|---|---|
| 2 | – | 536 B | 每个连接都第一个问 |
| 0 | – | 64 B | 与 `NativeAdrenoAbiDeviceInfo` 同尺寸 |
| 4 | – | 32 B | |
| 33 | 2 scalars | – | 例如 `a=0x4724e400 b=0x4e200`（用户地址 + 长度），连续 5 次 |
| 34 | 2 scalars | – | 例如 `a=0xd8 b=0x2`，boot226 里被调用 84 次 |

`0358`（全接受）后：一轮内 120 次调用（34×84、33×30、4×2、2×2、0×2），
客户端在 33/34 上循环，说明它在**持续提交**，而不是一次性初始化。

## 结论

iOS 16.7 的渲染进程走的是**真正的 Apple AGX accelerator ABI**，
不是参考项目（ios17/ios18）那套"自研插件 + 私有 ABI"。

参考项目的 `NativeAdrenoPublish.cpp` 里那 18 个 selector 是**它自己插件对内核的私有协议**，
与本机 backboardd 问的 0/2/4/33/34 完全对不上——所以那边没有可抄的号码。

要继续推进，只有两条路：
1. 从客户端反推：dump 每个 selector 的 struct 输入/输出内容，配合现有 GPU 提交路径
   （`NativeAdrenoSubmit`）猜语义，逐步实现；
2. 反汇编 backboardd / IOKit 里的 AGX 客户端代码，拿到精确布局（工作量大，但一次到位）。
