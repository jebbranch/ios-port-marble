# 0404c — PAS id 注入：阴性对照（99）与复现（4）

round 2（`verify/sensor-modem-0404b/result.md`）拿到 `init ret=0 r1=0 r2=0`，
结论是 TrustZone 接受了 MPSS（PAS 4）的 `PAS_INIT_IMAGE`。这个 `0` 的可信度取决于一件事：
**这条返回码通道到底会不会报错**。本轮就是来证伪它的。

## 单变量

`marble_modem_pas_probe()` 不再硬编码 PAS 4，改为把 boot 参数 `marblemodempas=<id>` 的值本身当 PAS id
（`PE_parse_boot_argn("marblemodempas", &pas, sizeof(pas))`，`pas <= 0` 时关闭）。
其余一切不变：同一份 CI 内核、同一份固件 blob、同一份 ADT、同一条 boot line 的其余部分、
同一段 INIT → SHUTDOWN 序列。

因此本轮两个镜像的内核、payload、RAMDisk、boot line 结构完全相同，**唯一差别是 boot line 里
`marblemodempas=` 的值**（以及 `marbletime` 身份戳）。

## 两个镜像

| | 镜像 A（阴性对照） | 镜像 B（复现） |
|---|---|---|
| `marblemodempas=` | `99` | `4` |
| `marbletime=` | `1797978000` | `1797978001` |
| 期望 `begin pas=` | `99` | `4` |
| 期望 `init ret=` | **非 0** | `0`（`r1=0`） |
| 期望 shutdown | **不出现**（只有 `ret==0 && r1==0` 才调用） | 出现且 `ret=0` |

## 判据（开机前固定，事后不改）

对每个镜像分别判：

1. **CALLED**：恰好一条 `MARBLE MODEM PASQ0404: begin pas=<期望值> meta=0xf5000000`。
   值不等于期望 ⇒ 注入没生效（或 boot line 没进 payload），该镜像作废并记录原因。
2. **CHANNEL**：出现 `MARBLE MODEM PASQ0404: init ret=… r1=… r2=…`。
3. **A 判据（证伪）**：A 的 `init ret` **不得为 0**。若 A 也返回 0 ⇒ 返回码通道不可区分，
   round 2 的「TrustZone 接受 MPSS metadata」必须重新评估，并在文档里明确撤回。
4. **B 判据（复现）**：B 的 `init ret=0 r1=0`，且随后有 `shutdown ret=0`。这与 round 2 一致，
   证明「改成注入形式」没有改变行为。
5. **SAFETY**：两条 ring 里都没有 `XPU` / `abort` / `SMMU fault`；以 `PSCI SYSTEM_RESET` 结尾；
   设备回到 Android/recovery。只有 `fastboot boot`，无持久写。
6. **IDENTITY**：各自 `grep -m1 -o "marbletime=[0-9]*"` 等于对应构建的 `marbletime`，
   label 分别是 `modem-pas-0404c-a99` 与 `modem-pas-0404c-b4`。

## 已知风险（沿用 round 2，未变）

`ownership_proven=false`：`0xf5000000` 仍是 Android CMA 观察值。本轮不做 mem_setup、不做 auth/reset、
不载入 segment，所以即使 A 报错也不会把 MPSS 拉起来；成功路径依旧立刻 SHUTDOWN。

modem 预算：本轮两次开机计 **4/500**。
