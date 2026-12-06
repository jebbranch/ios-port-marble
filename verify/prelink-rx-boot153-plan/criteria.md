# 判据表：先写后 protect 成 RX——第 153 次开机

开机前冻结。相对 #152 唯一变量：`0320` 不再用 `pmap_enter` 带 EXEC，
改为 **先 `READ|WRITE` 映射 → 写完全部重定位 → `pmap_protect` 成 `READ|EXECUTE`**。

## 为什么

#152 直接撞内核策略：

```
panic(cpu 0 caller 0xfffffe0007b225b4): pmap_enter_options():
  attempt to add executable mapping to kernel_pmap @pmap.c:5884
```

`osfmk/arm/pmap/pmap.c:5884`：

```c
if ((prot & VM_PROT_EXECUTE) && (pmap == kernel_pmap)) {
        panic("pmap_enter_options(): attempt to add executable mapping to kernel_pmap");
}
```

这是内核的 W^X 策略，没有开关。但**同一个文件里只有这一处**这样的检查——
`pmap_protect()` 没有。所以顺序改成：RW 映射 → 写重定位 → protect 成 RX。
这样既不留下 RWX 页，也不触发 `pmap_enter` 的 panic。

## 参数

- 内核：本地重建（`0320` 153 行、`0321` 按新基线重生成），CNTP NOP
- `prelink.plist` 20 条（13 真 + 7 无代码 kpi），2,116,394 B；`rel` 27,395 条

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | prelink 一遍 | `27395 pointers rewritten (slide 0)`，无 54790 |
| B | plist + kpi | `plist 2116394 bytes ... served`；`library kext ... not found` 0 次 |
| C | **protect 生效** | 没有 `pmap_enter_options(): attempt to add executable mapping`；没有 `instruction fetch abort` |
| D | kext 执行 | 记录 `IOGPUFamily` 是否 load / 是否有 `start()` 阶段输出 |
| E | 走到哪 | backboardd / 新错误原文 / panic |

## 判定

- **A–C 过且进用户态** → kext 代码真的能跑了，prelink 的加载链路完整。
- **C 过但仍有数据类 panic** → kext 自身数据引用问题，按 `far` 反查归属。
- **出现 `zone_spans_ro_va` 或 KTRR 相关 panic** → 说明这段 VA 被别的机制保护，
  需要改到 boot 早期（`arm_vm_init`）建立映射，而不是运行期。

## 非判据

- `MARBLE LOG: sync timeout`；`ml_static_mfree` 探针（不应出现）。
