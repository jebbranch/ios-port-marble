# 判据表：整块对齐扫描（覆盖代码段字面量池）——第 145 次开机

开机前冻结。相对 #144 的唯一变量：`prelink.rel` 从 27,099 条改为 **27,356 条**，
来源不再按 kext section 走，而是**对整个 blob 每 8 字节对齐扫一遍**——
因为 #143/#144 崩溃的指针（`far=0xfffffff004dfc498`）位于 `__TEXT_EXEC` 的字面量池里，
section 遍历按设计跳过了代码段。

- 内核：本地构建，未改（`20beb42` + 0321 修改），CNTP NOP `0x48b348`
- 镜像：`marbletime=1796571993`；`prelink.rel` 437,728 B / 27,356 条
  （18,608 内核 + 8,748 区域内）；`prelink.plist` 2,107,269 B（13 条）
- `prelink.bin` 里仍能看到旧 Apple 地址属正常：blob 存原始 kext 字节，
  重写在开机时由 rel 表执行。

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | 映射 + 重绑 | `... 27356 pointers rewritten (slide 0)`，条数必须是 **27356** |
| B | plist | `plist 2107269 bytes ... served` |
| C | 该类 abort 消失 | 没有 `far` 落在 `0xfffffff0…`（Apple 区间）的 data abort |
| D | 依赖缺口（已知，不算失败） | 仍会有 `Library kext com.apple.kpi.* not found` / `0xdc00800e` |
| E | 走到哪 | 记录最终状态：进用户态 / 新 panic（记录 `far` 与归属）/ 自动复位 |

## 判定

- **A–C 过且进用户态** → prelink 遍历与重绑成立；下一轮补 kpi 伪 kext 条目，
  再开 `marblegpu=2` 看 `OSKextLoadKextWithIdentifier("IOGPUFamily")` 的返回值。
- **A–C 过但新 panic** → 新的 `far` 若落在 blob 内，说明还有结构字段语义不对
  （blob 里是另一条 kext 的数据），要按地址反查归属 kext。
- **仍出现 Apple 区间 `far`** → 说明还有地址不是以 8 字节对齐存储，或来自 rel 表之外的路径
  （例如内核用 plist 的 `_PrelinkKmodInfo` 反推），那时要单独查 plist 的 kmod 字段。

## 非判据

- `MARBLE LOG: sync timeout`：bootstrap 阶段 UFS 未起，ring 无法落盘，会稳定出现。
- `handshake structure not initialized`：panic 后的次级输出。
