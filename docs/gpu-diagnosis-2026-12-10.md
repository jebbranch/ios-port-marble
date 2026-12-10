# GPU 诊断纠正与仪器化（2026-12-10）

这份文档纠正 12-09 那几份 SMMU 故障报告里被证据推翻、或说得过头的结论，并记录为下一轮
「纯诊断开机」补的仪器。**没有在本轮开机**：改的是内核代码与文档。

## 1. 设备身份：Adreno 725，不是 730

`boot344` 的 ring 打的是 `chip=7030002`，Freedreno 的设备表里：

```
0x07030002 -> FD725
0x07030001 -> FD730     （KGSL, no speedbin data）
```

所以这台是 **Adreno 725（chip 0x07030002）**。之前所有文档里的 "Adreno 730 / a730"
已改正。这不是措辞问题：该表为 725 启用了 `cmdbuf_start_a725_quirk`，按 730 推论会走错分支。

## 2. 「VM 与硬件页表始终不一致」不成立

`boot344` 的原始记录是 `same=1`（`MARBLE SNAP` 与 `MARBLE TABLE` 两处）。`same=0` 只出现在
boot341–343 的部分轮次。准确表述是：

> 跨轮次不稳定、尚未归因；不是恒定不一致。

`MARBLE RINGTABLE` 现在把每轮每 ring 的 `executedTable()` 与 `last_submitted` 一起打出来，
"表没切" / "切了但 fault 是后续描述符" / "fault 后观察时已被切走" 三者才能分开。

## 3. boot344 的恢复是失败样本，不能写成"恢复成功"

```
MARBLE RECOVER NOW: status=0xe00002ca result=0xe00002d6 replayed=0 guilty=1
MARBLE VM POISON:   ... recovered=0xe00002ca failed=1
```

`0xe00002ca` = I/O error，`0xe00002d6` = timeout。boot342/343 里的成功重放与失败/超时
必须分轮次统计，不能汇总成"自愈链可用"。

## 4. 「命令流零命中」要降级为「部分命中、尚未解码」

扫描确实打出了 `MARBLE FAULT HIT ... value=0xe2c000` 这类记录——它们是**低 20 位
`0x2c000` 的部分命中**，不是完整 64 位地址。日志现在把三种主张分开计数：

```
MARBLE FAULT HITS: ib=0 n=5 exact64=0 lowdword=0 partial20=5 far=0x10c002c000
MARBLE FAULT HIT:  ib=0 buf=1 off=1234 value=0xe2c000 kind=partial20
```

## 5. 通用 walker 对 `CP_SET_DRAW_STATE` 的解析是错的（已撤回覆盖率声明）

旧代码把任意 type-7 packet 的前三个 payload word 当成 `{addr_lo, addr_hi, count}`。
`CP_SET_DRAW_STATE`(0x43) 的实际布局是**每 3 dword 一个条目**：

```
word0: COUNT(低 18 位) | GROUP_ID | SYSMEM(bit31)
word1/word2: 目标地址（qw）
```

现在按 opcode 分开解析：

| opcode | 包 | 处理 |
|---|---|---|
| 0x3f / 0x57 | CP_INDIRECT_BUFFER / CHAIN | `{addr_lo, addr_hi, dwords}`，跟随一层 |
| 0x43 | CP_SET_DRAW_STATE | 每 3 dword 一个条目；仅 `SYSMEM` 且 `addr` 在 client VA 段时跟随，否则记为 GMEM 不跟随 |
| 0x2f / 0x31 | CP_SET_BIN_DATA5 / CP_START_BIN | 只记录原始 payload，不当地址解析 |

日志相应变成 `MARBLE IB INDIRECT` / `MARBLE IB DRAWSTATE` / `MARBLE IB BIN`，
不再有"已覆盖状态组"的含混结论。

## 6. `FSYNR0 & 0xffff` 不是 SID

`FSYNR0`(0x68) 是访问属性（page level / WNR / PNU / stage-1 context-bank index 等）。
context fault 的 stream/SSID 在 `CBFRSYNRA`。内核现在在 fault 点扫描
`0x400 + 4*bank`（bank 0–63）并把非零项打成：

```
MARBLE CBFRSYNRA: bank=1 value=0x... ssid=0x...
MARBLE CBFRSYNRA DONE: nonzero=1
```

