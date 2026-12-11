# Adreno 725 SMMU 周期性故障 — 带路径与代码位置的完整说明（给 Codex）

> 说明：本文档包含本机绝对路径，便于直接打开对应文件核查。所有结论都来自实际开机日志，不是推测。

## 0. 项目与关键路径

| 用途 | 路径 |
| --- | --- |
| 项目根（脚本、文档、日志、镜像） | `/Users/huxiaoshi/Desktop/marble-ios/work/xnu-gh` |
| 内核源码 + 驱动（实际编译的树） | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10/dxb/xnu` |
| Adreno 驱动目录 | `<上>/iokit/Kernel/arm/MarbleGpu` |
| SMMU kit | `<上>/ArmSmmu4K` |
| 构建脚本（本地复刻 CI） | `/Users/huxiaoshi/WorkBuddy/2026-12-06-21-48-18/.workbuddy/tmp/build_local.sh` |
| 打包镜像 | `<项目>/scripts/mkimage.sh` |
| 开机 + 拉日志 | `<项目>/scripts/boot_one.sh`、`<项目>/scripts/pull_logs.sh` |
| 开机日志（本次全部证据） | `<项目>/logs/ring-metal-boot3{13..44}.txt` |
| 构建/镜像/开机日志（已归档并 gzip） | `<项目>/logs/build-20261209/`（`kbuild3xx.log.gz`、`mkimg3xx.log.gz`、`boot3xx.log.gz`） |
| 镜像（只保留最近两版，其余可重建） | `<项目>/images/diag-metal343.img`、`diag-metal344.img`、`shim-iosroot-adsp.img` |
| 内核源码保险快照（含今晚全部改动） | `<项目>/xnu/wip-20261209/MarbleGpu-20261209-latest.tgz` |
| 已有中文全历程 | `<项目>/docs/blocker-2026-12-09-fullstory-cn.md` |
| 时间线总文档 | `<项目>/docs/chronology.md`（末尾有 2026-12-09 全节） |
| 参考实现（同族设备移植，已克隆到项目内） | `<项目>/refs/alioth-20261209` |
| 设备序列号 | `2aa26095`（fastboot/adb） |

## 1. 关键代码位置（构建树内）

| 文件 | 行 | 内容 |
| --- | --- | --- |
| `MarbleGpu/Adreno740/NativeAdrenoVm.cpp` | 203 | `NativeAdrenoVm::fail()`：故障处理入口（就地恢复、快照、扫描） |
| 同上 | 218–235 | 故障时对 SMMU context bank 的**原始快照**：FSR `0x58`、FAR `0x60/0x64`、FSYNR0 `0x68`、TTBR0 `0x20/0x24`、CONTEXTIDR `0x34` |
| 同上 | 32 | `NativeAdrenoOwnerCheck()`：按**硬件 ASID** 查全局映射表 |
| 同上 | 58 | `NativeAdrenoVm::scanContentsForFault()`：在可见 BO 内容里找故障地址 |
| `MarbleGpu/Adreno740/NativeAdrenoSubmit.cpp` | 409 | `NativeAdrenoScanIb()`：扫 IB + 跟随 `[addr_lo,addr_hi,count]` 包（覆盖状态组） |
| 同上 | 484 | `NativeAdrenoCpPosDump()`：用 CP IB 基址 + 剩余长度定位 |
| `MarbleGpu/Adreno740/NativeAdrenoRing.cpp` | 206 | `emitPrologue()`：`CP_SMMU_TABLE_UPDATE`(0x53)、`CP_WAIT_TIMESTAMP`(0x14)、`CP_EVENT_WRITE7`(0x46) 等 |
| 同上 | 564 | `submitWords()`：帧化提交、prologue 与 fence |
| `MarbleGpu/ArmSmmu4K/ArmSmmu4KProgram.c` | 160–166 | **FAR 读取（曾只读低 32 位，已修复）** |
| `MarbleGpu/Adreno740/NativeAdrenoSmmuContext.cpp` | 20 | context 配置：`stall_on_fault`（本次实验置 1） |
| `MarbleGpu/Adreno740/NativeAdrenoPublish.cpp` | 204 | `native_adreno_recover_now()`：`endFault` → GPU 复位 → 重放 |
| `MarbleGpu/MarbleAdreno.cpp` | 224 | GPU 流表 `{{1,0},{2,1},{3,0x400},{4,0x401}}` 与 SMR/S2CR 初始化 |
| 同上 | ~60 | `preemptMode = 2`（默认开预抢占） |

## 2. 复现一次实验（完整命令）

```bash
# 1) 增量编译内核（约 3–4 分钟）
rm -f /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10/dxb/build/xnu.obj/kernel.development.marble
cd /Users/huxiaoshi/WorkBuddy/2026-12-06-21-48-18/.workbuddy/tmp && TMPDIR=$PWD bash build_local.sh > /tmp/kbuild.log 2>&1

