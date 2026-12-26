# 音频路径卡死问题 · 第二轮审计请求（2026-12-12 20:30）

> 本文的命令编号与因果判断已被实际源码及离线执行否定：`0xe` 是 RX_DONE_W_REUSE，
> `0x9` 是 TX_DATA，真正 intent 请求为 `0x7`。后续修复与证据见
> [HAL OPEN hang 修复](audio-hang-repair-2026-12-12.md)。下文保留为当时记录。

这是第一份审计（`AUDIT-REQUEST-2026-12-12.md`）的续篇。**结论有更新**：
问题不是崩溃，而是**永久等待**（所以不打印 panic，看门狗复位）。

---

## 1. 现象

- 启动参数 `marblebringup=2`（打开 halstream 的 `g_hal_bringup()`）。
- 设备进用户态后**卡死**，无 panic 文本，随后看门狗复位。
- `marblebringup=1`（不打开 `g_hal_bringup()`）完全稳定，可正常启动。

---

## 2. 崩溃前的完整日志（`logs/ring-tl.txt` 尾部）

```
MARBLE RXH: cmd=0x9 p1=0x3 p2=0x6 tail=2920 avail=48 len=16384
MARBLE RXH: cmd=0xe p1=0x3 p2=0x70 tail=2968 avail=56 len=16384
MARBLE RXH: cmd=0x9 p1=0x3 p2=0x7 tail=2976 avail=48 len=16384
MARBLE XFER: open stage=pre-send
MARBLE XFER: open stage=sent
MARBLE XFER: open stage=pre-poll
MARBLE RXH: cmd=0xe p1=0x3 p2=0x70 tail=3024 avail=8 len=16384
MARBLE XFER: open stage=polled ready=0
（之后卡死，无输出）
```

`MARBLE RXH` 是我在 `g_rx_one()` 里、**switch 分发之前**加的打点，打印
`cmd / p1 / p2 / tail / avail / g_rx_len`。

---

## 3. 机制分析（有代码支撑）

### 3.1 `g_rx_one()` 的 TX_DATA 分支

```c
case CMD_TX_DATA:
case CMD_TX_DATA_CONT: {
	uint32_t chunk, left, liid;

	if (avail < 16) {
		return -1;                 /* 头都没读全，不消费、不前进 */
	}
	g_fifo_read(g_rx_off, g_rx_len, tail, hdr, 16);
	chunk = hdr[8..11]; left = hdr[12..15];
	liid = p2;
	if (chunk > g_rx_len || left > g_rx_len) {
		printf("MARBLE GLINK: bad TX_DATA chunk %u left %u\n", chunk, left);
		g_rx_advance(8);
		break;
	}
	if (avail < 16 + chunk) {
		return -1;                 /* 负载没到，不消费、不前进 */
	}
	...
```

### 3.2 `g_drain()` 的循环

```c
while (got < 256 && g_rx_one() == 0) { seen++; got++; }
```

`g_rx_one()` 返回 -1 ⇒ 循环立即退出 ⇒ **ring 的 tail 不前进** ⇒
下一次 drain 仍然看到同一个位置、同样只有 8 字节 ⇒ 永远无法推进。

### 3.3 最后一条日志正是这个状态

```
MARBLE RXH: cmd=0xe p1=0x3 p2=0x70 tail=3024 avail=8
```

`avail = 8` < 16 ⇒ 进入 `return -1` 分支 ⇒ 卡住。

**所以：不是崩溃，是 RX ring 停在一个只收到 8 字节的 TX_DATA 头上。**

---

## 4. RX intent 的计数（关键新证据）

`cmd=0x9` 是 `CMD_RX_INTENT_REQ`（远端向我们要接收 buffer）。它的处理：

