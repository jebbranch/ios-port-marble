# 判据表：4 字节对齐扫描（kmod_info.address 在偏移 156）——第 146 次开机

开机前冻结。相对 #145 唯一变量：扫描步长 8 → **4**，`prelink.rel` 27,356 → **27,395 条**。

## 为什么

三次 panic 完全同址：`pc=0xfffffe000797b1d0`（`OSKext::removeKext` → `isInFileset()`），
`x8=0xfffffff004dfc480`、`far=x8+24`。用 dSYM 对到 `OSKext.cpp:4506`，
再读实现：

```cpp
if (kmod_info->address && kernel_mach_header_is_in_fileset((kernel_mach_header_t *)kmod_info->address))
```

`kernel_mach_header_is_in_fileset` 读的是 `mh->flags`（+0x18=24，`MH_FILESET=0x80000000`），
与 `ldr w8,[x8,#24]` / `tbnz w8,#31` 完全对上。也就是说 **`kmod_info->address` 仍是 Apple 地址**。

`kmod_info_t` 是 `#pragma pack(4)`：`next`(0) `info_version`(8) `id`(12) `name[64]`(16)
`version[64]`(80) `reference_count`(144) `reference_list`(148) **`address`(156)**。
156 是 4 的倍数但不是 8 的倍数 ⇒ 8 字节扫描只能看到它的两半，永远改不到它。

本轮把扫描改成 4 字节步长；4 字节偏移只在相邻 8 字节窗口都没命中时才采纳，避免重叠改写。
命中两条：`0x2deb8`（8 对齐）与 `0x2c3d29c`（4 对齐，之前漏的正是这条）。

## 参数

- 内核：本地构建，未改；CNTP NOP `0x48b348`
- 镜像：`marbletime=1796572312`；`prelink.rel` 438,352 B / 27,395 条
  （18,608 内核 + 8,787 区域内）；`prelink.plist` 2,107,269 B（13 条）

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | 重绑条数 | `... 27395 pointers rewritten (slide 0)` |
| B | plist | `plist 2107269 bytes ... served` |
| C | `isInFileset` 不再踩空 | 没有 `far` 落在 `0xfffffff0…` 的 data abort |
| D | 依赖缺口（已知） | `com.apple.kpi.* not found` / `0xdc00800e` 仍会出现，不算失败 |
| E | 走到哪 | 进用户态 / 新 panic（记录 `far` 与归属）/ 自动复位 |

## 判定

- **A–C 过且进用户态** → prelink 的地址语义成立。下一步补 kpi 伪 kext 条目，
  再开 `marblegpu=2` 验 `IOGPUFamily`。
- **A–C 过但新 panic** → 若 `far` 落在 blob 内，说明还有结构字段被当指针读了；
  按 `pc` → dSYM 行号 → 结构偏移复算对齐。
- **仍踩 Apple 地址** → 说明还有指针存在非 4 对齐位置（例如 packed struct 的尾部），
  那时改成逐字节扫描 + 值域白名单。
