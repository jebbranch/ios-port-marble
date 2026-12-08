# boot233 判据：插件成为 `_MTLDevice` 子类后，`MTLCreateSystemDefaultDevice` 是否非 nil

- 设备：`2aa26095`（marble，Adreno 725），当前在 recovery
- 镜像：`images/diag-metal233.img`
  108,240,896 B，SHA-256 `7f061b198bf62c511bb8f3e0f762466670a97f4292f839dcb9603de1e23b8355`
  `marbletime=1796720312`
- 内核：`out/kernel.local`（与 boot230–232 同一份，未改内核）
- 载荷：`metal.bin` SHA-256 `9cc20425ddfb60c7…`（105,136 B）、`metalprobe.bin` `1ac942254e4a4f84…`（87,520 B）
- boot-args：`marbleprelink=1 marblegpu=2 marblegpudelay=2000`（其余默认）
- 预算：**232/300 已用，这是 #233**

## 本轮改了什么

插件从「NSObject 冒充设备类」改成**运行时构造 `_MTLDevice` 子类**（boot232 已验证
`objc_allocateClassPair(_MTLDevice, …)` 可行、实例大小 528 与基类一致）：

1. `+load` 里建 `NativeAdrenoMetalDevice : _MTLDevice`，注册到 runtime，Metal 之后
   `classNamed:` 才拿得到；
2. 实现 `-initWithAcceleratorPort:`：按 Metal 自己的类型 `0x08000001` open，
   成功则返回 `self`（M0 的关键一步）；
3. 实现 `name/registryID/hasUnifiedMemory/recommendedMaxWorkingSetSize/maxBufferLength/
   supportsFamily:/newCommandQueue`；
4. `methodSignatureForSelector:` + `forwardInvocation:` 兜住 `_MTLDevice` 私有面上
   我们没实现的 selector（否则 `doesNotRecognizeSelector:` 会杀掉调用进程）；
5. 设备被静态强引用持有，避免 `_MTLDevice` 的 `-dealloc` 对零值 ivar 调
   `dispatch_release(NULL)`（本机实测会段错误，见下）。

## 判据（按 ring 里出现顺序）

PASS（M0 达成）：

1. `MarbleGPU: accelerator published as IOAcceleratorES`
2. `MarbleGPU: … open by <proc> (type 0x4d000001…)` —— 插件镜像被加载、`+load` 跑了
3. `… (type 0x4d000002…)` —— 设备类注册完成
4. `marblemetalprobe: class after Metal's own discovery: NativeAdrenoMetalDevice=0x…
   subclass=1 super=_MTLDevice` —— **决定性一行**：Metal 自己把我们的镜像加载了
5. `… (type 0x4d000011…)` 与 `… (type 0x4d000012…)` —— Metal 调到了我们的 init 且 open 成功
6. `marblemetalprobe: MTLCreateSystemDefaultDevice -> device name=Marble Adreno 725`
7. `newCommandQueue -> nil`（M1 尚未实现，属预期）+ `type 0x4d000021` 标记

FAIL 及对应结论（每种都有唯一下一步）：

| 现象 | 结论 |
|---|---|
| 只有 1，没有任何 `0x4d000001` | Metal 匹配到服务但**没有加载插件镜像**；`classNamed:` 之前缺一次 load，下一步是回到 `_MTLRegisterDevices` 把加载那几步反汇编出来 |
| 有 `0x4d000001` 无 `0x4d000002` | `+load` 跑了但类没建成（`0x4d000003` = 找不到 `_MTLDevice`，`0x4d000004` = allocateClassPair 失败） |
| 有 1/2 但无 `0x4d000011` | Metal 仍在 `isSubclassOfClass:` 之后跳过我们（理论上不该再发生，若发生说明它比对的是别的类） |
| 有 `0x4d000011` 但有 `0x4d000013` | init 里 `IOServiceOpen(0x08000001)` 被拒，是内核侧问题 |
| init 成功但设备仍 nil | 失败在 Metal 自己的后续检查（`_MTLAddDevice` 之后），需要看它是否读了 `_MTLDevice` 的私有 ivar |
| 出现 `0x4d0080xx` | 兜底转发被触发：`xx` 是 selector 名 FNV-1a 的低 8 位，说明 Metal 要了我们没实现的私有方法 |

## 本轮不在范围内的

- `newCommandQueue`（M1）、任何资源/编码器（M2/M3）；
- AGX/IOGPU selector 33/34 的语义（继续等 IOGPUFamily dispatch table 解码）；
- 撤掉 0351 的属性匹配退化：0361 已把它收窄到四个 GPU 名，且当前匹配**依赖**它
  （boot230 的 match 日志就是这么来的）。彻底移除需要让服务真正以 `IOAcceleratorES`
  这个类名被枚举，而该类名在本内核已注册（boot197 重名 panic），唯一干净做法是给
  `OSMetaClass` 加一个「类名别名」入口——那是独立的一步，不阻塞 M0。

## 本机离线验证（不上机的那部分）

macOS 上同源编译插件 + 宿主进程（`_MTLDevice` 同样存在）：

```
dlopen: ok
_MTLDevice=0x… device=0x…            ← +load 建类成功
subclass=1 super=_MTLDevice instanceSize=584 baseSize=584
init(port 0) -> 0x0                  ← open 失败时干净返回 nil，不崩
unknown selector -> 0x0 (no crash)   ← forwardInvocation 生效
exit=0
```

同时测出一个真实风险：把 `[cls alloc]` 出来的实例释放掉，会在
`libdispatch dispatch_release +12` 段错误——`_MTLDevice` 的 `-dealloc` 会释放
它真正 init 才会创建的 dispatch 对象，而我们的实例这些 ivar 全是 0。这就是插件里
静态强引用设备的理由。
