# boot235 结果：M0 达成 —— `MTLCreateSystemDefaultDevice` 返回我们的设备

- 镜像：`images/diag-metal235.img`，`marbletime=1796721044`
- ring：`logs/ring-metal-boot235.txt`
- 预算：**235/300**

## 决定性证据（ring 原文，探针进程 pid 24）

```
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000001, pid 24)   +load
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000002, pid 24)   类注册
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000011, pid 24)   Metal 调 init
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x8000001, pid 24)    open 0x08000001
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000012, pid 24)    open 成功
marblemetalprobe: MTLCreateSystemDefaultDevice -> device name=Marble Adreno 725
marblemetalprobe: class after Metal's own discovery: NativeAdrenoMetalDevice=0x143d0a1d0 subclass=1 super=_MTLDevice
marblemetalprobe:   registryID=0x100000150 unified=1 maxBufferLength=268435456 apple7=1
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000021, pid 24)   newCommandQueue
marblemetalprobe: newCommandQueue -> nil
```

- **探针进程零崩溃**（`CRASH marblemetalprobe` 计数 0）：拿到设备、问完属性、退出。
- `registryID=0x100000150` 是从 IORegistry 真实取到的 entry id，不是编的。
- 834/835 两行 `conformsToProtocol` 断言**都没再出现**。

这是 iOS 16.7 的 Metal 第一次在这台非 Apple GPU 的机器上返回非 nil 设备。

## M1 的缺口：`newCommandQueue` 返回 nil，backboardd 当场崩

```
MarbleGPU: IOAcceleratorES open by backboardd (type 0x4d000021, pid 60)
CRASH backboardd[60] sig 11 code 0x100000001 far 0x0
```

backboardd 拿到设备后要队列，拿到 nil，随即解引用空指针。所以：
**UI 仍然起不来（SpringBoard 0 次出现）**，因为 CoreAnimation 的第一步就要队列。
这一轮崩的进程：backboardd ×7、contextstored ×5、dasd ×7、siriactionsd ×3、
KonaSynthesizer/MacinTalkAUSP/SiriTTSSynthesizer 各 ×6。

## 顺带确认

`MTLDevice` / `MTLDeviceSPI` 两道协议检查是 `MTLAddDevice` 对"设备自述"的全部要求：
过了之后 Metal 就直接把设备交给调用方，**没有任何 AGX/IOGPU 私有 selector 被调用**
（整轮 ring 里 `MARBLE ABI:` 一条都没有）。也就是说 Apple 的 GPU ABI 到现在还没进场，
我们面对的一直是 Metal.framework 的公开对象契约。

## 本机对下一步的探查（macOS，为 M1 做准备）

```
_MTLCommandQueue       super=_MTLObjectWithLabel size=648
_MTLCommandBuffer      super=_MTLObjectWithLabel size=584
MTLCommandQueue/MTLCommandBuffer 作为类不存在（只是协议）
MTLCommandQueueSPI     macOS 14 上没有这个协议
```

所以 M1 的形状和 M0 一样：动态造 `_MTLCommandQueue` 子类 + `class_addProtocol(MTLCommandQueue)`
+ `conformsToProtocol:` 兜 `MTLCommandQueue*`，`newCommandBuffer` 先返回 nil。
按 boot235 的规律，崩点会立刻下移到 command buffer —— 也就是说**每往下走一层，
UI 仍然起不来**，直到 CA 的整条路径（queue → command buffer → encoder → drawable）
都有可用对象。这正是 Claude 说的"最小目标现实、真渲染是另一个量级"的分界线。
