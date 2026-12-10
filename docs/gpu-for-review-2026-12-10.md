# GPU SMMU fault — current state for review (2026-12-10)

按你上一条建议做了三件事：修正证据与措辞、加仪器、做一次纯诊断轮。下面是**新增的**结果，
不再重复项目背景。所有日志都在 `logs/ring-metal-boot*.txt`。

## 1. 你的清单，落地情况

| 你的建议 | 状态 |
|---|---|
| GPU 身份改 725 | ✅ 全部文档已改（`0x07030002=FD725`，`0x07030001` 才是 730） |
| `same=1/0` 分轮次记 | ✅ 已按轮次记录，见下 |
| fault 点读 `CBFRSYNRA` | ⚠️ 试了两种偏移（`0x400+4*bank`、`stride+0x804+4*bank`）都是 0 |
| 记 per-ring `executedTable()` + fault fence | ✅ `MARBLE RINGTABLE: ring=N executed=… last_submitted=…` |
| 修 `last_fault_` 生命周期 | ✅ 改为每次带地址的 fault 都刷新 |
| `CP_SET_DRAW_STATE`/`START_BIN`/`SET_BIN_DATA` 专用解析 | ✅ 已按 opcode 分开；`SET_DRAW_STATE` 按 3-dword 条目解析 |
| 命中分 exact64 / low20 / packet-derived | ✅ `exact64=0 lowdword=0 partial20=N` 分开计数 |

## 2. 诊断轮结论（boot358–373）

### 2.1 表切换基本是对的

```
MARBLE SNAP: fsr=0x40000400 far=0x10c002c000 lo=0xc002c000 hi=0x10 fsynr=0x1f0001
             ttbr0=0x100008c5294000 … vm=0x100008c5294000 same=1
MARBLE RINGTABLE: ring=0 executed=0x100008c5294000 status=0 last_submitted=68
MARBLE RING OWNER: table_vm=0xfffffe… ttbr0=0x100008c5294000 far_mapped=0 status=0xe00002c2
```

多轮里 `bank_table == vm_table`，且 `ring0 executed == installed == bank_table`。
少数轮次 `same=0`（银行里是另一个 VM 的表），**但地址从不变**，所以不是表切换造成的。

### 2.2 地址不属于任何地址空间

```
MARBLE NEAR HIT:   (无)
MARBLE NEAR BELOW: near_asid=16 iova=0x107830000 bytes=7045120 end=0x107ee8000 delta=0xfb8144000
MARBLE NEAR TOP:   asid=16 iova=0x107830000 bytes=7045120 end=0x107ee8000
MARBLE NEAR DONE:  far=0x10c002c000 global_live=238 own_asid=20 own_live=21
```

- 全局 211–254 个活映射，**没有一个包含它**（含 32 位形式 `0xc002c000`）；
- 内核 VM 也没有（`MARBLE FAULT VMAP: mapped=0`）；
- 最近映射在它下方约 **1.1 GB**，而**全系统最高映射只到 `0x107ee8000`**，
  故障地址比它高 **0xfb8144000 ≈ 67 GB**。

### 2.3 也不是我们写出去的字段

```
MARBLE RECORD0:  ae399d6e 00000000 00000000 00000000 0000020c 00000000 00000d3d 00000000
MARBLE RECORD0B: 00300000 00000000 00200000 00000000 00000000 00000000 00300008 00000000
MARBLE IB DRAWSTATE: depth=1 w0=0f200009 group=968 sysmem=0 addr=0x102730100 dwords=9
```

preempt record、状态组、IB 里都没有该值（`exact64=0`）；`MARBLE UNMAP MATCH` 全程 0 次。

### 2.4 sysmem 无效

`TU_DEBUG=sysmem` 下故障**完全一样**（同地址、同次数）→ GMEM/binning 路径不是触发点。

## 3. 二分（boot374–386，6 刀）

前端加了 6 个 env 开关，默认全关；每轮 `MARBLE SUBMIT` 都是 20，工作量可比。

