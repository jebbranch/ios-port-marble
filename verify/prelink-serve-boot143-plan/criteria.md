# 判据表：prelink 第 2 段重试（plist 已裁剪）——第 143 次开机

开机前冻结。本轮两个变量，其余与 #142 相同：

1. `prelink.plist` 从 **239 条裁到 13 条**（只留真正放进 `prelink.bin` 的 kext），
   地址全部解析成功（`0 addresses left alone`），大小 3,309,568 → **2,107,269 B**。
2. 0321 在返回合成 section 之前调 `marble_log_sync()`：若之后立刻 panic，
   ring 也会被刷到盘上（#142 就是没刷，导致零证据）。

- 内核：本地构建（`20beb42` + 本轮 0321 修改），`xnu_target=ios`，CNTP_CTL NOP 在 `0x48b348`（恰好 1 处）
- 镜像：`images/shim-iosroot-adsp.img`，101,818,368 B，`marbletime=1796571333`
- `prelink.bin` 48,136,249 B / `prelink.rel` 297,616 B（18,599 条）/ `prelink.plist` 2,107,269 B

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | 0320 映射 + 重绑 | `MARBLE PRELINK: blob 0xfffffe0004004000..0xfffffe0006dec039, 18599 pointers rewritten` |
| B | 0321 喂裁剪后的 plist | `MARBLE PRELINK: plist 2107269 bytes at 0x… served for __PRELINK_INFO,__info`（大小必须等于 2,107,269，不是上一轮的 3,309,568） |
| C | ring 因 sync 而落盘 | ring 首行身份 = `marbletime=1796571333`，且包含 A、B 两行（#142 是空的） |
| D | 不再踩未放置的条目 | 没有 `far` 落在 blob 之外的 data abort；`can't perform kext scan` 消失 |
| E | 依赖闭包的真实反馈 | 若 OSKext 因缺 `com.apple.kpi.*` 而拒绝加载，必须记录它点名的库名——这是**有效信息**，不算失败 |

## 判定

- **A–D 全过、E 出现点名的缺失库** → plist 裁剪生效；下一轮补 7 个 kpi 伪 kext 的条目（需要给它们准备实体）。
- **A–D 全过且 kext 真的开始 load** → 直接进入 vtable/ABI 阶段，看 `IOGPUFamily` 的加载错误。
- **仍在 blob 之外踩空** → 说明还有条目指向未放置区域，本轮 ring 已能提供地址，按 `far` 反查是哪条。
- **ring 仍然没落盘** → `marble_log_sync()` 在 bootstrap 早期不可用，那时早 panic 只能靠 console，需要在更早的点初始化日志通道。

## 非判据

- `0xdc008011` 仍不出现：本轮没有 `marblegpu=2`。
- `handshake structure not initialized`：panic 后的次级输出。
- 缺 `com.apple.kpi.*` 的抱怨本身不是失败判据，要看它是否继续往下走。
