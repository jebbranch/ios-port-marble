# 音频路径崩溃审计请求（2026-12-12）

> 后续源码审计已否定本文末尾“半个 TX_DATA 头”结论：`0xe` 是完整的
> RX_DONE_W_REUSE，`0x9` 才是 TX_DATA。修复与证据见
> [HAL OPEN hang 修复](audio-hang-repair-2026-12-12.md)。下文保留为当时记录。

这份文档只写**观察到的事实**和**已做过的实验**，推测部分单独标注。
目的是让外部审阅者（人或模型）在不了解本项目的情况下，也能判断问题在哪。

---

## 1. 项目背景

- 目标：把 iOS 16（iPhone X / d22ap / 20H392 kernelcache）跑在 Android 手机（代号 marble）上。
- 手段：自己编译 XNU（基于 `xnu-8796.141.3`），以 `fastboot boot` 方式加载一个自制的 boot 镜像。
- 状态：系统能启动到用户态，显示、触摸、USB 可用；Wi-Fi 部分可用；音频尚未出声。

### 1.1 与本问题相关的既有实现

代码在 `bsd/dev/` 下，几个关键文件：

| 文件 | 作用 |
|---|---|
| `marble_glink.c` | GLINK/GPR 协议（与 ADSP 通信），约 10000 行 |
| `marble_audio_stream.c` | 音频流：从 HAL 桥取 PCM，提交 period 给 DSP |
| `marble_audio_periods.c` | period 队列、PCM 打包 |
| `marble_audio_bridge.c` | `/dev/marble-audio` 字符设备，HAL 写入点 |
| `marble_audio.c` | ADSP/AudioReach 相关辅助 |
| `marble_i2c.c` | AW88266 功放（I2C） |

### 1.2 硬件音频链路（已确认的部分）

```
HAL(用户态) → /dev/marble-audio → marble_audio_bridge
  → marble_audio_stream (period 提交)
  → g_apm_data_buffer()  (APM_CMD_DATA_BUFFER_V2, GLINK 发给 DSP)
  → ADSP(AudioReach) → TDM/I2S → AW88266 ×2 → 扬声器
```

---

## 2. 当前问题

**现象**：带 `marblebringup=2` 启动时，设备进入用户态后卡住，然后自行复位（看门狗/panic 复位）。不是人为重启。

**日志**（ring buffer，最后 5 行，之后就是复位）：

```
MARBLE GLINK: shm mapped pa=0xa2e00000 mode=offset va=0xfffffe494e3f8000
MARBLE STAGE: bringup stage=entry
MARBLE XFER: open stage=pre-send
MARBLE XFER: open stage=sent
MARBLE XFER: open stage=pre-poll
MARBLE XFER: open stage=polled ready=0
```

解读：图 OPEN 请求**发送成功**，第一次轮询正常（`ready=0` 表示还没收到回包），
之后在轮询循环里复位。

`MARBLE STAGE` / `MARBLE XFER` 是我这次为定位临时加的打印，分别加在
`g_hal_bringup()` 和 `g_hal_xfer_reply()` 里。

---

## 3. 关键函数（实际代码）

### 3.1 `g_hal_xfer_reply()` —— 发请求、等回包

```c
g_hal_xfer_reply(const uint8_t *packet, uint32_t bytes, uint32_t opcode,
    uint32_t source, uint32_t token, uint32_t rsp_opcode, uint32_t rsp_key,
    const char *what)
{
	g_hal_ctrl_token = token;
	g_hal_ctrl_source = source;
	g_hal_ctrl_remote = g_le32(packet + 12);
	g_hal_ctrl_rsp_opcode = rsp_opcode;
	g_hal_ctrl_rsp_key = rsp_key;
	g_hal_ctrl_status = 0xffffffffu;
	g_hal_ctrl_ready = 0;
	g_hal_ctrl_pending = 1;
	if (g_hal_send(packet, bytes) != 0) {
		g_hal_ctrl_pending = 0;
		printf("MARBLE HALSTREAM: ctrl %s send failed\n", what);
		return -1;
	}
	for (uint32_t waited = 0; waited < 5000u; waited += 5u) {
		g_hal_poll();
		if (g_hal_ctrl_ready) {
			uint32_t status = g_hal_ctrl_status;
			g_hal_ctrl_pending = 0;
			printf("MARBLE MARK: halstream ctrl v1 %s op=%#x status=%#x\n",
			    what, opcode, status);
			marble_log_sync();
			return status == 0u ? 0 : -1;
		}
		g_wait(5u);
	}
	g_hal_ctrl_pending = 0;
	printf("MARBLE HALSTREAM: ctrl %s timeout\n", what);
	marble_log_sync();
	return -1;
}
```

