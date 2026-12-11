# 待外部意见的问题清单 — Metal 驱动接入（iOS 16.7 用户态 / 自研 XNU 内核）

这份文档把当前**卡点、证据、已经排除的猜测**写成可直接复述的问题，方便外部模型给方向。
请按 Q1→Q6 回答；每题都附了"我已经知道的事实"，避免从头解释。

背景一句话：我们在 **Snapdragon（Adreno 725）手机上跑自研 XNU**，挂载 iOS 16.7 的用户态；
GPU 侧已经能把 Adreno 跑起来（内核里有 `MarbleAdreno`，能做寄存器级交互），
现在要让 **Metal** 真正拿到一个 `MTLDevice`。

---

## Q1（最关键）iOS 16.7 的 `MTLCreateSystemDefaultDevice()` 究竟通过什么机制找驱动？

**已知事实（实测，不是推测）**：

1. 我们在内核里 `registerService()` 了 4 个服务（`IOAcceleratorES` / `IOAccelerator` /
   `AGXAccelerator` / `IOGPU`），每个都带 `MetalPluginName=NativeAdrenoMetal`、
   `MetalPluginClassName=NativeAdrenoMetalDevice`。
2. 内核里给**每一条** IORegistry 匹配请求打了日志。整轮开机 69 条请求里，
   **没有任何一条来自 Metal**（`IOServiceMatching` 的请求全部来自我们自己的探针、
   launchd、内核驱动匹配）。
3. 我们的探针调用 `MTLCreateSystemDefaultDevice()` 返回 **nil**，且**没有触发任何匹配请求**。
4. 同一轮里，`CoreAnimation/backboardd` **确实**发现了我们的服务：
   `AGXAccelerator open by backboardd (type 1)`，随后按 Apple AGX ABI 调 selector。

**问题**：
- iOS 16.7 的 Metal 是不查 IORegistry 的吗？它的设备创建路径是什么？
  （`MGGetBoolAnswer`？`IOAccelDeviceCreate`？固定 bundle 路径？`MTLCompilerService` 握手？）
- 如果是"固定 bundle 名"（例如 `/System/Library/Extensions/AGXMetalA11.bundle`），
  我们已经把自研插件装到这个名字下、bundle 可见（`access()` 通过），**仍然 nil**——
  还缺什么条件？（签名/entitlement/principal class 名/`Info.plist` 字段？）
- 有没有可能 Metal 的 AGX 路径要求**服务本身是 `AGXAccelerator` 类**（真正的 metaclass），
  而不是"属性叫 AGXAccelerator"？如果是，除了改类名（会撞名 panic）还有别的办法吗？

---

## Q2 我们的"属性冒充类名"方案是否有已知的坑？

为了不改类名（`IOAcceleratorES` / `AGXAccelerator` 在本内核里已被别名占用，
改名直接 `OSMetaClass` duplicate panic），我们做了这个修改：

```cpp
// IOService::copyExistingServices()：类名枚举零结果时，退化为属性匹配
if (!ctx.result) {
    // IOPropertyMatch { IOClass: <请求的名字> }
    IOService::gMetaClass.applyToInstances(instanceMatch, &actx);
}
```

效果：`IOServiceGetMatchingService("AGXAccelerator")` 现在能返回我们的服务（实机验证）。
**问题**：这种"属性匹配"对**驱动匹配（IOCatalogue personality）**有没有副作用？
我们只在"类名枚举零结果"时触发，是否足够安全？

---

## Q3 backboardd 的 AGX selector 语义（我们只拿到了形状）

实测序列（每个连接都这样）：

| sel | 入参 | 出参 |
|---|---|---|
| 2 | — | 536 B |
| 0 | — | 64 B |
| 4 | — | 32 B |
| 33 | 2 个标量，如 `(0x4724e400, 0x4e200)` | — |
| 34 | 2 个标量，如 `(0xd8, 0x2)` | — |

放行（全部回 success）后，一轮开机里 `sel=33` 30 次、`sel=34` 84 次，客户端在循环提交。

**问题**：
- 这五个 selector 在 Apple 的 `IOAcceleratorES` / AGX ABI 里分别是什么？
  （我的猜测：2 = 加速器信息/共享内存布局，0 = 设备信息，4 = 能力/版本，
  33 = 提交命令缓冲，34 = 某种对象创建/销毁。）
- 536 / 64 / 32 字节的结构，是否有公开布局可参考？
  （Apple 从未公开；`AGXAccelerator` 的 kext 也不在 kernelcache 里）