| 刀 | 关掉什么 | 故障 | 地址 |
|---|---|---|---|
| baseline | — | 1–2 | `0x10c002c000` |
| A | 所有 draw（`skipDraw`） | **0** | — |
| B | 所有纹理 1×1（**含渲染目标**） | 1 | **`0x30a002c000`** |
| C | 不绑顶点缓冲 | 0 | — |
| D | 顶点缓冲换有效小哑缓冲 | 0 | — |
| E | 片元缓冲换有效小哑缓冲 | 2 | `0x10c002c000` |
| F | 采样纹理换同一张 1×1 | 2 | `0x10c002c000` |

读法：

- **A/C/D 的 0 次是假象**：C/D 让顶点变 0 → 三角形退化 → 片元阶段根本没跑。
- **E/F 是有效对照**：几何正常、片元照跑，故障照旧 → 片元缓冲与采样纹理都不是载体。
- **B 把渲染目标也缩成 1×1 后，地址从 `0x10c002c000` 变成 `0x30a002c000`**：
  故障没消失但**搬家了**；F 只换采样纹理时地址回到 `0x10c002c000`。

所以：**故障地址是渲染目标几何的函数**，换尺寸只是换一个越界值。指向片元阶段的**输出端**
（附件写入 / 图块寻址），不是输入端。

## 4. 方法论上的三个坑（已修，供你判断证据可信度）

1. **枚举 SMMU bank 会打崩机器**：读未解码的 bank 触发外部中止，boot359/360 在 `_read32` panic。
   只能用驱动验证过的窗口（`io.register_bytes` 内）读。
2. **日志刷屏会吃掉现场**：WaitFence 一次开机打 349 行，把 fault 现场挤出环形日志
   （boot365 空手而归）。已限流。
3. **共享 bank 下归因不可信**：`own_live=0 / global_live=211` 那轮说明"报告 fault 的 VM"
   不等于"触发 fault 的 VM"。所以每轮必须同时打 bank TTBR0、`executedTable`、`table_vm` 与各自 asid。

## 5. 想请你判断的三点

### 5.1 地址的构成

两次不同的纹理配置给出：

```
baseline: 0x10c002c000   (hi=0x10, lo=0xc002c000)
B (1×1):  0x30a002c000   (hi=0x30, lo=0xa002c000)
```

低位都以 `0x2c000` 结尾，与顶点缓冲的实际 iova（`0x100a2c000`、`0x100a6c000`、`0x100bac000`…）
同族。高 32 位在两次实验里是 `0x10` 与 `0x30`。

**这像不像是某个已知编码？** 例如：UBWC 元数据偏移、`(flags<<32)|offset` 形式的描述符字段、
或者 4 KiB 页号与属性的拼接。如果这个形状你见过，能省掉一整轮探测。

### 5.2 下一步该选哪个

- **(a) 附件几何对照**：打印每个 pass 的 `width/height/format/rowBytes/allocSize/iova`，
  验算 `iova + (h-1)*stride + (w-1)*bpp` 是否越过 alloc。约 2 次开机。
  风险：若地址不是线性越界，这一步得不出结论。
- **(b) 直接解命令流**：用参考项目的 `OfflineMetalCommandWire.h` +
  `tools/decode-command-buffer-log.py`，把 fault 前那次提交解出来。信息量最大，但要先搭离线链路。

你更倾向哪个？还有没有第三种更便宜的证人？

### 5.3 a7xx 上拿"faulting packet"的替代办法

stall 之后 `CP_IB1_BASE/REM_SIZE` 不可靠（前面几轮验证过：IB1 指向的地址不在该 VM 的任何映射里，
且 `rem` 与那个 buffer 的字节数对不上）。除了 SQE context dump / ROQ / preemption record，
a725 上还有没有更可靠的寄存器或路径？

## 6. 另一个影响实验吞吐的问题

boot365 / 370 / 372 三次在 **GLINK（音频/ADSP）阶段就复位**，日志停在
`MARBLE GLINK: ===== done =====` 后立刻 `PSCI SYSTEM_RESET`，连 GPU 初始化都没有，约 **1/3 概率**。
这与 GPU 改动无关（那几次连 `IOAcceleratorES open` 都没出现），但每次实验都要重试。
如果你觉得这值得先查，我可以把它单独拎出来。

预算：**386/500**。
