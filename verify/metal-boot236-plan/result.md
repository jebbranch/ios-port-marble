# boot236–238 结果：队列这条路上，三个 bug 都在我们自己这边

预算：236 / 237 / 238 已用，**238/300**。

## 每一轮拿到的东西

| 轮次 | ring 最后标记 | 现象 | 结论 |
|---|---|---|---|
| 236 | `0x4d000023` → `0x4d0080fe` → sig 11 far 0 | 队列建好，随即撞兜底转发，然后空指针 | 队列继承了 `_MTLCommandQueue` 的 60 个方法，Apple 的代码在零值 ivar 上跑 |
| 237 | `0x4d000023` → sig 6 | `-[OS_dispatch_queue_serial copyWithZone:]: unrecognized selector` | 我把 `setSubmissionQueue:` 接到了 `setLabel:`，那里用了 `OBJC_ASSOCIATION_COPY` |
| 238 | `0x4d000023` → `0x4d00b5fe` → sig 11 far 0 | 兜底转发，完整 16 位标记 | 反查得 `setCompletionQueue:`（同一类 dispatch 队列，绝不能 copy） |

236 还顺带确认了两件事：

- `acceleratorPort=0xa07`——**非 0**，所以 SkyLight 有资格走 Metal 合成而不是 `CompositorSW`；
- 探针侧 M1 达成：`newCommandQueue -> queue (MarbleCommandQueue)`。

## 三个 bug 的性质

1. **继承私有类是错的**。参考项目 `NBQueue : NBObject` 不是随便写的：只有设备必须是
   `_MTLDevice` 子类（Metal 断言），其它对象一律 NSObject + 协议。我们照抄了这条，
   队列/命令缓冲现在是 `MarbleCommandQueue : NSObject`、`MarbleCommandBuffer : NSObject`。
2. **`OBJC_ASSOCIATION_COPY` 不能碰 dispatch 对象**。`setLabel:` 用 COPY 是对的（NSString），
   但 `setSubmissionQueue:` / `setCompletionQueue:` 传进来的是 dispatch queue，copy 即崩。
3. **8 位标记会撞车**。改成整 16 位（`0x4d008000 | tag`）之后，`0xb5fe` 一次就定位到
   `setCompletionQueue:`——这个改动值一轮开机。

反查工具留在本机（`/tmp/metaltest/find.m`）：遍历 runtime 所有 selector，按同一 FNV-1a
算标记，输入 ring 里的 16 位值就能反出名字。

## 现在的状态

`images/diag-metal238.img`（已跑）。下一轮镜像带三处修复：
`setCompletionQueue:` / `completionQueue` / 设备侧 `newCommandQueueWithDescriptor:`。

CA 每轮都在往前走一格：设备 → 队列 → 队列 SPI。还没走到命令缓冲（`0x4d000031` 一次都没出现），
也还没出现 SpringBoard。
