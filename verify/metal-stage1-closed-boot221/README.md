# 阶段① 收口：Metal 发现链打通（boot221）

判据（boot221 的 ring）：

```
MarbleGPU: accelerator published as IOAcceleratorES (registry says IOAcceleratorES)
MarbleGPU: accelerator published as IOAccelerator   (registry says IOAccelerator)
MarbleGPU: accelerator published as AGXAccelerator  (registry says AGXAccelerator)
MarbleGPU: accelerator published as IOGPU           (registry says IOGPU)
marblemetalprobe: match IOAcceleratorES -> 0xa0f  (MetalPluginName 正确)
marblemetalprobe: match IOAccelerator   -> 0xa17
marblemetalprobe: match IOGPU           -> 0xa1f
MarbleGPU: NativeAdrenoAccelerator user client requested by ? (type 1)   ← 两次
```

`user client requested` 出现在 backboardd 的 framebuffer/surface 调用之间，
说明是**渲染进程**在发现/打开，而不是我们自己的探针。按判据表，这就是"发现链打通"。

仍然 nil 的是 `MTLCreateSystemDefaultDevice`：`newUserClient` 目前直接回
`kIOReturnUnsupported`（阶段①的桩），Metal 拿到失败后回落到软件渲染。

进入阶段②要做的：按 `OriginalAcceleratorABI.h` 实现 type 1 的 selectors。

## 使能它的三个补丁

- `0351`：`copyExistingServices` 在类名枚举零结果时，允许按 `IOClass` 属性匹配；
- `0353`：一次发布四个名字的服务（ES / IOAccelerator / AGXAccelerator / IOGPU）；
- `0352`：匹配请求日志（本轮据此判定 Metal 之前根本没查 IORegistry）。
