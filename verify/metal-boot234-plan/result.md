# boot234 结果：协议检查有两道，第二道是私有的 `MTLDeviceSPI`

- 镜像：`images/diag-metal234.img`，`marbletime=1796720681`
- ring：`logs/ring-metal-boot234.txt`（1928 行）
- 预算：**234/300**

## 断言往后推了一格

| 轮次 | 断言行 |
|---|---|
| boot233 | `conformsToProtocol:@protocol(MTLDevice)] at line 834` |
| boot234 | `conformsToProtocol:@protocol(MTLDeviceSPI)] at line 835` |

`MTLAddDevice` 在 834/835 两行连着检查**公开协议**和**私有 SPI 协议**。
`class_addProtocol(MTLDevice)` 把第一道过了，第二道立刻接上——所以这一步不是
"某个 ABI 没实现"，而是 Metal 对"设备对象自述"的完整要求还没满足。

## 顺带被证实的（之前只是推断）

这一轮所有调用 `MTLCreateSystemDefaultDevice` 的进程都走到了我们的插件并崩在同一行：

```
open by backboardd    (type 0x4d000001)  ×6
open by mediaserverd  (type 0x4d000001)  ×12
open by marblemetalprobe (type 0x4d000001) ×1
```

也就是说 **backboardd 的 CoreAnimation 和 mediaserverd 真的在用
`MTLCreateSystemDefaultDevice`**——GPT 在 Q1/Q6 里的判断在实机上成立，不再是推测。
代价是这轮 **SpringBoard 没起来**（日志里 0 次出现），因为 backboardd 在 respawn 循环里。
这符合当前阶段（设备对象还不可用），但要知道：**只要插件返回非 nil 设备，UI 就起不来**，
直到 `MTLAddDevice` 的两道检查都过。

## 修复

1. `class_addProtocol(device, objc_getProtocol("MTLDeviceSPI"))`；
2. 再加一层兜底：覆写 `-conformsToProtocol:`，凡是名字以 `MTLDevice` 开头的协议一律答 YES，
   其余交回父类。这样将来若还有 `MTLDeviceSPI2` 之类，不必再花开机预算去一个个发现。

本机验证（macOS 同源）：

```
MTLDevice    conforms=1
MTLDeviceSPI conforms=1 (proto 0x1e44c06b0)
NSObject     conforms=1 (super 的答案，未被兜底影响)
class_conforms MTLDevice=1 SPI=1
```

`images/diag-metal235.img` 已备好（`marbletime=1796721044`）。