```c
case CMD_RX_INTENT_REQ: {
	uint32_t sz = p2;
	uint32_t lcid = (p1 == g_batt_rcid) ? G_BATT_LCID : g_lcid;

	printf("MARBLE GLINK: remote wants intent chan=%u size=%u\n", p1, sz);
	g_send(CMD_RX_INTENT_REQ_ACK, (uint16_t)lcid, 1, NULL, 0);
	for (int i = 0; i < G_NDYN; i++) {
		if (g_dyn_liids[i].id != 0) {
			continue;
		}
		if (sz == 0 || sz > sizeof(g_dyn_liids[i].buf)) {
			sz = sizeof(g_dyn_liids[i].buf);
		}
		g_dyn_liids[i].id = g_dyn_next++;
		g_dyn_liids[i].size = sz;
		g_dyn_liids[i].filled = 0;
		g_dyn_liids[i].lcid = lcid;
		g_advertise_intent_lcid(lcid, g_dyn_liids[i].id, sz);
		printf("MARBLE GLINK: provided intent id=%u size=%u chan=%u\n",
		    g_dyn_liids[i].id, sz, lcid);
		break;                      /* 每次请求只提供 1 个 */
	}
	g_rx_advance(8);
	break;
}
```

日志统计（同一份 `ring-tl.txt`）：

| 字符串 | 次数 |
|---|---|
| `MARBLE RXH: cmd=0x9`（收到 intent 请求） | 3（尾部可见的） |
| `remote wants intent`（进入处理分支） | **1** |
| `provided intent`（真正交出 buffer） | **1** |
| `intent req ack`（收到远端对 intent 的确认） | **0** |
| `bad TX_DATA`（chunk/left 越界保护触发） | 0 |

### 由此可以确定的事实

1. 远端**多次**请求 RX intent，我们**只响应了 1 次**。
2. 我们交出 buffer 后，远端**从未**回 `CMD_RX_INTENT_REQ_ACK`（`intent req ack = 0`）。
3. 因此远端可能不认为这个 intent 可用，只发出了 TX_DATA 的 8 字节头，负载发不出来。

---

## 5. 我不确定的地方（请重点看这里）

1. `G_NDYN` 有多大？如果很小，可能第一次请求就把池子占满，后续请求进不来。
   （我还没读这个常量。）
2. `g_dyn_liids[i].id != 0` 作为"槽位被占用"的判据是否正确——
   `id` 是从 `g_dyn_next++` 来的，若 `g_dyn_next` 从 0 开始，第一个 intent 的
   `id` 就是 0，那这个槽位会被永远认为"空闲"，可能被重复分配。
3. `intent req ack = 0` 是正常现象还是异常？远端是否本来就不回这个 ACK？
4. `g_advertise_intent_lcid()` 发出的 intent 通告，格式/通道号是否正确
   （`lcid` 用了 `g_lcid` 或 `G_BATT_LCID`，而请求里的 `p1` 是 0x3）。
5. TX_DATA 的 `liid = p2`，`p2 = 0x70`——这个值是 **local intent id** 还是别的字段？
   如果 0x70 是被当作 liid 去索引 `g_dyn_liids`，而池子里只有 1 个 id，
   那就是**索引越界**（但会 panic，与"卡死"不符，所以更可能只是日志字段）。

---

## 6. 想请 GPT 判断的问题

1. 上面的机制分析（avail=8 → return -1 → tail 不前进 → 永久等待）是否成立？
   有没有可能 `g_rx_one()` 的 -1 在别处被正确处理，而卡死另有原因？
2. `CMD_RX_INTENT_REQ` 的"每次只提供 1 个 intent + 立即 break"是否符合 GLINK 协议？
   正常实现是否应该持续供给（例如维持 N 个空闲 intent）？
3. 远端不回 `CMD_RX_INTENT_REQ_ACK` 是否说明我们的 intent 通告格式有误？
4. `g_dyn_liids[i].id != 0` 这个判据是否有"0 号 id 永远空闲"的缺陷？
5. 如果要在不破坏现有成功路径（TDM 时钟请求 `rc=0`）的前提下修这个问题，
   最小改动是什么？

---

## 7. 附：已经排除的假设（都有实验证据）

| 假设 | 排除依据 |
|---|---|
| `g_hal_poll()` 内部有问题 | 它只有 `g_drain(0)` + `marble_audio_stream_tick()`，后者在 `stream_active==0` 时是空操作 |
| `g_hal_send()` 长度/分片 | OPEN 40 字节、span 56，远小于 `g_tx_len`，且 `stage=sent` 已打印 |
| `g_drain` 缺少就绪判断 | 加了三处 `g_desc_off==0 \|\| g_rx_len==0` 判断，行为不变 |
| 自死锁（递归加锁） | 改成 `lck_mtx_try_lock` 后行为不变，仍卡死 |
| 内存访问错误 | 不打印 panic，是卡死后看门狗复位 |