### 3.2 `g_drain()` / `g_rx_avail()` / `g_rx_advance()` —— RX 读取

```c
g_drain(unsigned budget_ms)
{
	int seen = 0;
	unsigned waited = 0;
	for (;;) {
		int got = 0;
		if (g_rx_mtx) lck_mtx_lock(g_rx_mtx);
		while (got < 256 && g_rx_one() == 0) { seen++; got++; }
		if (g_rx_mtx) lck_mtx_unlock(g_rx_mtx);
		if (waited >= budget_ms || got >= 256) break;
		if (!got) { g_wait(5); waited += 5; }
	}
	return seen;
}

g_rx_avail(void)
{
	uint32_t head = g_rd(g_desc_off + 12);
	uint32_t tail = g_rd(g_desc_off + 8);
	if (head < tail) return g_rx_len - tail + head;
	return head - tail;
}

g_rx_advance(uint32_t n)
{
	uint32_t tail = g_rd(g_desc_off + 8);
	tail = (tail + n) % g_rx_len;
	g_wr(g_desc_off + 8, tail);
}
```

`g_rx_one()` 会调用 `g_rx_avail()`、`g_fifo_read(g_rx_off, g_rx_len, tail, hdr, 8)`、
按 cmd 分发，最后 `g_rx_advance(8)`。

相关全局：`static uint32_t g_desc_off, g_desc_len;` / `g_rx_off, g_rx_len;`
（静态初始值都是 0，在链路初始化时才赋值。）

---

## 4. 已做过的实验（按时间顺序，全部有日志）

| # | 改动 / 启动参数 | 结果 |
|---|---|---|
| 1 | `marblelisten=1 marblehalbridge=1`（无 `marblehalstream`） | 音频图**没跑**，`ampguard init=0`，不复位 |
| 2 | 同上 + `marbles1ap=3` | 仍 `pass=0`，不复位 |
| 3 | 补全守卫六项 `marblehalbridge/pcm/descsep/s1/iova/shmhi=1` + `tdmvendor=7` + `s1ap=3` | `pass=2 init=1 profiles=2`，**音频图跑起来**，不复位 |
| 4 | 上一条 + `marbletdmclk=2` | TDM 时钟请求发出，`attr=4` 被拒 `status=0x1` |
| 5 | 把时钟请求改为遍历 attr/root | **`attr=1` 成功，`rc=0`**，仍不复位 |
| 6 | 加 `marblesine`（内核 1 kHz 正弦，供 `marble_pcm_stage()`） | 正弦没跑（流路径未进入） |
| 7 | 把上述参数固化成 `marblebringup=1` | **复位**（当时 profile 同时开了 halstream） |
| 8 | 拆分：`=1` 不含 halstream | **稳定**：`pass=2 init=1 profiles=2`、`rc=0`、ADSP 完整加载、不复位 |
| 9 | `=2`（含 halstream） | **复位**，日志只到 `stage=entry` |
| 10 | 在 `g_hal_xfer_reply` 加打点后重跑 `=2` | 复位，日志到 `stage=polled ready=0` |

### 4.1 曾经符号化过的 panic

在第 7 步之前，`marblehalstream=1` 但守卫不全时，设备 panic：

```
panic pc 0xfffffe00075ef88c  lr 0xfffffe00075eab54
符号化（对同一内核二进制）：
pc → _g_drain +0x124
lr → _g_client_pump +0x100
```

据此我给 `g_rx_avail()` / `g_rx_advance()` / `g_drain()` 加了三处就绪判断
（`g_desc_off == 0 || g_rx_len == 0` 时返回）。**加完后第 9、10 步仍然复位**，
说明那三处不是第 9/10 步的根因。

---

## 5. 我目前**不知道**的

1. 第 10 步的复位发生在 `g_hal_poll()` 的哪一步（是读到数据、解析、还是写描述符）。
2. `g_hal_poll()` 是否有入口就绪判断（我还没读它的实现）。
3. 回包处理路径和 `g_rx_one()` 是否共用同一套 `g_rx_*` 状态。
4. 为什么 `=1`（不跑 `g_hal_bringup`）完全稳定，而一旦发 OPEN 就崩——
   OPEN 与之前成功的 TDM 时钟请求走的是同一个 `g_hal_xfer_reply()`，
   而时钟请求（第 5 步）**成功且不复位**。

