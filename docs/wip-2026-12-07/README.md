# 2026-12-07 实验快照（boot170–182）

不是可应用的补丁，是当轮构建树里三处改动的**原文快照**，用于回溯：

| 文件 | 内容 |
|---|---|
| `marble_prelink.c` | blob 改内核自有副本（kmem_alloc + pmap_enter）、全核 TLB 刷新、`marble_prelink_reapply()`、`marble_prelink_copy_base()` |
| `tracked.diff` | `osfmk/prng/prng_random.c`（PRNG 注册幂等）、`libkern/os/trace_internal.h`（trace 断言软处理）、`libkern/c++/OSKext.cpp`（校验前重放、ktrace 跳过、诊断打印）|

观察链（见 `docs/PRELINK-2026-12-07.md`）：

1. boot174–178：第一遍校验读到段 `vmaddr=0`（`magic`/`ncmds`/`vmsize` 正常）→ 用"校验前重放 reloc"绕过。
2. boot179/180：`trace_internal.h:38 assert addr >= dso` → 跳过 blob 地址的 `OSKextLogKextInfo`，
   并把 `_os_trace_offset` 改为软处理。
3. boot181：`prng_random.c:401 assert !prng_ready`（corecrypto kext 二次注册 PRNG）→ 改幂等。

这些都还没定案；等 boot182 结果后决定哪些进正式补丁（0328+），哪些回退。

## 追加：类探测（boot185）

在 `bsd_init` 的第二次 setup 里按名字实例化探测（`marble_class_probe()`）：

```
IOReportHub      present    ← IOReportFamily start 过，类注册了
IOGPU            absent     ← IOGPUFamily 没 start
IOAccelerator    absent
IOSurfaceRoot    absent     （IOSurface 已从闭包剔除）
```

说明 `IOGPUFamily` 是**库 kext**（二进制里没有任何 `IOProviderClass`/`IOPropertyClass`
匹配键，macOS 版也一样），Apple 那边是靠 AGX 驱动 kext 作为依赖把它带起来的；
我们的闭包没有 AGX，所以它不会被 start。

## 追加：GPU 路径对照（boot191–195）

- boot191/192（prelink + `marblegpu=2`）：GMU 固件能加载，但 `GMU init=0 elapsed=500` 超时 → -110。
- boot193（**关掉 prelink**，只跑 GPU）：`GMU init=100 elapsed=2`，随后 `GMU initialization result=-5`。
- boot194（prelink + GPU，补上 IO 映射打印）：同样是 `init=100 elapsed=2` + `-5`。

结论：**prelink 不影响 GMU 初始化**（193 与 194 表现一致）；先前 192 的 -110 是我打包时漏了
`--gpu-extra a730_sqe.fw / a730_zap.mbn`（`scripts/mkimage.sh` 会带这两个）。
`-5` 是 GPU 路径自身的下一个失败点，尚未定性。

boot195（带齐微代码）镜像已生成（`images/diag-gpufw195.img`），但 fastboot 传输失败、
设备回到 Android，**尚未实机跑到**。

## 追加：IOAcceleratorES 与 GPU 路径（boot196–197）

- `marblegpudelay=2000` 让 GMU 缓冲在低 bank 还空时预留：**GMU 初始化成功**
  （`preallocate status=0` → `GMU initialization result=0`），随后 GPU context / configure 阶段
  一路到 `checkpoint=52`。
- `checkpoint=53`（`MarbleGpuAccelerator`）返回 `0xE00002BD`（NoMemory），因为
  `native_adreno_accelerator_allocate()` 在 `stub_adreno.cpp` 里是 `return nullptr` 的桩。
- 新增 `iokit/Kernel/arm/MarbleGpu/MarbleAcceleratorES.cpp`：真正的 `IOAcceleratorES`
  （`IOService` 子类，类名即 Metal 发现路径匹配的名字），`newUserClient` 暂返回
  `kIOReturnUnsupported`；`stub_adreno.cpp` 里两个符号删除；`files.arm64` /
  `Makefile.arm64` 已接入。
- boot197 实机结果**未取到**（设备停在屏幕、adb/fastboot 都不在）。

## 追加：IOAcceleratorES 是内核符号，不是 kext 类（boot197–199）

- boot197：自建 `IOAcceleratorES` 类 → `OSMetaClass: class IOAcceleratorES is a duplicate;
  kext __kernel__ already has a class by that name`。**IOAcceleratorES 是 IOService 家族的一个
  内核符号/别名，不是任何 kext 的类**（全 KDK + 我们内核都搜不到它的 `9metaClassE`）。
- boot199（改用 `allocClassWithName("IOAcceleratorES")`）：IOGPUFamily start 后 `IOGPUDevice`
  present，但 `IOAcceleratorES` 仍 absent —— 证实它不是 kext 类，不能被这样实例化。
- 结论：Metal 匹配的是**服务的 IOClass 属性值** `"IOAcceleratorES"`，不是类名。
  改为自建独立类 `NativeAdrenoAccelerator`（`IOService` 子类），`init()` 里
  `setProperty("IOClass", "IOAcceleratorES")`；`newUserClient` 暂返回 `kIOReturnUnsupported`。

boot200 镜像已生成（`images/diag-nativeaccel200.img`），实机未跑到（fastboot 未就绪）。