# 2) 打镜像
cd /Users/huxiaoshi/Desktop/marble-ios/work/xnu-gh
cp "/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10/dxb/fakeroot/System/Library/Kernels/kernel.development.marble" out/kernel.local
# （中间还有一处 MSR CNTP_CTL 补丁 + prelink，见 docs/chronology.md）
KERNEL=out/kernel.local CPUS=8 \
D22AP_ADT=/Users/huxiaoshi/Desktop/marble-ios/work/xnu/research/ipsw-x/d22ap.adt \
bash scripts/mkimage.sh marbleprelink=1 marblegpu=2 marblegpudelay=2000
cp images/shim-iosroot-adsp.img images/diag-metalNNN.img

# 3) 开机并回读日志（约 4 分钟）
bash scripts/boot_one.sh images/diag-metalNNN.img metal-bootNNN
```

可选启动参数：`sheng-gpu-preempt=0` 关预抢占；`TU_DEBUG=sysmem` 目前无法设置（需要重建用户态）。

## 3. 现象与最终数据

- GPU：Adreno 725，chip `0x07030002`（Freedreno 表：0x07030002 = FD725，0x07030001 才是 FD730）；SMMU IDR0 `0x4c017e18`，sCR0 `0x2f0406`。
- 客户端 VA：`0x100000000` 起，大小 `0xffff00000000`（48 位）。
- GPU 流：SID `0/1/0x400/0x401` → context bank 20；GMU SID 5 → bank 21。
- 故障地址（修正 FAR 位宽后）：`0x10c002c000`（多数）、`0x30a002c000`、`0x0a002c000`；
  去掉常量 `0x2c000` 后基址全部 **256 MiB 对齐**；`wnr=0`（**读**）；`multi=1`（突发）。

最新一次故障的原始快照（`logs/ring-metal-boot344.txt`）：

```
MARBLE SNAP: fsr=0x40000400 far=0x10c002c000 lo=0xc002c000 hi=0x10 fsynr=0x1f0001
             ttbr0=0x100008c1ab4000 ttbr0_lo=0xc1ab4000 ttbr0_hi=0x100008 cidr=0
             vm=0x140008c56e4000 same=0
MARBLE OWNER: asid=16 live=52 hits=0 far=0x10c002c000
```

解读：
- 硬件 TTBR0 的 ASID 是 16，报错 VM 的 ASID 是 20 —— **报错的 VM 不是持有 bank 的 VM**；
- 按硬件 ASID 找到属主（52 个活映射）后，该地址**仍不在其中**；
- 该地址也不在任何进程空间、最近释放区间；分配器目前最高约 4.5 GiB，它在 71.9 GiB。

## 4. 历程与排除（详见 fullstory-cn.md）

阶段 0（boot 286–313）：Turnip/内核 ABI 方法号冲突修复 → 出图 → 毒化 → 就地恢复（毒化 16→0）。
阶段 1（317–330）：全量扫 IB/子 IB/状态组，零命中；GPU 自身无错误位。
阶段 2（331–340）：**发现并修复 FAR 只读 32 位的仪器错误**；确认是读访问；内容扫描零命中；跨 VM 映射环零命中；关预抢占无效。
阶段 3（341–344）：直读 context bank；发现报错 VM ≠ bank 持有者；按 ASID 查属主仍零命中 → 判定为"计算出来的野地址"。

已排除：SID/流槽、命令流字面量、活映射截断、最近映射/释放、缓存回写、预抢占、报错 VM 即属主。

## 5. 自愈机制（现状）

`fail()` → `native_adreno_recover_now()`：`endFault`（SS 位置位时写 `CB_RESUME.TnR` 终止挂起事务）
→ GPU 复位 → 按 fence 重放 → 该 VM 不毒化、客户端 `kIOReturnBusy` 重试。
代价：每次复位丢一帧级工作，偶发卡顿/注销；也是无法稳定高刷的直接原因之一。

## 6. 想请教的问题

1. 什么 Adreno 7xx 结构会产生"256 MiB 对齐基址 + 固定 `0x2c000` 偏移"的**读**地址？可否给出可能的结构清单与判据。
2. 所有进程共用一个 context bank、靠 `CP_SMMU_TABLE_UPDATE` 切表，是否是根本性设计问题？是否应改为每进程独立 bank/ring？
3. 在 `RBBM_INT_0_STATUS=0` 的情况下，如何把一次 SMMU 读故障归因到具体单元（CP/描述符/着色器/UCHE）？
4. 能否用 trap 页映射该地址、或只终止发起进程而不复位整卡，以消除高刷代价？
5. 建议在剩余 6 次开机里优先验证什么？