第 4 点是最关键的矛盾：**同一个函数，TDM 时钟请求能成功，graph OPEN 会崩。**

---

## 6. 希望得到的判断

1. 同一 `g_hal_xfer_reply()` 里，为什么 `tdmclk` 请求能过、`graph OPEN` 会崩？
   差异可能在：包长度（OPEN 40 字节 vs 时钟 60 字节）、目标服务
   （`GPR_PRM_SERVICE` vs APM）、或 `g_hal_send()` 的分片逻辑。
2. 在 `g_hal_poll()` 里，最可能在哪个位置产生非法访问？
3. 是否应该假设 `g_hal_poll()` 与 `g_drain()` 需要相同的入口就绪判断？
4. 有没有更有效的定位手段（例如把 `g_hal_poll` 的每一步写成独立 marker，
   或者临时把 OPEN 换成更短的包试探）。

---

## 7. 附：本次涉及的启动参数含义

```
marbleprelink=1      预链接内核
marblebringup=1      guard + tdmclk + 正弦（稳定）
marblebringup=2      再加上 halstream 的 g_hal_bringup()（会复位）
marbletdmvendor=7    TDM 厂商模式（守卫要求）
marbles1ap=3         S1AP 模式（守卫要求）
marbleshmhi=1        共享内存高地址映射（守卫要求）
marbleiova=1         IOVA 模式（守卫要求）
marbledescsep=1      描述符分离（守卫要求）
marblepcm=1          SMMU stage-2 PCM 页映射（守卫要求）
marbles1=1           守卫要求
marblehalbridge=1    守卫要求
```

守卫（`g_hal_guards()`）要求上述 `one[]` 六项为 1、`zero[]` 若干项为 0、
`tdmvendor=7`、`s1ap=3`，否则打印 `pass=0`。实测 `pass=0` 不影响音频图运行，
但会影响功放初始化（`init`/`profiles`）。

---

## 8. 补充（20:10）：崩溃发生在异步 RX 路径，不是轮询循环

按外部审阅意见加了"解析前记录 RX 头"的打印（`MARBLE RXH`），重跑 `marblebringup=2`。
`logs/ring-rxh.txt` 尾部：

```
MARBLE RXH: cmd=0xe p1=0x3 p2=0x70 tail=2880 avail=64 len=16384
MARBLE RXH: cmd=0x9 p1=0x3 p2=0x5 tail=2888 avail=56 len=16384
MARBLE RXH: cmd=0xe p1=0x3 p2=0x70 tail=2944 avail=56 len=16384
MARBLE RXH: cmd=0x9 p1=0x3 p2=0x6 tail=2952 avail=48 len=16384
MARBLE XFER: open stage=pre-send
MARBLE XFER: open stage=sent
```

**注意：`stage=pre-poll` 没有出现。** 上一轮（`ring-xf.txt`）它是出现了的。

`sent` 与 `pre-poll` 之间在代码里只有 for 循环初始化，没有任何调用。所以这一轮的
崩溃点比上一轮**更早**，且不在轮询循环内部。

### 两种解释

1. **异步 RX**：`g_hal_send()` 返回后、主线程还没进循环，ADSP 的 OPEN 响应到达，
   在中断/回调上下文里崩溃（外部审阅意见的第 1 项）。
2. **上一轮的 `pre-poll` 是竞态窗口里偶尔打出来的**，实际崩溃点一直在 `sent` 之后。

两种解释都指向同一件事：**故障在 RX 侧，且可能与主线程并发。**

### 仍未确认

- `g_rx_one()` 是否有中断上下文调用者（需要查中断注册点）
- `g_hal_ctrl_*` 这组全局在 RX 回调与主线程之间是否有同步
- 复位类型（panic vs watchdog），需要 `ESR_EL1/FAR_EL1`

### 已排除

- `g_hal_poll()` 本身：它只有 `g_drain(0)` + `marble_audio_stream_tick()`，
  后者在 `stream_active == 0` 时什么都不做。
- `g_hal_send()` 的长度分片：OPEN 40 字节、span 56，远小于 `g_tx_len`；
  且 `sent` 已经打印，说明它返回成功。

---

## 9. 并发审计结果（20:15，纯代码，未开机）

