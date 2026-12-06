# 判据表：prelink setup 只跑一次——第 147 次开机

开机前冻结。相对 #146 唯一变量：0321 的 shim 加了 `static setup_state` 守卫，
`marble_prelink_setup()` **只执行一次**。

## 为什么

#146 的 console 里同一轮出现两组 prelink 日志：

```
blob ... 27395 pointers rewritten (slide 0)     ← 第一遍
plist 2107269 bytes ... served
MARBLE LOG: sync timeout
blob ... 54790 pointers rewritten (slide 0)     ← 第二遍，计数翻倍
plist 2107269 bytes ... served
panic: machine_routines.c:1792 Assertion failed: (vaddr & (PAGE_SIZE - 1)) == 0
```

0321 有两个调用点（`readStartupExtensions` 与 `readPrelinkedExtensions`），
每个都调 `marble_prelink_setup()`：第二遍重复执行 27,395 条重定位、
并对已经映射过的页再 `pmap_enter`，触发了页对齐断言。

顺带说明 #146 的 kmod 修复是有效的：那条 `isInFileset` 的 data abort 不再出现，
panic 换成了新的断言。本轮之后如果还有 panic，会是第三个原因。

## 参数

- 内核：本地重建（`20beb42` + 一次性守卫），CNTP NOP `0x48b348`
- 镜像：`marbletime=1796572849`；`prelink.rel` 27,395 条；`prelink.plist` 2,107,269 B（13 条）

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | **只有一组** prelink 日志 | 全屏只出现一次 `blob ... 27395 pointers rewritten`；**出现 54790 = 失败** |
| B | plist | `plist 2107269 bytes ... served` |
| C | 没有页对齐断言 | 没有 `machine_routines.c:1792 Assertion failed` |
| D | 没有 Apple 地址解引用 | 没有 `far` 落在 `0xfffffff0…` |
| E | 依赖缺口（已知） | `com.apple.kpi.* not found` / `0xdc00800e` 仍会出现，不算失败 |
| F | 走到哪 | 进用户态 / 新 panic（记录 `pc` + dSYM 行号）/ 自动复位 |

## 判定

- **A–D 过且进用户态** → prelink 的地址与生命周期都成立，可以补 kpi 伪 kext 条目。
- **A 过但新 panic** → 按 `pc` → dSYM 行号 → 结构偏移继续算对齐；这是第三类问题，
  与地址平移无关。
- **A 不过（54790）** → 守卫没生效（补丁被跳过或 shim 未进树），先查镜像 marker。
