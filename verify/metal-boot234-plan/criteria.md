# boot234 判据：补上 `MTLDevice` 协议后，`MTLCreateSystemDefaultDevice` 是否返回设备

- 设备：`2aa26095`（marble，Adreno 725），当前在 recovery
- 镜像：`images/diag-metal234.img`
  108,244,992 B，SHA-256 `c23ff0803a72c40fc7f2b8978424b9106f905e9fc05af1d69558bf30943ba241`
  `marbletime=1796720681`
- 内核：`out/kernel.local`（未改）
- 载荷：`metal.bin` SHA-256 `0539077725dfb079…`（105,952 B）
- boot-args：`marbleprelink=1 marblegpu=2 marblegpudelay=2000`
- 预算：**233/300 已用，这是 #234**

## 相对 boot233 的唯一改动

`class_addProtocol(device, @protocol(MTLDevice))`（+ 失败标记 `0x4d000005`）。
boot233 的 ring 证明链子只差这一步：`MTLAddDevice` 断言
`[newDevice conformsToProtocol:@protocol(MTLDevice)]`，而 `_MTLDevice` 子类关系
不自动等于协议符合。

## 判据

PASS（M0 达成）：

1. `type 0x4d000001` / `0x4d000002` / `0x4d000011` / `0x8000001` / `0x4d000012`
   五条标记齐全（与 boot233 相同）；
2. **不再出现** `failed assertion [newDevice conformsToProtocol:@protocol(MTLDevice)]`；
3. `marblemetalprobe: MTLCreateSystemDefaultDevice -> device name=Marble Adreno 725`；
4. `marblemetalprobe:   registryID=… unified=1 maxBufferLength=268435456 apple7=1`；
5. `marblemetalprobe: newCommandQueue -> nil`（M1 未实现，预期）；
6. `class after Metal's own discovery: … subclass=1`。

FAIL 分支：

| 现象 | 结论 / 下一步 |
|---|---|
| 仍在 `conformsToProtocol` 断言 | `class_addProtocol` 没生效（看 `0x4d000005`），或 Metal 检查的是另一个协议（`MTLDevice` 的私有父协议） |
| 换了一条新断言（`MTLAddDevice` 里别的检查） | 读断言原文，它就是下一个公开契约 |
| `MTLCreateSystemDefaultDevice -> nil` 但无崩溃 | `MTLAddDevice` 接受了设备却没返回，检查设备数组/`isHeadless` 之类选择逻辑 |
| 出现 `0x4d0080xx` | 兜底转发被触发，`xx` 是 selector 名 FNV-1a 低 8 位：Metal 已经要私有方法了 |
| 崩溃在别处 | ring 最后一行就是断点，按行定位 |

## 仍不在范围内

- `newCommandQueue`（M1）与任何资源/编码器（M2/M3）；
- selector 2/0/4/33/34 的语义（AGX ABI，等 IOGPUFamily dispatch table）；
- 0351 属性匹配退化的彻底移除（0361 已收窄到四个 GPU 名，当前匹配依赖它；
  干净做法是给 `OSMetaClass` 加类名别名，独立一步）。
