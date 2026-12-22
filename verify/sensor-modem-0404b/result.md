# 0404 PAS-init-only round 2 — 判决：TrustZone 接受了 MPSS metadata（PAS_INIT_IMAGE ret=0）

- 镜像：`out/pas-init-0404b-ci535/shim-build/shim-xnu.img`，160,505,856 B，
  SHA-256 `dbb61062c80df9025eb7964028e6adfe90534d3286964b63ec96b025e201b96f`
- CI：#535（run 51015305762，commit `eec45dc` "modem: place PAS probe where boot actually reaches it"）
- 内核：raw `cc0f8761…`（17,663,312 B）＝发布 digest，patched `8f91f267…`，CNTP 唯一偏移 `0x490388`
- payload 148,857,952 B / SHA `b81f9cc5…`，RAMDisk 131,802,376 B / SHA `3e6e75be…`，57 entries，
  `modem.mdt` 6,364 B / SHA `627526bd…`，hash piece `modem.b31`
- boot line 283 B（`marblemodempas=1`、`marbletime=1797975600`、`marblereboot=1`）
- 上机：`SERIAL=2aa26095 scripts/boot_one.sh … modem-pas-0404b-ci535`，一次 `fastboot boot`（17:36 local）
- ring：`logs/ring-modem-pas-0404b-ci535.txt`，2,178 行，`marbletime=1797975600`（身份核对通过）

## 判决（按 `criteria.md`，判据在开机前已 commit）

| 判据 | 结果 |
|---|---|
| 1 CALLED：恰好一条 begin | **1 条**，通过 |
| 2 INPUTS：出现 init 行或明确输入错误 | 出现 init 行，通过 |
| 3 INIT `ret=0 r1=0` ⇒ 必须有 shutdown 行 | 有，通过 |
| 4 SAFETY：无 XPU/abort/SMMU fault，ring 以 `PSCI SYSTEM_RESET` 结尾 | 通过（`panic` 两处命中的是第 50-51 行每轮都有的 `gPanicBase is still not initialized` 噪声） |
| 5 IDENTITY：`marbletime` 与构建一致 | 通过 |
| 6 无持久写 | 通过（仅 `fastboot boot` 与本轮 ring 块） |

## 实际证据（ring 第 170-172 行，连续三条）

```
MARBLE MODEM PASQ0404: begin pas=4 meta=0xf5000000
MARBLE MODEM PASQ0404: init ret=0 r1=0 r2=0
MARBLE MODEM PASQ0404: shutdown ret=0 r1=0 r2=0
```

探针完整走完：找到 RAMDisk blob → 校验 `modem.mdt` 的 ELF32 头/程序头（`ehdr.phnum`、`phentsize`、
`phoff` 边界全过）→ 定位 hash 段（`modem.b31`）→ 把 6,364 B 的 ehdr+phdrs 与 hash 拷到
`0xf5000000` → `dsb sy` → `PAS_INIT_IMAGE(PAS 4)`。中间没有出现任何一条失败分支
（`no RAMDisk blob` / `bad blob` / `bad modem.mdt` / `metadata invalid` / `hash piece missing` / `metadata copy failed`）。

## 同轮阳性对照：这套返回码约定真的会报成功

同一个内核、同一次开机、同一个 `sa_scm_retry64` 包装，ADSP 的 PAS 1 生命周期打印的是

```
1781: MARBLE ADSP: pas_init_image -> 0x0 (r1=0x0 r2=0x0)
1782: MARBLE ADSP: pas_mem_setup -> 0x0 (r1=0x0 r2=0x0)
1815: MARBLE ADSP: pas_auth_and_reset -> 0x0 (r1=0x0 r2=0x0)
```

而 ADSP 这条线在本轮是有下文的：`adsp2.b01…bNN` 全部载入、ADSP 控制面起来。所以 `ret=0` 在
这个约定下就是「TrustZone 接受了」；它不是包装函数吞掉错误后的假 0。

## 与 12-21 旧结论的冲突，以及哪一条被推翻

12-21 的只读 PAS 查询用标准 SMC64 INFO（`0x42000601`）拿到 `x0=0, x1=0`，当时记成
「TZ 拒绝 PAS 4 与 12」。这一轮说明那个推论**不成立**：那条 INFO 是
`PAS_IS_SUPPORTED`/version 查询，`x1=0` 只表示「不报告版本/不声明支持」，它既不是
INIT 的返回值，也不能推出 INIT 会被拒绝。实测 INIT 返回 0。

修正后的说法：**MPSS（PAS 4）的 `PAS_INIT_IMAGE` 被 TrustZone 接受**。旧的
「TZ 直接拒绝 PAS 4」不该再作为前提使用。

## 这一轮**没有**证明什么（不要外推）

- 没有 `PAS_MEM_SETUP`、没有 `PAS_AUTH_AND_RESET`、没有载入任何 MPSS segment；
- 成功 INIT 后立刻 `PAS_SHUTDOWN`，所以 MPSS 核从未启动，没有 SMEM/SMP2P 握手、没有 GLINK/QRTR/QMI；
- 因此「基带出信号」离这里还有：segment load → mem_setup → auth_and_reset → MPSS 起 → SMEM/SMP2P → QMI 建连；
- `0xf5000000` 的 ownership 仍未证明（`ownership_proven=false`）。本轮新增的唯一相关事实是：
  TrustZone 读到的确实是我们写进去的那份 metadata —— 拷进去的内容它能校验通过，说明这次写入在设备上生效了。

## 下一轮的单变量候选

1. **先证伪通道**（最便宜）：把 boot 参数里的 PAS id 变成可注入（`marblemodempas=<id>`），
   用 `marblemodempas=99` 开一次机，期望 INIT 返回非 0。若 99 也返回 0，则说明返回码通道不可信，
   本轮结论要重新评估 —— 这一步应当先做。
2. 再做 `PAS_MEM_SETUP` + `PAS_AUTH_AND_RESET`（PAS 4），region 用 ADT 里的 `mpss` 区间；
   这需要先解决低 PA ownership 证明，或明确写成「已知风险的单次诊断」。