- `sel=33` 的两个标量更像 **GPU VA + 长度**，还是**用户 VA（需要 copyin）+ 长度**？
  IOKit 的 scalar 方法能传用户指针吗，还是必须走 `IOConnectCallStructMethod` 的
  `structureInput`？如果是后者，为什么这个客户端用 scalar？

---

## Q4 逆向取证的可行路径排序

我们试过、并确认受阻的：

1. **运行时结构体 dump**：客户端**完全不用 struct 输入**（`MARBLE IN:` 一条没有），
   所以无法从真实数据反推布局。
2. **A11 的 Metal 驱动本体**：`/System/Library/Extensions/AGXMetalA11.bundle/ds.g10p`
   已从设备 HFSX 卷完整取出（1,156,640 B），但文件头是 `LPPM`（Apple 私有容器），
   不是 Mach-O。
3. **dyld 共享缓存**：cryptex 里有 `dyld_shared_cache_arm64`（+ .01/.02/.03），
   我们能按 VA 读和反汇编（`dyld20h392/cd.py`），但 `IOAcceleratorES` 在
   IOKit 镜像的本地符号表里**没有任何符号**（该镜像只有 53 条本地符号）。

**问题**：
- `LPPM` 容器是什么？（是否就是 `dyld` 的 "LPPM" = 某种压缩/加密 wrapper？
  有没有已知解包方式？）
- 在没有符号的情况下，从 IOKit 的 `__TEXT` 里定位 `IOAcceleratorES` 客户端，
  有没有比"扫 `IOConnectCallStructMethod` 调用点 + 立即数"更可靠的特征？
  （比如 ObjC 类名字符串、`__objc_classlist`、selector 字符串簇）
- 有没有现成工具能从 iOS 16 的共享缓存**导出单个镜像为 Mach-O**（Linux/macOS 均可）？
  我们只差这一步就能反汇编。

---

## Q5 是否应该换架构路线？

现在有两条互斥的路：

- **路线 A（当前）**：内核实现 Apple AGX accelerator ABI，让 CA 直接驱动我们。
  优点：不依赖 Metal 插件机制；缺点：ABI 未知，工作量巨大（内存管理、提交、fence…）。
- **路线 B**：让 **Metal 加载我们自己的插件**（参考项目在 iOS 17/18 就是这么做的，
  它的 18 个 selector 是插件↔内核的私有协议，与 Apple ABI 无关）。
  优点：ABI 自己定；缺点：16.7 上 Metal 不加载插件（见 Q1，实测 nil）。

**问题**：
- 16.7 上有没有已知的"强制 Metal 加载指定插件"的手段？（例如 `MetalPluginName`
  之外还有别的 property、或 `MTLDevice` 的私有环境变量）
- 如果路线 A 必须做，**最小可用子集**是哪几个 selector？（只要 `MTLCreateSystemDefaultDevice`
  返回非 nil、能创建 command queue 即可，不必真的渲染）
- 有没有第三条路：**自己提供一个假的 `IOGPUDevice`**，让 Metal 走 IOGPU 而不是 AGX？
  （我们发布的 `IOGPU` 名字服务只有 runningboardd 来 open）

---

## Q6 我们的"探针"结论是否有漏洞？

我们用一个开机早期由 `launchd_cache_loader` shim 拉起的可执行文件 `marblemetalprobe`
调 `MTLCreateSystemDefaultDevice()`：

- 在 0s / 20s / 40s 三次尝试（`sleep` 在两次之间），全部 nil；
- 同进程 `access("/System/Library/Extensions/AGXMetalA11.bundle/AGXMetalA11")` 返回 0（存在）；
- 日志显示 `attempt 0` 之后没有 attempt 1/2 —— 我们怀疑该进程在 early boot 结束后被回收，
  但也可能只是 ring 截断。

**问题**：
- 用"早期 shim 拉起的进程"测 Metal 是否可靠？Metal 是否依赖 launchd/`MTLCompilerService`
  已经起来？
- 更可靠的验证方式是什么？（例如写一个 LaunchDaemon、或让 SpringBoard 里已有的进程去建设备）

---

## 附：我们已有的可复用能力

- 设备 HFSX 根可按块读（`hfsread.py`），catalog 已拉成本地稀疏卷；
- 内核日志可按 selector/尺寸/标量打印（`0354`–`0359`）；
- 一条开机 3 分钟、构建 4 分钟，预算是 300 次开机，目前用了 **229**。
