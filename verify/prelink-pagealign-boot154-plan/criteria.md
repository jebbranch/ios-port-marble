# 判据表：protect 区间页对齐——第 154 次开机

开机前冻结。相对 #153 唯一变量：`pmap_protect` 的 `end` 由
`hdr->base + hdr->span`（48,136,249 字节，非页对齐）改为**向上取整到 16 KB**。

## 为什么

#153：

```
panic(cpu 0 caller 0xfffffe000746b0f0): pmap_protect_options() pmap 0xfffffe0007c31720
  start 0xfffffe0004004000 end 0xfffffe0006dec039 @pmap.c:5410
```

`osfmk/arm/pmap/pmap.c:5407`：

```c
if ((b | e) & pt_attr_leaf_offmask(pt_attr)) {
        panic("pmap_protect_options() pmap %p start 0x%llx end 0x%llx", ...);
}
```

`0x6dec039` 不是 16 KB 边界（span = 0x2DE8039）。blob 的最后一页只用到一部分，
所以 `end` 要 `(base + span + PAGE_SIZE - 1) & ~(PAGE_SIZE - 1)`。
`start` 一直是页对齐的（`BLOB_BASE = 0xfffffe0004004000`）。

## 参数

- 内核：本地重建（`0320` 158 行、`0321` 按新基线重生成），CNTP NOP
- `prelink.plist` 20 条 / 2,116,394 B；`rel` 27,395 条

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | prelink 一遍 | `27395 pointers rewritten (slide 0)` |
| B | plist + kpi | `plist 2116394 bytes ... served`；`not found` 0 次 |
| C | **保护区间不再报错** | 没有 `pmap_protect_options()` panic |
| D | **kext 代码可执行** | 没有 `instruction fetch abort`；记录 `IOGPUFamily` 是否出现 |
| E | 走到哪 | backboardd / 新错误 / panic |

## 判定

- **A–D 过且进用户态** → kext 代码真正跑起来了。阶段 1 收工，进阶段 2
  （kext 的符号/ABI）。
- **出现 `data abort` 且 `far` 在 blob 内** → kext 数据引用问题，按 `far` 反查。
- **出现 `zone_spans_ro_va` / KTRR 相关** → 这段 VA 受别的保护，需改到
  `arm_vm_init` 建映射。

## 非判据

- `MARBLE LOG: sync timeout`；`ml_static_mfree` 探针（不应出现）。
