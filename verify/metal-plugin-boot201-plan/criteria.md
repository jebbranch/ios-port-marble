# 判据表：Metal 插件 bundle 落盘 + user client 被打开——第 201 次开机

开机前冻结。变量：内核里多了 `0340`（把 fwblob 里的 `metal.bin`/`metal.plist`
写到 `/System/Library/Extensions/NativeAdrenoMetal.bundle/`），镜像多了 `--metal` 负载。
`marblegpu=2 marblegpudelay=2000` 与 boot200 相同。

## 参数

- `marbletime=1796660143`；`images/shim-iosroot-adsp.img` 103 MB
- fwblob 内含 `metal.bin`(102,624 B) 与 `metal.plist`(746 B)
- 预算：本次为 **201/300**

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | prelink 仍正常 | `27395 pointers rewritten`；`plist 2116394 bytes ... served` |
| B | **插件落盘** | `MARBLE METAL: plugin staged binary=0 plist=0 bytes=102624/746` |
| C | GPU 不变 | `Adreno 725 Metal accelerator published chip=7030002`、`native Metal initialization result=0` |
| D | **Metal 打开我们的服务** | `MarbleGPU: NativeAdrenoAccelerator user client requested (type N)` |
| E | 用户态 | 到 SpringBoard / backboardd；记录首次出现的 Metal 相关日志 |

## 判定

- **B 失败（binary/plist != 0 或 no plugin payload）** → 安装路径问题：
  `mkdir` 失败（`/System/Library/Extensions` 是否可写）、或 fwblob 名字对不上。
  下一次把 `mkdir` 的返回码与 `vnode_open` 的错误打到日志里。
- **B 过、D 不过** → 插件没被 Metal 加载（或加载了但没调 `IOServiceOpen`）。
  下一步：查 `/System/Library/Extensions/NativeAdrenoMetal.bundle` 是否真在盘上、
  `Info.plist` 的 `NSPrincipalClass`、以及 Metal 是否按 `MetalPluginName` 拼路径。
- **D 过** → 发现链完整走通，进入 ②：实现 user client 的 selectors（`OriginalAcceleratorABI.h`）。

## 非判据

- `MARBLE LOG: sync timeout`、`MARBLE KEXT: ...` 诊断行、`ml_static_mfree` 探针。
- `MTLCreateSystemDefaultDevice()` 为空：stage 1 插件故意返回 nil，**预期如此**。
