# 判据表：prelink 区域内指针位移——第 144 次开机

开机前冻结。本轮唯一变量：`prelink.rel` 从 18,599 条扩到 **27,099 条**
（多了 8,500 条"指向 prelink 区内部"的指针，按 `+delta` 改写）。

## 为什么

#143 的 panic：`far=0xfffffff004dfc498`、`x8=0xfffffff004dfc480`——**没平移的 Apple 地址**。
kext 字节是原样拷过来的，里面的指针仍写着 Apple 的 prelink 地址；
工具原先认为"整块刚性平移 ⇒ 区域内指针不用改"，但平移只移动了**目标**，
没有移动**存下来的地址**。这就是 #143 崩的那条。

修法：判定顺序先看内核区间，再看 prelink 区间（Apple 内核 `__TEXT` 紧贴区间上界，
顺序反了会把所有内核指针都当区域指针平移）。
本轮 `in-region shifted 8500, target outside blob 0`。

## 参数

- 内核：本地构建（`20beb42` + 0321 修改），CNTP NOP 在 `0x48b348`，无改动
- 镜像：101,957,632 B，`marbletime=1796571730`
- `prelink.rel` 433,616 B / 27,099 条；`prelink.plist` 2,107,269 B（13 条）；`prelink.bin` 48,136,249 B

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | 映射 + 重绑 | `MARBLE PRELINK: blob 0xfffffe0004004000..0xfffffe0006dec039, 27099 pointers rewritten (slide 0)`——**条数必须是 27099**，且 slide 必须为 0 |
| B | plist | `plist 2107269 bytes ... served for __PRELINK_INFO,__info` |
| C | 不再出现 Apple 地址解引用 | 没有 `far=0xfffffff0…` 的 data abort |
| D | 依赖反馈（预期） | 仍会报 `Library kext com.apple.kpi.* not found` 与 `0xdc00800e`，**这是已知缺口，不算失败**；要看它之后是否继续往下走 |
| E | 走到哪 | 记录最终状态：进用户态 / 另一个 panic / 自动复位 |

## 判定

- **A–D 达成且进了用户态** → prelink 遍历通了，只剩 kpi 伪 kext 缺口；下一轮补条目。
- **A–D 达成但换了新的 panic** → 新 panic 的 `far` 应落在 blob 内（内容是零区或错位），按地址反查是哪个 kext 的哪一段。
- **又出现 `far=0xfffffff0…`** → 还有一类指针没被扫到（例如 `__TEXT_EXEC`/`__LINKEDIT` 段被跳过），需要扩大扫描范围。

## 非判据

- `MARBLE LOG: sync timeout`：bootstrap 阶段 UFS 还没起来，ring 无法落盘，
  这条会稳定出现；早 panic 的证据通道仍然是 console。
- `handshake structure not initialized`：panic 后的次级输出。
