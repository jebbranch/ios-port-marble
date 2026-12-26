# Metal 设备发现路径 — 静态分析结论（2026-12-08）

> 本文用**本地 20H392 共享缓存**（`/Volumes/SydneyUpdate20H392.D22D221SystemCryptex`，
> 已在本地、含 .01–.42 子缓存）做纯静态取证，回答了 `questions-2026-12-08.md` 的 Q1，
> 并纠正了 `handoff-metal-2026-12-08.md` §3 的一个关键结论。

## 0. 一句话结论

**iOS 16.7 的 Metal 一定会查 IORegistry**，入口字符串就是 `IOAcceleratorES`。
"Metal 全程没查过 IORegistry" 这一说法**不成立**——它是我们 probe 进程里
`MTLCreateSystemDefaultDevice()` 返回 nil 后，从日志里反向推断出的错误结论。
真实情况更可能是：**`IOMasterPort` 在 probe 进程里失败**，Metal 在发任何 matching
请求之前就退出了（`"%s: IOMasterPort failed %x"` 错误路径），所以日志里自然看不到
Metal 的 match 请求。

## 1. 决定性证据（本地反汇编，非推测）

### 1.1 字符串簇（Metal.framework `__cstring`，VA 0x181b772f0 起）

```
0x181b77337  MetalPluginName
0x181b77347  /System/Library/Extensions
0x181b77362  .bundle
0x181b7736a  MetalPluginClassName
0x181b7737f  %s: IOMasterPort failed %x
0x181b7739a  MTLRegisterDevices
0x181b773ad  IOAcceleratorES
0x181b773bd  %s: IOServiceGetMatchingServices failed %x
```

- 这**正是** GPT 引用的 `nothing-sm7635-devs/ios-asteroids` `GPU_PHASE0_DISCOVERY.md`
  描述的那条链，在我们的本地缓存里逐字节得到证实。
- `MetalPluginName` / `MetalPluginClassName` / `/System/Library/Extensions` / `.bundle`
  四个字符串在 Metal 里**连续相邻**，说明插件加载逻辑就在 `_MTLRegisterDevices` 里。

### 1.2 `_MTLRegisterDevices` 反汇编（0x181b144c8–0x181b145b4）

调用顺序（`bl` 目标已按 IOKit 语义逐一对应）：

```
IOMasterPort(mach_task_self, &masterPort)          ; 0x186d85e80
  → 失败: "%s: IOMasterPort failed %x"  (MTLRegisterDevices)
IOServiceMatching("IOAcceleratorES")               ; 0x186d85eec（先 adrp/add 0x181b773ad）
IOServiceGetMatchingServices(masterPort, dict, &it); 0x186d85ee0
  → 失败: "%s: IOServiceGetMatchingServices failed %x"
loop:
  IOIteratorNext(it)                               ; 0x186d85e74
  IORegistryEntryCreateCFProperty(...)             ; 0x186d86720
  ... 读 MetalPluginName → 拼 /System/Library/Extensions/<name>.bundle
  ... 读 MetalPluginClassName → bundle classNamed:
  ... 检查 isSubclassOfClass _MTLDevice → initWithAcceleratorPort:
  IOObjectRelease(...)                             ; 0x186d85eb0
```

要点：

1. **第一个调用是 `IOMasterPort`，不是 matching**。probe 里 `nil` 且无 match 日志，
   最符合的解释是 `IOMasterPort` 返回非零，Metal 走 `0x181b1450c` 的 `b 0x181b14548`
   错误出口，**根本没走到 `IOServiceGetMatchingServices`**。
2. 匹配 key 就是 `IOAcceleratorES`（唯一一处引用 `IOAcceleratorES` 字面量的代码点
   0x181b14514 就在本函数内）。
3. GPT 关于 `AGXMetalA11.bundle` 的 `NSPrincipalClass = AGXPrincipalDevice` 不是
   `_MTLDevice` 子类、会打印 "not supported" 的说法，与这里
   `isSubclassOfClass:` 检查一致——所以**把我们自己的插件改叫 `AGXMetalA11.bundle`
   不是正确路径**（主类不对）。

### 1.3 `AGXMetalA11` 在共享缓存里，不在磁盘 bundle

```
0x209dee000  /System/Library/Extensions/AGXMetalA11.bundle/AGXMetalA11   (filetype=6 dylib)
```

- 真正的 AGX 驱动**作为镜像被打进 dyld_shared_cache**，不是 HFSX 上那个散落的
  `ds.g10p`（LPPM 容器）。Claude 的推断命中。