同时 `last_fault_` 改为每次带地址的 fault 都刷新（此前保留第一次的值，导致后来的快照
可能引用上一次 fault 的 FAR）。

## 7. 本轮新增的仪器（一次开机即可回答「fault 时 CP 在跑什么」）

| 日志 | 回答什么 |
|---|---|
| `MARBLE SNAP` | FSR/FAR/FSYNR0/TTBR0/CONTEXTIDR + `same` |
| `MARBLE CBFRSYNRA` | 真正 fault 的 bank 与 SSID |
| `MARBLE RINGTABLE: ring=N executed=… last_submitted=…` | CP 实际执行到的表 vs CPU 认为的表，以及该 ring 最新 fence |
| `MARBLE RECOVER NOW` | 恢复结果（含失败码），按轮次统计 |
| `MARBLE FAULT HITS … exact64/lowdword/partial20` | 命中性质分类 |
| `MARBLE IB INDIRECT/DRAWSTATE/BIN` | 逐 opcode 的 IB 结构 |

## 8. 明确不做的事（与建议一致）

- 不把 fault 地址映射成 trap page：会把错误访问变成合法读，掩盖地址计算错误。
- 不在证据不足时改成每进程独立 context bank：可用 bank、SID 路由与 CP 上下文切换要一起重做。
- 诊断轮不混入恢复逻辑、页表策略、预抢占和用户态改动。

## 2. 诊断轮结果（boot358–369，共 12 次）

### 已确认

1. **故障地址是常量**：每个进程、每次开机都是 `0x10c002c000`，`fsr=0x40000400`，
   `fsynr=0x1f0001`，读访问。
2. **表切换基本正确**：多数轮次 `bank_table == vm_table`（`same=1`），且
   `ring0 executed == installed == bank_table`。少数轮次 `same=0`（银行里是另一个 VM 的表），
   但**地址不变**，所以不是表切换造成的。
3. **地址不属于任何地址空间**：`g_gmap` 全表 211–254 个活映射里没有任何一个包含它
   （包括 32 位形式），内核 VM 也没有，最近的映射在它下方约 **1.1 GB**
   （`0x1089a8000` 结尾 vs `0x10c002c000`）。
4. **报告 fault 的 VM 未必有映射**：boot368 是 `own_live=0 / global_live=211`，
   说明共享 bank 上的 fault 会被"路过"的 VM 观察到（归因不可信）。
5. **sysmem 无效**：`TU_DEBUG=sysmem` 下故障**完全一样**（同地址、同次数）→
   GMEM/binning 路径不是触发点。
6. **不是刚释放的 BO**：`MARBLE UNMAP MATCH` 在 361–363 一次都没出现。

### 结构性推断

`0x10c002c000 = 0x1_0000_0000 + 0xc002c000`，正好是我们的 GPU VA 基址加一个 **32 位值
`0xc002c000`**（≈ -1 GB 的有符号数）。IB 里没有任何字面量等于它（`exact64=0`），
但存在大量低 20 位为 `0x2c000` 的**部分命中**（`0xe2c000`、`0x62c000`...），
像是同一族偏移量。所以它更像是**运行时算出来的地址**（基址 + 一个被读错的字段），
而不是某条命令里写死的指针。

### 归因方法论上的教训

- 共享 context bank 下，"哪个 VM 观察到 fault" ≠ "哪个 VM 的流触发了 fault"。
  必须同时打印 bank 的 TTBR0、`ring.executedTable()`、`table_vm` 和各自 asid。
- `FSYNR0` 是访问属性，不是 SID；`CBFRSYNRA` 的偏移在这颗 SMMU 上不是 `0x400+4*bank`
  （两轮都是 0），且**枚举 bank 会打崩机器**（boot359/360 在 `_read32` panic）——
  只能用驱动自己验证过的窗口读。
- 诊断代码必须无指针、有边界、**限流**：一次 WaitFence 日志刷屏 349 行，
  直接把 fault 现场挤出环形日志（boot365 空手而归）。

## 3. 第二轮（boot370–373）：地址在 VA 窗口之外 67 GB

补了三样：preempt record 的实际内容、状态组的原始 `w0`、以及**全局最高映射**。

