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

---

# boot239：崩点进入 Metal.framework 内部

预算 **239/300**。这一轮队列建好、没有任何兜底转发标记，然后直接 sig 11 far 0：

```
0x4d000023  队列实例
CRASH backboardd sig 11 far 0x0
pc 0x1a3779c18  slide 0x21d40000  ->  0x181a39c18
```

把地址按 slide 归一化：`0x181a39c18` 落在 **Metal.framework** 的 `__TEXT`
（基址 `0x181a14000`，大小 `0x1c0000`）里，前四层回溯也都在 Metal，
调用方在 `0x188488420`（QuartzCore 一带）。

也就是说：**我们返回的队列对象本身没被抱怨，是 Metal 自己的代码在它上面读到了空值。**
这不是协议问题（协议都符合）、也不是 selector 问题（一个兜底转发都没触发），
而是 Metal 内部对"队列对象应该有的状态"的直接假设——真实 IOGPU 队列的 ivar 里
存着 device / descriptor / 各种 dispatch 对象，我们的对象里什么都没有。

## 这一段的性质变了

236–239 四轮，四种不同的崩法，**没有一种是 AGX/IOGPU 的私有 selector**：

| 轮次 | 崩因 | 性质 |
|---|---|---|
| 236 | 继承 `_MTLCommandQueue` 的 60 个方法在零值 ivar 上跑 | 我们的设计错 |
| 237 | `OBJC_ASSOCIATION_COPY` 作用在 dispatch 队列上 | 我们的实现错 |
| 238 | `setCompletionQueue:` 同类问题 | 我们的实现错 |
| 239 | Metal 内部读我们对象的空状态 | **Metal 的对象图契约** |

前三种都是能一眼定位、一行修好的。第四种不是：它要求队列对象**在 ivar 层面**
就是真的——那等于把 `IOGPUMetalCommandQueue` 的实现搬过来，而不是包一层协议。

这正是 Claude 说的那道墙的前半段：M0 靠"是子类 + 声明协议"就能过，但从队列开始，
Metal 要的是对象本身有内容，而不是"长得像"。

## boot240：同一地址，同一崩溃

给队列补了真实状态（`setCompletionQueue:` 存下来、`completionQueue` 原样返回，
本机验证 `same=1`），结果**崩点一字不差**：

```
boot239  pc 0x1a3779c18 slide 0x21d40000 -> 0x181a39c18
boot240  pc 0x1d11c9c18 slide 0x4f790000 -> 0x181a39c18
```

指令是 `ldr x8, [x0]`，`x0 == 0`；调用方是 Metal 自己的 `0x181a20478`，
QuartzCore 在更上一层。也就是说这个空指针**产生在 Metal 内部**，不是我们少实现了
哪个方法——否则崩点会跟着我们的改动移动。

**结论：M0/M1 的"包一层协议"路线到此为止。** 再往下需要 Metal 自己的对象图
（wrapper / 关联对象 / ivar 状态），那就是实现真实驱动，不是造壳。

预算 **240/300**。
