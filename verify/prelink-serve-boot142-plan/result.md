# 第 142 次开机结果（prelink 第 2 段 / 让 OSKext 认 plist）

判决：**A、B 通过；C 未知；D 失败（panic）**。

## 证据来源

ring **没有**本轮内容：`logs/ring-prelink-boot142.txt` 首行仍是 `marbletime=1796562227`
（上一轮 #141），全文件只有这一个身份，也没有 `served for __PRELINK_INFO` 行。
本轮镜像是 `marbletime=1796569381`。

原因：ring 是缓冲写，干净复位时才落盘；本轮在 KLDBootstrap 里就 panic 了，
缓冲没机会 flush，所以 region 上仍是上一轮的内容。
**结论：早 panic 的轮次，console 照片是唯一证据通道，`pull_logs.sh` 会静默给旧数据。**

console（操作者拍摄）：

```
MARBLE PRELINK: plist 3309568 bytes at 0xfffffe38db628000 served for __PRELINK_INFO,__info
panic(cpu 0 caller 0xfffffe0007b240d8): Kernel data abort. at pc 0xfffffe000797a9c4,
      lr 0xfffffe000797a9c4    esr: 0x96000007    far: 0xfffffe0004001158
```

## 逐条

| # | 判据 | 结果 |
|---|---|---|
| A | 0320 映射 + 重绑 | **通过**（console 首行 `18599 pointers rewritten`，且 B 能成立说明 stage 1 已跑） |
| B | 0321 shim 被调用、plist 非空 | **通过**：`3309568 bytes`，与 `out/prelink/prelink.plist` 的 3,309,568 B 精确相等 |
| C | `can't perform kext scan` 消失 | **未知**（无 ring 证据，不能猜） |
| D | 无 panic + 自动复位 | **失败**：Kernel data abort，没有走到 `marblereboot` 的 SYSTEM_RESET |

## 根因：plist 带着 239 条的地址，我们只放了 13 条

`tools/prelink_build.py` 的 plist 生成是"整份照抄 + 正则把所有 `0xfffffff…` 地址挪 delta"：

```python
body = _re.sub(rb"0x(fffffff[0-9a-f]+)", remap, plist.encode("utf-8"))
```

于是 `__PRELINK_INFO` 里 **183+ 条**（原 239 条）全都留着，但 `prelink.bin` 只装了
13 个真 kext 的段。没被放进去的那些，地址落在我们的洞之外：

| 条目 | `_PrelinkExecutableLoadAddr` | 相对 blob 基址 `0xfffffe0004004000` |
|---|---|---|
| `com.apple.kpi.bsd` 等 7 条伪 kext | `0xfffffe0003ffda80` … | 在基址**前面** |
| `mDNSOffloadUserClient-Embedded` | **`0xfffffe0004001140`** | 基址前 `0x2ec0` |

panic 的 `far = 0xfffffe0004001158` = `0x4001140 + 0x18`——正是读
`mDNSOffloadUserClient` 的 mach header 字段（`flags`）时踩空。这条链完全闭合：
**不是 ABI、不是 vtable、不是映射失败，是 plist 里存在没有实体数据的条目。**

## 下一轮要改的两件事

1. `prelink_build.py`：把 `__PRELINK_INFO` 裁成**只含真正被 rehydrate 的条目**；
   7 个 `com.apple.kpi.*` 需要单独决定——它们的 `OSBundleLibraries` 被 13 个 kext 引用，
   若一并裁掉，load 阶段可能报依赖缺失（那是**下一轮的有效信息**，不是失败）。
2. 证据通道：prelink 段目前只有 `printf`（console）。早 panic 时 ring 不落盘，
   建议在 `marble_prelink_setup()` 之前加一条能被 flush 的心跳，或把 shim 的关键行
   改成既写 console 又写 ring 的双写，避免下一轮又只能靠拍照。

## 附带观察

`handshake structure not initialized` 是 panic 之后的次级输出（pmap/握手未初始化），
不作为判据；`esr=0x96000007` = 同 EL 的 data abort，DFSC=0b000111（translation fault, level 3），
与"访问未映射页"一致。