```
MARBLE RECORD0:  ae399d6e 00000000 00000000 00000000 0000020c 00000000 00000d3d 00000000
MARBLE RECORD0B: 00300000 00000000 00200000 00000000 00000000 00000000 00300008 00000000
MARBLE IB DRAWSTATE: depth=1 w0=0f200009 group=968 sysmem=0 addr=0x102730100 dwords=9
MARBLE NEAR BELOW: near_asid=16 iova=0x107830000 bytes=7045120 end=0x107ee8000 delta=0xfb8144000
MARBLE NEAR TOP:   asid=16 iova=0x107830000 bytes=7045120 end=0x107ee8000
```

- 我们写给 CP 的 preempt record 里**没有** `0xc002c000` 或 `0x10c002c000`；
- 状态组解析现在是对的（`addr=0x102730100` 等都在 VA 段内），里面也没有该地址；
- **全系统最高的映射只到 `0x107ee8000`**，故障地址比它高 **0xfb8144000 ≈ 67 GB**。

所以这个地址不是"越界一点点"，也不在 VA 窗口的已用区里，而是**远在分配区之上**。
它也不是我们任何结构里写出去的值——更像是 GPU 从一个描述符里读出来、再算出来的。

### 剩下的可能性

1. 某个描述符字段被当成地址（纹理/采样器/状态组里的基址 + 偏移）；
2. 某个 32 位值与 64 位 VA 混用（`0x10c002c000` 的低 32 位恰好是 `0xc002c000`）；
3. Turnip 侧把某个 size/offset 当成了地址。

要区分这三者，内核侧已经没有更多便宜的证据了：需要把**命令流**本身解出来
（参考项目自带 `OfflineMetalCommandWire.h` 与 `tools/decode-command-buffer-log.py`），
或者按功能关掉前端的纹理/采样路径做二分。

### 另记：开机偶发早退

boot365 / 370 / 372 三次在 GLINK（音频/ADSP）阶段就复位，日志停在
`MARBLE GLINK: ===== done =====` 后立刻 `PSCI SYSTEM_RESET`，没到 GPU 阶段。
约 1/3 概率，与本轮改动无关（那几次的日志里连 GPU 初始化都没出现）。

## 4. 二分结果（boot374–386，6 刀）

前端加了 6 个可用环境变量开关的二分点（默认全关，`MarbleMetalPlugin.m` 里一行 `setenv` 决定这一轮开哪个）：

| 刀 | 关掉什么 | 故障次数 | 地址 |
|---|---|---|---|
| baseline | — | 1–2 | `0x10c002c000` |
| A | 所有 draw（`skipDraw`） | **0** | — |
| B | 所有纹理 1×1（含渲染目标） | 1 | **`0x30a002c000`** |
| C | 不绑顶点缓冲 | 0 | — |
| D | 顶点缓冲换成有效小哑缓冲 | 0 | — |
| E | 片元缓冲换成有效小哑缓冲 | 2 | `0x10c002c000` |
| F | 采样纹理换成同一张 1×1 | 2 | `0x10c002c000` |

各轮 `MARBLE SUBMIT` 都是 20，工作量可比。

### 读法

- A/C/D 的 0 次，是因为**几何退化、片元阶段根本没跑**（C/D 让顶点变 0，三角形退化），
  不能读成"修好了"。
- **E/F 几何正常、片元照跑**，故障照旧 → 片元缓冲与采样纹理都不是载体。
- **B 把渲染目标也缩成 1×1 后，地址从 `0x10c002c000` 变成 `0x30a002c000`** ——
  故障没消失，但**搬家了**；F 只换采样纹理时地址回到 `0x10c002c000`。

所以：**故障地址是渲染目标几何的函数**，且换尺寸只是让它换一个越界值，不是修好。
这指向片元阶段的**输出端**（附件写入/图块寻址），而不是输入（纹理/缓冲）。

### 下一步

把渲染目标的 `width/height/stride/format/alloc` 与实际写入的 `base + y*stride + x*bpp`
对照，看是不是某个乘数（stride 或 tile 尺寸）用错；这需要打印 pass 的附件参数
（`nmb_texture_gpu_address` 不存在，只能从 `NBTexture.buffer` + offset 取，或直接打印
surface 的 `bytesPerRow`/`allocSize`）。
