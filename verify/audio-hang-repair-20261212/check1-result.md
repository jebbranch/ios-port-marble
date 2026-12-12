# check1：OOB OPEN / CLOSE / UNMAP 全部通过

冻结判据提交 `2729258`；本任务新增启动 **1 次**，只执行一次 `fastboot boot`。
设备已返回正常 Android（`sys.boot_completed=1`），经 `su` 只读拉取 ring。
操作者已明确 recovery 与正常 Android 均为有效返回状态。

## 身份与判决

- image SHA256：`0794e2304e6654b05c3e0668bfed7f0f6bb9a755180a49ae56a200adebad51f4`
- marbletime：`1797082397`；raw total=`156870`，sequence=`232`。
- raw SHA256：`7a92482778a538ebc9f4f4344873e4893e5fc4ed548bd29a8b19eecf22f7e95d`
- text SHA256：`9938c3455a850aa4d6cd50cec3dbe8dbcf56b27921ce6eb65b4712a21dbd6284`
- raw 有效窗口与 decoded text 逐字节相等，身份匹配；14 项门全部通过。
- `OPEN / CLOSE / UNMAP` 对应 opcode、token/端点绑定后的应答全部 `status=0`。
- `halcheck v1 open=1 close=0 unmap=0`，随后 `done` 与 `PSCI SYSTEM_RESET`。
- 未 PREPARE/START、未提交 period、未启功放；当前窗口无 kernel panic。

本地原始证据为 `logs/raw/ring-audio-hang-check1-20261212.bin` 与
`logs/ring-audio-hang-check1-20261212.txt`。不把整份用户态日志提交到公开仓库；
评分与哈希见 `check1-result.json`。

## 决定性证据（原日志行号）

```text
1630 MARBLE MARK: halstream guard v2 pass=1 s1ap=3
1631 MARBLE MARK: halcfg v1 profile=2 pass=1 iova=0x1ffe8000 hi=1 tdm=7 rb=1 check=1
1990 MARBLE MARK: s1ap leaf=0x7c1 req=3
1991 MARBLE SMMU: s1 tables va=0x1ffe8000 l1[0]=0xa3001003 l2[255]=0xa2e007c1 l3[488]=0 buf_pa=0xa2fe8000
2002 MARBLE GLINK: shm mapped pa=0xa2fe8000 mode=offset va=0xfffffe4960904000
2003 MARBLE MARK: halstream graph v1 bytes=856 off=0x4000
2007 MARBLE RXH: cmd=0xe p1=0x3 p2=0x70 tail=2480 avail=8 len=16384
2008 MARBLE XFER: open stage=polled ready=0
2009 MARBLE RXH: cmd=0x9 p1=0x3 p2=0x8 tail=2488 avail=48 len=16384
2010 MARBLE MARK: halstream ctrl v1 open op=0x1001000 status=0
2018 MARBLE MARK: halstream ctrl v1 close op=0x1001004 status=0
2025 MARBLE MARK: halstream ctrl v1 unmap op=0x100100d status=0
2026 MARBLE MARK: halcheck v1 open=1 close=0 unmap=0
2027 MARBLE GLINK: ===== done =====
2028 MARBLE GLINK: PSCI SYSTEM_RESET
```

同样的 `RX_DONE / avail=8` 后 tail 前进 8 字节并收到 OPEN 应答，实机直接否定
“半包使 RX 永久不前进”的假设。保持 RX parser、intent 数与 try_lock 不变，
修复配置及隔离额外协议 owner 后 OOB OPEN 已成功，支持配置/地址映射方向。
尚不能把旧轮复位精确命名为 watchdog、DSP fatal 或总线错误。
Android 读回 bootreason 为 `bootloader`，pstore 为空；该值不能反推旧轮复位源。

## 后续

下一轮只把 `marblehalcheck=1` 改为 `0`，复用同一源码/内核，保持不开功放、
最多 30 个数字 buffer；验证 PREPARE/START/STOP 与严格 buffer 归还，另冻判据。
