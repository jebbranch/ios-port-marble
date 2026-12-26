# 0416 MP_ASSIGN ABI 与边界

## 范围

0416 加入一个由 `marblemodemassign=1` 显式开启的共享内存授权步骤。它只测试 AP 向
TrustZone 请求把动态交接区中的 2.5 MiB RMTFS 候选地址授权给 HLOS 和 MSS_MSA。
它不启动 RMTFS 服务、不读写 NV 分区，也不宣告 QMI、SIM、射频或入网可用。

0415 每次运行时从完整复制到高地址的 payload segment 回收 0x290000 字节，低端
64 KiB 留给 AP 控制信息。0416 计划使用如下子区间。

| 低地址相对偏移 | 长度 | 用途 |
| --- | ---: | --- |
| `+0x0000` | `0x2000` | PAS metadata |
| `+0x2000` | 64 bytes | shim 交接记录 |
| `+0x4000` | `0x100` | 0416 MP_ASSIGN 参数 arena |
| `+0x10000` | `0x280000` | 共享区候选 |
| `+0x290000` | — | 交接区末端 |

基址必须来自 0415 交接记录，并满足 `0xa8000000..0xb5d70000`、64 KiB 对齐。
测试用地址 `0xa8e10000` 只供主机测试使用，驱动不把它作为硬件地址常量。

## ABI 来源

已存在的只读参考仓库固定在
[`Xiaomi_Kernel_OpenSource` commit `48952ed36228217531482b39d5bef13e7fd808ec`](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/tree/48952ed36228217531482b39d5bef13e7fd808ec)。
该提交的 `drivers/firmware/qcom_scm.c` 有如下事实。

- `qcom_scm_assign_mem()` 在 1232 行起构造 source VMID、map descriptor 和两个
  destination permission entries。临时区长度分别按 64 字节向上取整，三块依次排列。
- `__qcom_scm_assign_mem()` 在 1193 行起选择 MP service `0x0c`、command `0x16`，
  标记 7 个参数的只读指针和值。OWNER 是 `ARM_SMCCC_OWNER_SIP`。
- `include/linux/qcom_scm.h` 第 44–55 行给出 24-byte permission entry 与 16-byte
  map descriptor。第 64–72 行定义 HLOS VMID `3`、MSS_MSA VMID `15` 和 RW 权限 `6`。
- `drivers/firmware/qcom_scm-smc.c` 的 `__scm_smc_call()` 把前三项放进 x2、x3、x4，
  将超出四个寄存器参数的 LE64 项写入扩展块，并把扩展块物理地址传入 x5。默认扩展
  区为 7 个 LE64。若 Linux 的 QTEE bridge 已启用，该 Linux 实现会从其 bridge pool
  分配扩展区。0416 的直接低 RAM 参数区尚未通过本机 TrustZone 验证。
- `drivers/uio/msm_sharedmem/msm_sharedmem.c` 的 RMTFS client id `1` 把 HLOS 与
  MSS_MSA 都设为 RW。该 DT resource 的物理地址为 0 时，Linux 会动态分配共享区，
  所以 `reg = <0x00 0x280000>` 是长度而不是 PA 0。

本机 live DT 参考 `firmware/inputs/marble_live.dts` 第 460–462 行含
`qcom,tee-shared-memory-bridge` 节点，第 11257–11262 行含 RMTFS client 1 的
2.5 MiB 动态资源声明。存在节点不证明当前 XNU 调用需要或拥有 Linux QTEE bridge
pool。这是设备侧剩余的不确定条件之一。

## 0416 编码

`FNID=0x42000c16`，`ARGINFO=0x1117`。七项参数如下。

| 参数 | 内容 | 传递位置 |
| ---: | --- | --- |
| 0 | map descriptor PA | x2 |
| 1 | descriptor bytes `16` | x3 |
| 2 | source VMID list PA | x4 |
| 3 | source VMID list bytes `4` | 扩展 LE64[0] |
| 4 | destination permission array PA | 扩展 LE64[1] |
| 5 | destination array bytes `48` | 扩展 LE64[2] |
| 6 | reserved zero | 扩展 LE64[3] |

低区参数 arena 使用四个独立 64-byte block，排列与厂商分配例子相同。

| arena 偏移 | 内容 |
| ---: | --- |
| `+0x00` | source VMID `3`，剩余字节清零 |
| `+0x40` | map descriptor，PA=`low+0x10000`，size=`0x280000` |
| `+0x80` | 两项 24-byte destination。HLOS `3/RW`、MSS_MSA `15/RW` |
| `+0xc0` | 7 个扩展 LE64 参数，首四项为 `4, low+0x4080, 48, 0` |
| `+0x100` | arena 末端 |

扩展参数的高 24 字节及其余保留区全为零。调用前将整块参数写入低 RAM、重新读取、
逐字节检查后才会发 SMC。MP_ASSIGN 使用独立通用 FNID 调用与已有 PAS SMC helper
分开。返回值必须同时满足 x0=0、x1=0。x0=1 只续传 A6 token，不重新开始调用。
EBUSY 则从原始 FNID 重试前先把 A6 清零，仿照厂商 wrapper 为每次新调用创建
fresh-token 状态。

## 失败与生命周期

- 参数写入、读回或校验失败时，不调用 SMC，不开始 PAS。
- SMC 一旦开始，结果无论成败都不再触碰被授权候选共享区。失败路径也拒绝 PAS。
- 成功后也不由本轮添加 revoke 或复用逻辑。候选仍属于 AP handoff 区，并授权给
  HLOS 与 MSS_MSA。后续 PAS 成败不改变此规则。
- QMI ALLOC_BUFF 尚未接入 RMTFS。0416 只记录共享内存授权结果。
- 设备不在本轮离线验证范围内。需要一次 RAM boot 才能确认 FNID、扩展区可见性以及
  返回码。该设备试验仍需先通知用户。

## 主机验证

`tools/test_marble_modem_mp_assign.py` 使用 strict Clang 与 ASan/UBSan 检查布局、边界、
保留字节和每一个 arena byte 的单点变异拒绝。
`tools/test_marble_modem_mp_assign_glue.py` 还验证物理写入和读回、x2–x5、A6 续传、
EBUSY 重试、x0/x1 失败以及参数不完整时的 fail-closed 行为。
`tools/test_marble_modem_lifecycle.py` 验证可选 gate 开启、拒绝 PAS99、调用排序和
授权失败时不进入 PAS INIT。