- 我们在 `/System/Library/Extensions/AGXMetalA11.bundle` 放的那份自研插件，
  Metal 默认路径**不会**用它——除非 `MetalPluginName` 服务属性明确指向它。
  （这也是之前 "装 AGXMetalA11.bundle 仍 nil" 的一个独立原因。）

## 2. 对 Q1–Q6 的修正与回答

### Q1（Metal 找驱动的机制）——**已确定**
见 §1。不是 `MGGetBoolAnswer`、不是 `MTLCompilerService` 握手、不是固定 bundle。
是标准 IOKit 匹配：`IOServiceMatching("IOAcceleratorES")` →
`IOServiceGetMatchingServices` → 逐 service 读 `MetalPluginName`/`MetalPluginClassName`
→ 加载 `/System/Library/Extensions/<name>.bundle` → `classNamed:` → `isSubclassOfClass:_MTLDevice`
→ `initWithAcceleratorPort:`。

### Q2（属性冒充类名的 fallback）——**确认有风险，且现在没用了**
- 我们 0351 的 `copyExistingServices` 属性退化确实是全局性的（`IOServiceGetMatchingServices`、
  `copyMatchingService`、notification、`catalogNewDrivers` 都会经过），GPT/Claude 的风险判断成立。
- 但现在**根本不需要它**：只要服务能被 `IOAcceleratorES` 匹配到，Metal 自己会读
  `MetalPluginName` 属性走插件路径。这个 fallback 应该撤掉（见 §4）。

### Q3（selector 2/0/4/33/34 语义）——**方向确认，无需再猜**
GPT 给出的 2=共享内存布局(536)、0=设备配置(64)、4=全局通信页(32)、以及
`0x08000001` 的 `IOServiceOpen` type、selector 6/13 缺失，全部与我们实测吻合。
静态侧无需再猜；selector 33/34 的语义仍需在 IOGPUFamily kext 的 dispatch table 里
按 20H392 实际版本解码（见 §4 下一步）。

### Q4（逆向取证排序）——**共享缓存导出这一步已经做通**
交接文档说"缺 image → 独立 Mach-O 重建"，其实**不用导出就能反汇编**：
`dyld20h392/cd.py` 的 VA→mapping 能力 + 我们新写的镜像表恢复（`dsc/images.json`，
2710 个镜像，含 Metal/IOGPU/AGXMetalA11），已能直接在缓存里读段、节、反汇编、
交叉引用。需要的工具链已就位，见 §5。

### Q5（路线）——**路线 B 是正解，且比想象近**
Metal 的插件机制**存在且完整**，路线 B（自研 `_MTLDevice` 子类插件）不需要
"16.7 强制加载"的 hack，只需要：
1. 内核侧让我们的服务能被 `IOAcceleratorES` 匹配到（正确的类继承或合法 republish）；
2. 服务带 `MetalPluginName=NativeAdrenoMetal`、`MetalPluginClassName=NativeAdrenoMetalDevice`；
3. `/System/Library/Extensions/NativeAdrenoMetal.bundle` 存在、可加载、
   主类继承 `_MTLDevice`、`initWithAcceleratorPort:` 返回有效对象。

### Q6（probe 是否可靠）——**不可靠，且有明确改进**
- GPT 的 `dispatch_once` 判断正确：同进程反复 `MTLCreateSystemDefaultDevice` 只会
  复用第一次的结果。但更早的问题是：**probe 进程里 `IOMasterPort` 可能根本没成功**。
- 应优先确认 `IOMasterPort` 的返回值（见 §4.1）。

## 3. 为什么之前"Metal 不查 IORegistry"是误判

1. probe 的 `MTLCreateSystemDefaultDevice()` 返回 nil 时，Metal 在 **`IOMasterPort`** 就退出了，
   还没发 `IOServiceGetMatchingServices`，所以 `MARBLE MATCH:` 里当然没有 Metal 的记录。
2. 我们 0352 的日志 cap 是 `marble_match_logs < 120` 的**全局静态计数器**，
   开机早期的驱动匹配会先吃掉配额；但即使 quota 够，Metal 在 probe 里也没走到 matching。
3. 真正走到 matching 的其实是 **backboardd/CoreAnimation**（`AGXAccelerator open`），
   它走的是另一条（CA 直接按 `AGXAccelerator` 名字 open 的）路径，与 Metal.framework
   的 discovery 是两码事。

