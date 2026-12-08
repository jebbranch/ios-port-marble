# boot233 结果：插件链全通，卡在 `conformsToProtocol:@protocol(MTLDevice)`

- 镜像：`images/diag-metal233.img`，`marbletime=1796720312`
- ring：`logs/ring-metal-boot233.txt`（2006 行）
- 预算：**233/300**

## 实际发生的事（ring 原文）

```
marblemetalprobe: start pid=24
marblemetalprobe: match IOAcceleratorES    -> 0x907
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000001, pid 24)
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000002, pid 24)
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000011, pid 24)
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x8000001, pid 24)
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000012, pid 24)
marblemetalprobe[24:259] failed assertion
    [newDevice conformsToProtocol:@protocol(MTLDevice)] at line 834 in MTLAddDevice
CRASH marblemetalprobe[24] sig 6
MARBLE SHIM: probe finished status=0x6
```

逐条对应判据：

| 标记 | 含义 | 结果 |
|---|---|---|
| `0x4d000001` | 插件镜像被加载、`+load` 跑了 | ✅ **Metal 自己加载的**（探针的手工加载在这之后） |
| `0x4d000002` | 设备类建成并注册 | ✅ `objc_allocateClassPair(_MTLDevice)` 可用 |
| `0x4d000011` | Metal 调到了 `-initWithAcceleratorPort:` | ✅ 说明 `isSubclassOfClass:` 已通过 |
| `0x8000001` | 我们用 Metal 自己的类型 open | ✅ |
| `0x4d000012` | open 成功，init 返回了非 nil 对象 | ✅ **M0 的对象已经造出来了** |

所以 boot233 推翻了三件事、确立了一件事：

1. **`Metal` 确实会加载 `MetalPluginName` 指向的 bundle**（此前只是静态推断）——`+load` 的
   标记在探针手工 `-load` 之前就出现了；
2. 动态 `_MTLDevice` 子类在这台设备上真的能过 `isSubclassOfClass:` 并被 `alloc/init`；
3. 服务侧完全没问题：`0x08000001` 的 open 成功，连接拿到了；
4. **唯一的缺口是协议声明**：`MTLAddDevice` 在把设备放进设备数组之前断言
   `[newDevice conformsToProtocol:@protocol(MTLDevice)]`。子类关系不等于协议符合。

## 为什么这不是"又一个 ABI 问题"

断言在 `MTLAddDevice` 里，是 Metal **接受**设备之后的登记步骤，不是初始化 ABI。
也就是说 `_MTLDevice` 那一层要的公开契约只有"是子类 + 声称符合 MTLDevice"，
私有面还没有被真正碰到（一个 selector 都没发到我们的 user client 上）。

## 修复与本地验证

`class_addProtocol(device, @protocol(MTLDevice))`，本机实测：

```
before addProtocol: conforms=0
class_addProtocol -> 1
after  addProtocol: conforms=1
```

`conformsToProtocol:` 读的是类的协议表，不是方法表，所以不需要先把 required 方法都实现。
修复后的插件在本机宿主里：

```
subclass=1 super=_MTLDevice size=584/584 conformsMTLDevice=1
name=Marble Adreno 725 registryID=0
```

镜像 `images/diag-metal234.img` 已备好（`marbletime=1796720681`）。

## 本轮排除掉的假设

- ~~Metal 不加载我们的 bundle~~ —— 加载了；
- ~~`isSubclassOfClass:` 仍不过~~ —— 过了；
- ~~`IOServiceOpen(0x08000001)` 被内核拒~~ —— 成功了；
- ~~需要先实现 AGX/IOGPU selector~~ —— 一个都还没走到。