### 9.1 `g_drain()` 有两个调用线程

| 线程 | 路径 |
|---|---|
| bringup / 主线程 | `g_hal_poll()` → `g_drain(0)`；`g_hal_send()` 的重试循环里也调 `g_hal_poll()` |
| `g_client_pump` 线程 | `while (!g_client_stop) { …; g_drain(5); g_wait(5); }`（`marble_glink.c:1212`） |

此外 `g_wait_flag()` / `g_wait_riid()` 内部也各调 `g_drain(0)`。

### 9.2 锁存在，创建时机早于泵启动

```
153:  static lck_mtx_t *g_rx_mtx;
9771: if (g_rx_mtx == NULL) { … g_rx_mtx = lck_mtx_alloc_init(…) }
```

`g_rx_mtx` 在 GLINK 初始化里创建，`marble_glink_client_start()` 在之后才启动泵线程，
所以"锁还没建就并发"这个假设**不成立**。

`g_drain()` 里的 `if (g_rx_mtx)` 判断仍然保留着（防御式写法），目前不会走进空分支。

### 9.3 未发现 `g_drain` 的重入

`g_send()` 内**没有** `g_drain` / `g_wait_riid` / `g_hal_poll` 调用，
所以"持锁处理 cmd 时再调 g_drain 造成自死锁"这条**没有证据**。

`g_hal_send()` 的重试循环会调 `g_hal_poll()` → `g_drain(0)`，但那是在未持锁时，
不构成重入。

### 9.4 结论：并发是可能，但还没被证明

目前只能说"RX 有两条线程在跑"，**不能证明**复位由竞争引起。
若要证实，需要在 `g_drain` 的加锁/解锁和 `g_rx_one` 的每次读取处加
**线程 id + 时间戳**的 marker，看复位前最后一个 marker 属于哪个线程。

### 9.5 仍未确认（下一步）

1. 复位类型：panic 还是 watchdog（决定是内存错误还是死锁）
2. 复位前最后一条 marker 属于哪个线程
3. OPEN 的响应是否真的进了 `g_rx_one`（`MARBLE RXH` 在 `sent` 之后没再出现，
   说明响应可能**还没到**就复位了——这与"处理响应时崩"不符，需要下一轮确认）

---

## 10. 20:22 【根因方向】RX ring 卡在半个 TX_DATA 头上，导致永久等待

`logs/ring-tl.txt`（加了 try_lock 和 RXH 打印）：

```
MARBLE XFER: open stage=pre-poll
MARBLE RXH: cmd=0xe p1=0x3 p2=0x70 tail=3024 avail=8 len=16384
MARBLE XFER: open stage=polled ready=0
（卡死，无 panic，看门狗复位）
```

### 机制

`g_rx_one()` 里 TX_DATA / TX_DATA_CONT 的处理：

```c
if (avail < 16) {
    return -1;                 /* 头都没读全，不消费 */
}
...
if (avail < 16 + chunk) {
    return -1;                 /* 负载没到，不消费 */
}
```

日志里 `avail = 8`，连 16 字节的完整头都不够 ⇒ 返回 -1 ⇒
`g_drain()` 的 `while (got < 256 && g_rx_one() == 0)` 立刻退出、**ring 不前进** ⇒
ring 永远停在同一个位置 ⇒ OPEN 的响应永远等不到 ⇒ 用户态卡死 ⇒ 看门狗复位。

**这与"不打印 panic、直接卡死后重启"完全一致**——不是崩溃，是永久等待。

### 为什么只有 8 字节

TX_DATA 的负载要靠 RX intent 才能送达（`cmd=0x9` = RX_INTENT_REQ，日志里
p2 从 0x5 递增到 0x7）。若 intent 供给不足，远端就只发得出头、发不出体。

### 下一步（三个具体检查）

1. `CMD_RX_INTENT_REQ` 的处理：我们是否真的回 ACK 并交出 buffer
   （日志里 `cmd=0x9` 出现多次，但**没有对应的 ACK 打印**）
2. `g_rx_one()` 返回 -1 时，`g_drain()` 是否应该继续尝试而不是退出
3. `avail` 的计算是否把「已占用但未消费」的空间算对了

### 已排除

- try_lock 改动没有改变行为（仍卡死）⇒ 不是自死锁
- `g_drain` 就绪判断、`g_hal_send` 分片、`g_hal_poll` 内容，均已有证据排除