## 4. 下一步建议（按优先级）

### 4.1 先确认 `IOMasterPort`（零开机成本）
在我们内核里给 `IOMasterPort`（即 `mach_port` 相关 bootstrap 端口）相关路径补日志，
或让 probe 直接打印 `IOMasterPort()` 返回值。这是"Metal 为什么 nil"的**第一嫌疑**，
且不需要重开机就能从现有探针推断。

### 4.2 撤掉 0351 全局 fallback
把 `copyExistingServices` 的属性退化移除，改在**受控的 GPU 服务发布路径**里解决
"能被 `IOAcceleratorES` 匹配"（正确做法是让服务类继承/暴露合适的 `IOProviderClass`
关系，或按 GPT 建议只让**一个**服务匹配 `IOAcceleratorES` 且只它带 Metal 插件属性）。

### 4.3 补 IOServiceOpen 完整 type + selector 6/13 观测
记录完整 32 位 `type`（期望 `0x08000001`）、`selector 6`（16B struct in）、
`selector 13`（2 scalar in + 16B struct out），确认 backboardd 那条连接是不是
标准的 IOGPUMetalDevice 初始化（GPT 的 3 号建议）。

### 4.4 单独验证 NSBundle + _MTLDevice 子类加载
不要在 probe 里测。用独立进程记录：bundle 加载结果、`classNamed:` 结果、
superclass 链、`initWithAcceleratorPort:` 是否真的执行。

### 4.5（可选）IOGPUFamily kext 的 selector 33/34 解码
从 `IOGPU` 镜像（0x1ece14000）的 `__objc_methname` / dispatch table 里按 20H392
实际版本定位 selector 33/34 的 handler，避免拿更高版本语义硬套。

## 5. 已就位的工具链（可复用）

| 文件 | 作用 |
|---|---|
| `iphone-x-recon/dsc/mem.py` | 按 VA 读 20H392 共享缓存（主+子缓存映射） |
| `iphone-x-recon/dsc/images.json` | 恢复出的 2710 个镜像地址→路径表 |
| `iphone-x-recon/dsc/imgtable.py` | 重新生成 images.json（按 32 字节步长跑连续镜像表） |
| `iphone-x-recon/dsc/macho.py` | 缓存内 Mach-O 读取：段/节/符号表 |
| `iphone-x-recon/dsc/xref.py` | 扫描 `__text` 里对某 VA 的 adrp+add/ldr 引用 |
| `iphone-x-recon/dsc/disasm.py` | 带 adrp 字符串注解 + stub 解析的反汇编 |
| `iphone-x-recon/dsc/trie.py` | 导出 trie 遍历（Metal 关键函数不是导出符号，改用字符串交叉引用） |

关键镜像地址：
- Metal.framework = `0x181a14000`
- IOGPU.framework = `0x1ece14000`
- AGXMetalA11（缓存内）= `0x209dee000`

## 6. 未解决

- `IOMasterPort` 在 probe 进程里的实际返回值（需内核侧观测或改 probe）。
- selector 33/34 的 20H392 精确语义（需 IOGPUFamily dispatch table）。
- `ds.g10p`（LPPM 容器）的内部格式（GPT 建议做纯读格式分析，未做）。

## 7. 实机复核（boot230）：§1.2 的 `IOMasterPort` 推断被推翻

boot230 的探针打印了 `task_get_bootstrap_port -> 0 bootstrap=0`（shim 拉起的任务确实
没有 bootstrap 端口），**但同一次 `MTLCreateSystemDefaultDevice` 在日志里留下了
`MARBLE MATCH: asked <IOProviderClass=IOAcceleratorES>`**——那条 match 不是探针发的
（探针自己的五条在它前面，逐条有返回值），只能是 Metal 发的。

结论修正：

- `_MTLRegisterDevices` 的 `IOMasterPort` 在这一进程里**成功了**；本机 IOKit 的
  libIOKit 在 bootstrap 端口为空时仍能拿到 master port（探针的
  `IOServiceGetMatchingService` 同样成功）。
- 因此 nil 的原因不在端口，而在匹配之后的插件环节。§4.1 的优先级下调，
  §4.4（bundle 加载 + `_MTLDevice` 子类检查）升为下一步唯一要做的实验。
- §1.1/§1.2 的其余部分（唯一匹配名、属性读取顺序、`isSubclassOfClass:_MTLDevice`、
  `/System/Library/Extensions/<name>.bundle`）与实机日志一致，仍然成立。
