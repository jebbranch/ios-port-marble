# 判据表：prelink 第 2 段（把 plist 递给 OSKext）——第 142 次开机

开机前冻结。一个语义变量：`marbleprelink=1` 让 0321 的 shim 生效。
本轮**不**开 GPU（无 `marblegpu=2`），所以任何 GPU 钩子输出都不在本判据内。

- 内核：`kernel-ios` release，commit `20beb42`（`#389`），`fetch_kernel.sh` 取回后 CNTP_CTL NOP 1 处（`0x48c348`）
- 镜像：`images/shim-iosroot-adsp.img`，103,002,112 B，cmdline 427 字符（上限 590）
- 身份：`marbletime=1796569381`
- 复位：`marblereboot=1`（默认就在 cmdline 里）→ 预计 ~2.5 分钟 PSCI SYSTEM_RESET 回 Android

## 判据（逐条，先定死）

| # | 判据 | 通过条件 |
|---|---|---|
| A | 第 1 段仍在：0320 映射 + 重绑 | ring 出现 `MARBLE PRELINK: blob 0xfffffe0004004000..` 且 `18599 pointers rewritten` |
| B | 第 2 段生效：0321 shim 被调用 | ring 出现 `MARBLE PRELINK: plist <N> bytes at 0x… served for __PRELINK_INFO,__info`，**N > 0**（plist 3,309,568 B 量级） |
| C | OSKext 认这份数据 | ring 中 `can't perform kext scan: no kext summary` **消失** |
| D | 没有新 panic | ring 无 `panic`；且自动复位发生（`marbletime` 对得上、total 前进） |

## 判定

- **A+B+C+D 全过** → OSKext 侧 prelink 通了，下一步直接看 `OSKextLoadKextWithIdentifier("com.apple.iokit.IOGPUFamily")` 的返回值（需要 `marblegpu=2` 那一轮）。
- **A+B 过、C 不过** → shim 被调用但 OSKext 仍认为没 prelink：查 `getsectbynamefromheader` 的 size 语义与调用顺序（我们是在 `readStartupExtensions` 里替换，`OSKext::initialize` 可能更早）。
- **A+B 过、出现 panic** → kext 真的被 load 了，vtable/ABI 问题开始暴露——这本身是前进，记录 panic 的 pc/lr 与 kext 名。
- **B 不过但 A 过** → 0321 没生效（`PE_parse_boot_argn` 没读到、或 provider 没给出 `prelink.plist`），看是否打印 `no prelink.plist in the RAMDisk`。

## 非判据（避免误读）

- `0xdc008011` 本轮**不出现也无意义**：没开 `marblegpu=2`，没人调 `OSKextLoadKextWithIdentifier`。
- ring 里 `kernelmanagerd is active` 之类是 OSKext 子系统本就有的输出，不能当"kext 已加载"。
- 长度/字节数匹配不是证据：plist 大小要按本轮的 3,309,568 对。
