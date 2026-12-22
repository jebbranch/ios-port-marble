# 0404 PAS-init-only round 1 — 判决：探针没有被调用

- 镜像：`out/pas-init-0404-ci534/shim-build/shim-xnu.img`（160,501,760 B）
- CI：#534（run 51004012491，commit `bf660f2`），内核 CAM 内核 raw 与 patched 均与发布资产一致
- boot line：283 B，含 `marblemodempas=1`、`marbletime=1797964800`、`marblereboot=1`，无 `marblecfg`
- 上机：`SERIAL=2aa26095 scripts/boot_one.sh … modem-pas-0404-ci534`，一次 `fastboot boot`
- ring：`logs/ring-modem-pas-0404-ci534.txt`，2,207 行，`marbletime=1797964800`（身份核对通过）

## 判决（按 `criteria.md`）

| 判据 | 结果 |
|---|---|
| 1 CALLED：恰好一条 `PASQ0404: begin …` | **0 条** ⇒ 未通过 |
| 2 INPUTS | 无输入错误行（探针根本没跑到） |
| 3 INIT / SHUTDOWN | 无 |
| 4 SAFETY | 无 XPU/abort/SMMU fault，ring 以 `PSCI SYSTEM_RESET` 结尾 |
| 5 IDENTITY | 通过 |
| 6 无持久写 | 通过（只有 `fastboot boot` 与本轮 ring 块写） |

## 为什么没被调用（证据，不是猜测）

- 第 161 行 `MARBLE FIXED1: profile=m1-fixed cpus=8 serial=3 … audioinstall=1 …` ⇒ `marble_log_config()` 被进入。
- `grep -c "MARBLE CFG1:"` = **0** ⇒ 该函数在 `if (!PE_parse_boot_arg_str("marblecfg", profile, sizeof(profile))) return;`（`bsd/dev/marble_ufs.c`，0401 重放树里是第 900-902 行）处提前返回。
- 探针的调用点当时放在这个 `return` **之后**的函数尾部，所以整轮一次都没执行。
- 同一版本 `marble_log_config()` 在 `marblecfg` 存在时才会打印 `CFG1`，本轮 boot line 没有该参数，行为与代码一致。

结论：这是**调用点被门挡住的实现缺陷**，不是 TrustZone 拒绝。四舍五入等于本轮没有对 MPSS 做任何 PAS 调用。

## 后续

单变量修改：把 `marble_modem_pas_probe()` 移到 `marble_log_start()` 里 `marble_log_config();` 之后。
理由是可证伪的：每份 ring 都是紧随其后 `kernel_thread_start(marble_log_thread, …)` 起的线程写出来的，
所以任何产出 ring 的开机都必然执行到该行。见 `verify/sensor-modem-0404b/`。
