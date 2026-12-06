# 判据表：blob 区间放行 W^X——第 155 次开机

开机前冻结。相对 #154 两个变量（同一假设，一起上）：

1. `0320` 回到 `READ|WRITE|EXECUTE` 一次映射（不再先 RW 再 protect）。
2. 新增 `0324`：`pmap_enter_options` 的 kernel_pmap W^X panic 对
   `marble_prelink_owns(v)` 放行。

## 为什么

#154 用 `pmap_protect(RX)` 绕过了 `pmap_enter` 的策略检查，但撞上另一个事实：

```
panic(cpu 0 caller 0xfffffe0007b25d68): Unexpected fault in kernel static region
  pc 0xfffffe0007977610  x8 0xfffffe0006c3e8c0  far 0xfffffe0006c3e95c
  esr: 0x9600004f
```

`esr=0x9600004f` 的 bit[6]=1，是 **write** fault（permission）。`x8` 正是 plist 第一个
`_PrelinkKmodInfo`（`0x6c3e8c0`）。也就是说 kext 加载时内核仍要**写**它的数据结构
（kmod_info、类注册、`__DATA_CONST` 修补），而我们把整段设成了只读。

所以这段必须同时可写可执行。Apple 的布局里 `__TEXT_EXEC` 与 `__DATA` 是不同页，
各自 RO/RW；我们只有一段，只能 RWX。内核 `pmap.c:5884` 的检查是**软件策略**，
没有开关——所以给它一个按地址判定的小口子，仅覆盖 prelink 保留空洞。

## 参数

- 内核：本地重建（`0320` 142 行 RWX、`0321` 按新基线重生成、`0324`），CNTP NOP
- `prelink.plist` 20 条 / 2,116,394 B；`rel` 27,395 条

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | prelink 一遍 | `27395 pointers rewritten (slide 0)` |
| B | plist + kpi | `plist 2116394 bytes ... served`；`not found` 0 次 |
| C | 无 pmap panic | 没有 `attempt to add executable mapping`、没有 `pmap_protect_options()` |
| D | kext 代码可执行且可写 | 没有 `instruction fetch abort`、没有 kernel static region 的 permission fault |
| E | 走到哪 | backboardd / 新错误 / panic（记录 `pc`+dSYM 行号） |

## 判定

- **A–D 过且进用户态** → kext 代码真的跑起来了，阶段 1 收工，进阶段 2。
- **D 出现新的 permission fault** → `marble_prelink_owns` 的区间边界与实际映射不符
  （空洞上界写死在 `0xfffffe0007004000`），按 `far` 核对。
- **出现 zone/KTRR 相关 panic** → 这段 VA 另有保护，需要改到 `arm_vm_init` 建映射。

## 非判据

- `MARBLE LOG: sync timeout`；`ml_static_mfree` 探针（不应出现）。
