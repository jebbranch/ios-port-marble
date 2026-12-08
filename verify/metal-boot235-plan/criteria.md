# boot235 判据：两道协议检查都过之后，`MTLCreateSystemDefaultDevice` 是否返回设备

- 设备：`2aa26095`（marble，Adreno 725），当前在 recovery
- 镜像：`images/diag-metal235.img`
  108,244,992 B，SHA-256 `f3f40c95ad6a26b4f87317962db586366d4b611d6a69e877773ecdce60bc0113`
  `marbletime=1796721044`
- 内核：`out/kernel.local`（未改）
- 载荷：`metal.bin` SHA-256 `e9a5e9f7dfb2ac74…`（106,160 B）
- boot-args：`marbleprelink=1 marblegpu=2 marblegpudelay=2000`
- 预算：**234/300 已用，这是 #235**

## 相对 boot234 的改动

1. `class_addProtocol(device, objc_getProtocol("MTLDeviceSPI"))`；
2. 覆写 `-conformsToProtocol:`：名字以 `MTLDevice` 开头的协议一律 YES（兜住后续 SPI 变体）。

## 判据

PASS（M0 达成）：

1. 五条标记齐全：`0x4d000001 / 0x4d000002 / 0x4d000011 / 0x8000001 / 0x4d000012`；
2. **不再出现** `conformsToProtocol:@protocol(MTLDevice…)` 断言（834/835 两行都不再出现）；
3. `marblemetalprobe: MTLCreateSystemDefaultDevice -> device name=Marble Adreno 725`；
4. `marblemetalprobe:   registryID=… unified=1 maxBufferLength=268435456 apple7=1`；
5. `newCommandQueue -> nil`（M1 未实现，预期）；
6. 若 backboardd 不再崩在 MTLAddDevice，说明 CoreAnimation 也接受了这个设备。

FAIL 分支：

| 现象 | 结论 / 下一步 |
|---|---|
| 仍有 `MTLDeviceSPI` 断言 | `objc_getProtocol("MTLDeviceSPI")` 返回空（看标记 `0x4d000006`），或 `class_addProtocol` 失败 |
| 新断言在 835 之后（新行号） | 读断言原文；`MTLAddDevice` 里还有别的"自述"要求 |
| 断言消失但设备仍 nil | `MTLAddDevice` 接受了对象却没返回，查设备数组/选择逻辑 |
| 出现 `0x4d0080xx` | 兜底转发被触发：Metal 开始要私有方法了，`xx` 是 selector 名 FNV-1a 低 8 位 |
| 崩在 `_MTLDevice` 内部别处 | 说明零值 ivar 被解引用，下一步是给设备喂最小的合法状态而不是拒绝 |

## 注意

上一轮 backboardd/mediaserverd 在 MTLAddDevice 崩了，**SpringBoard 没起来**。若本轮
仍然崩在别处，UI 依旧不会起——这是预期内的，判据只看 ring，不看屏幕。

## 仍不在范围内

`newCommandQueue`（M1）、资源/编码器（M2/M3）、selector 2/0/4/33/34 的 AGX ABI 语义。
