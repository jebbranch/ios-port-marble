# 提问：Turnip 的 Darwin 后端（tu_knl_darwin.cc）需要我们内核提供什么？

> 写于 2026-12-09 00:40。附完整证据链，问题在最后一节。所有结论都来自实机 ring 日志，
> 不是推测；推测的地方会明确标注。

---

## 1. 这个项目在做什么（30 秒）

在一台 **Redmi Note 12 Turbo**（骁龙 7+ Gen 2，Adreno 725）上跑 **iPhone X 的 iOS 16.7.16 用户态**：

- 内核：自己编译的 XNU 8796（iOS 16 那一代），`xnu_target=ios`，**RAM-only** 启动（fastboot boot，不写任何分区）；
- 引导：自写裸机 shim + 自建 device tree；
- 用户态：iPhone X 的 HFS+ 根卷，launchd → SpringBoard 能起来，UI 走 CPU 软件渲染；
- 现在在做的：**让 Metal 用上真正的 GPU**。

## 2. 已经打通的（都有实机日志）

| 环节 | 状态 | 证据（ring 行） |
|---|---|---|
| Apple 的 13 个 GPU 闭包 kext 装载并 start | ✅ | `MARBLE KEXT: OK com.apple.iokit.IOGPUFamily validate passed` |
| 内核发布 `IOAcceleratorES` 服务 | ✅ | `MarbleGPU: accelerator service publishes IOClass=IOAcceleratorES` |
| Metal 发现该服务、读到 `MetalPluginName` | ✅ | `MARBLE MATCH: asked <IOProviderClass=IOAcceleratorES>` |
| Metal 自己加载我们的插件 bundle | ✅ | `type 0x4d000001` 出现在探针手工 `-load` 之前 |
| `MTLCreateSystemDefaultDevice` 返回设备 | ✅ | `MTLCreateSystemDefaultDevice -> device name=Marble Adreno 725` |
| `newCommandQueue` | ✅ | `newCommandQueue -> queue (MarbleCommandQueue)` |
| GPU 内核栈（GMU/GX/CP/ZAP）起来 | ✅ | `GMU initialization result=0`、`checkpoint=53/54 status=0` |
| Turnip（`libvulkan_freedreno.dylib`）铺到 bundle 并可 `dlopen` | ✅ | `turnip dlopen -> ok` |

**Turnip 这个构建是 Darwin 版**：`otool -L` 显示它链接 `IOKit`、`CoreGraphics`、`QuartzCore`、`Metal`，
里面还有这些字符串：

```
Found the NativeAdreno kernel client.
NativeAdreno: could not open the kernel client (%d)
NativeAdreno: tu_physical_device_init failed (%d)
IOServiceOpen(%s, 0x%x) failed: 0x%x
IOConnectMapMemory64 failed: 0x%x
NativeAdreno query failed: 0x%x
NativeAdreno contract: device_flags=0x%x params_flags=0x%x cached_coherent=%u
                      clock_status=0x%x/0x%x ticks=%llu/%llu calibrated=%u
NativeAdreno BO cache: ...
```

也就是说：**已经有人（上游/参考项目）给 Turnip 写了 NativeAdreno 后端，走的是 IOKit user client，
不是 `/dev/dri` 也不是 `/dev/kgsl-3d0`。**

## 3. 现在卡在哪（确切的一行）

```
TU: error: ../../.cache/mesa-work/src/freedreno/vulkan/tu_knl_darwin.cc:276:
  IOServiceOpen(IOAcceleratorES, 0x4147) failed: 0xe00002c7 (VK_ERROR_INITIALIZATION_FAILED)
TU: error: NativeAdreno: could not open the kernel client (-3)
```

然后 `vkEnumeratePhysicalDevices` 返回 `ERROR_INITIALIZATION_FAILED`，桥把这句话写进
`/private/var/tmp/marble-bridge.txt`，我们读回来确认了。

**`0x4147` 是 `'A'<<8 | 'G'`，即 "AG"。** 我们内核的 `newUserClient` 现在只放行 `type == 1` 和
`type == 0x08000001`，其余一律 `kIOReturnUnsupported`（= `0xe00002c7`）。所以这一行**不是缺设备节点，
是一个 type 白名单的问题**——放行 `0x4147` 就能过。

放行之后我们面对的就是真正的 ABI：这个 user client 上的一系列 selector。

## 4. 我们的内核侧现状

- 服务类 `NativeAdrenoAccelerator : IOService`，`matchPropertyTable` 应答 `IOClass == "IOAcceleratorES"`；
- 连接类 `NativeAdrenoAcceleratorClient : IOUserClient`，`externalMethod` 目前**只记录不实现**：
  打印 selector、scalar 入参/出参、structure 输入的前 64 字节，然后对所有请求返回
  `kIOReturnSuccess`（structure 输出填 0）；
- 因此我们能看到调用序列，但不知道每个 selector 的语义。

已观察到的调用（来自 Metal 自己那条路径，不是 Turnip）：
`type 0x4d000002 / 0x4d000011 / 0x08000001 / 0x4d000012 / 0x4d000041`。

## 5. 我的疑问

1. **`tu_knl_darwin.cc` 的 ABI 是什么？** 这个文件（mesa freedreno 的 Darwin KNL 后端）在
   `IOServiceOpen(..., 0x4147)` 成功之后，按顺序调用哪些 selector？每个 selector 的
   scalar 入参/出参个数与类型、structure 的布局是什么？
2. **`NativeAdrenoAbiDeviceInfo`**（我们日志里那个 64 字节结构）的字段含义？Turnip 用它拿
   device_flags / params_flags / cached_coherent / clock_status / ticks / calibrated 这几组值
   （见上面 `NativeAdreno contract:` 那条格式串）。
3. **内存**：`IOConnectMapMemory64` 在这个 ABI 里用哪个 memory type 编号、返回的句柄语义是什么？
   BO 的 alloc/mmap/free 是三个独立 selector 还是一个带 opcode 的 selector？
4. **提交**：submit / queue / fence 的 selector 与语义？fence 是时间戳还是 64 位计数器？
5. **这文件在哪能看到？** 是 UniXNU 的分支、ios-sweet 的补丁，还是某个公开仓库？如果有链接，
   我可以直接照着实现，不必逆向。
6. **反过来的建议**：如果我们拿不到源码，是不是更值得在**用户态**放一个垫片（拦截
   `IOServiceOpen`/`IOConnectCallMethod`，把 ABI 翻译成我们已知的内核接口），而不是在核心里
   猜结构体布局？你更倾向哪条？

## 6. 约束（回答问题时的边界条件）

- 没有 Apple 私有头文件、没有私有 ABI 的符号表；只能靠实机观察（ring 日志 + 结构体 hexdump）；
- 内核是我们自己编的 XNU，**可以任意加/改 IOService 与 IOUserClient**；
- 用户态（iOS 16.7.16 的 Metal、以及这个 Turnip dylib）**不能重新编译**，只能被替换/垫片；
- 目标不是跑分，是让 `MTLCreateSystemDefaultDevice` 之后的**真实渲染**走 GPU。
