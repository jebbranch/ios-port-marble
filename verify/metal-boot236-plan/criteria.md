# boot236 判据：补 `acceleratorPort` + 空壳队列，CA 能走多深

- 设备：`2aa26095`（marble，Adreno 725），当前在 recovery
- 镜像：`images/diag-metal236.img`
  108,244,992 B，SHA-256 `891fe4abb57d44e49786968eb99f27869f5f0aa0effd5d9868b5468deed00aa9`
  `marbletime=1796722709`
- 载荷：`metal.bin` `9a2a345299962f37…`（107,760 B）、`metalprobe.bin` `dc1f51a8d11ad5d7…`（87,728 B）
- 内核：`out/kernel.local`（未改）
- 预算：**235/300 已用，这是 #236**

## 相对 boot235 的改动

1. `-acceleratorPort` 返回 Metal 交给我们的 service port（参考项目 `IOGPUMetalDeviceShim.h`：
   该值为 0 时 SkyLight 退回软件合成 `CompositorSW`）；
2. `-newCommandQueue` 返回空壳 `MarbleCommandQueue`（动态 `_MTLCommandQueue` 子类 +
   `MTLCommandQueue` 协议）；
3. 队列的 `-newCommandBuffer` 返回空壳 `MarbleCommandBuffer`（动态 `_MTLCommandBuffer` 子类 +
   `MTLCommandBuffer` 协议）：`commit` 立即跑 completion handler、`status` 直接答 Completed、
   `presentDrawable:` 记标记、各种 encoder 返回 nil；
4. 所有对象都进 `gKeepAlive` 数组保活（`_MTLCommandQueue` 释放会在 libdispatch 崩，
   但覆写 `-retain/-release` 会破坏 ARC 的返回值省略，本机实测直接崩在
   `moveTLSAutoreleaseToPool`——所以只能靠强引用吊着）。

## 判据（探针侧，M1）

PASS：

1. `acceleratorPort=0x…` 且**不是 0**（说明 SkyLight 有机会走 Metal 合成）；
2. `newCommandQueue -> queue (MarbleCommandQueue)`；
3. `type 0x4d000022`（队列类建成）、`0x4d000023`（队列实例）；
4. 不再崩在 `newCommandQueue` 返回 nil 上。

## 判据（backboardd 侧，真正的看点）

按 ring 里 backboardd 的最后几条标记判断 CA 走到哪一层：

| 最后标记 | CA 走到了 | 下一步 |
|---|---|---|
| `0x4d000023` 之后就崩 | 队列创建 | 崩点在队列对象本身（方法签名/父类 ivar） |
| `0x4d000031` | 命令缓冲创建 | 崩点在命令缓冲创建之后 |
| `0x4d000032` | `commit` 被调用 | 崩点在提交/完成语义 |
| `0x4d000033` | `presentDrawable:` | 已经走到呈现，说明 CA 的整条录制路径都过了 |
| `0x4d000034` | 要 encoder（我们返回 nil） | 这是必须接后端的边界 |
| SpringBoard 出现 | **UI 起来了** | 下一步就是让画面真出来 |

另外记：`0x4d0080xx` 表示兜底转发被触发（`xx` = selector 名 FNV-1a 低 8 位），
说明 Metal 要了我们没实现的私有方法。

## 说明

空壳不会画任何东西：即便 UI 起来也是黑屏。这一轮的价值是**量出 CA 的调用深度**，
也就是将来 m2v 必须实现的那条 API 面。若这轮证明 CA 要的远不止队列，就按用户说的
「整个搬参考项目」。
