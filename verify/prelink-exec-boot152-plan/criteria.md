# 判据表：blob 映射补执行权限——第 152 次开机

开机前冻结。唯一变量：`0320` 的 `pmap_enter` 保护位从 `READ|WRITE` 改为
`READ|WRITE|EXECUTE`。

## 为什么

#151 的 panic 不是退化，是**第一次真的执行 kext 代码**：

```
panic(cpu 1 caller 0xfffffe0007b25d50): Kernel instruction fetch abort
  at pc 0xfffffe00048224ec, lr 0xfffffe000798f984
  far: 0xfffffe00048224ec   esr: 0x8600000f
```

`pc` 落在 blob 里（`BLOB+0x81e4ec`）。`esr=0x8600000f`：同 EL 的 instruction abort，
`DFSC=0b001111` = **permission fault, level 3**——不是没映射，是**没有执行权限**。
`0320` 当初只给了 `VM_PROT_READ | VM_PROT_WRITE`。

kpi 伪 kext（#151 的改动）让依赖解析通过，kext 的 symbol handler 才第一次被调用，
于是走进自己的 `__text`——这一步之前从未发生过，所以这个权限位一直没被验证。

## 参数

- 内核：本地重建（`0320` 143 行、`0321` 按新基线重生成），CNTP NOP
- `prelink.plist` 20 条（13 真 + 7 无代码 kpi），2,116,394 B
- `prelink.rel` 27,395 条（内核地址有微小变化，已重算）

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | prelink 一遍 + 条数 | `27395 pointers rewritten (slide 0)`，无 54790 |
| B | plist + kpi | `plist 2116394 bytes ... served`；`library kext ... not found` 0 次 |
| C | **不再指令取指异常** | 没有 `Kernel instruction fetch abort`；没有 `esr: 0x8600000f` |
| D | kext 执行结果 | 记录 `IOGPUFamily` 是否 load、`OSKextLoadKextWithIdentifier` 的返回值变化 |
| E | 走到哪 | 进用户态到 backboardd / 新错误（原文）/ panic |

## 判定

- **A–C 过且进用户态** → kext 代码可执行，prelink 的加载链路完整；下一轮开
  `marblegpu=2` 看 `IOGPUFamily` 的 `start()`。
- **C 过但出现 `data abort` 且 `far` 在 blob 内** → kext 自己的数据引用越界（我们的
  rebind 少了一条），按 `far` 反查是哪个 kext 的哪个偏移。
- **仍有取指异常** → 保护位没生效（检查 0320 是否被跳、镜像里 `VM_PROT_EXECUTE`
  是否在），或内核在别处把这段重新保护成 RO。

## 非判据

- `MARBLE LOG: sync timeout`、`ml_static_mfree` 探针（不应出现）、
  `kpi.*` 的 `incompatible version`（若出现则单独处理）。
