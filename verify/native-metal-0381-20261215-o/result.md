# 0381 O 实测 · 两次采样均停在 FairPlayGetHWInfo 的同步 Mach 调用

2026-12-15，台北时间。[启动判据](criteria.md) 在开机前提交为 `53ddf6d`。本轮定位到 `lockdownd`
启动时等待的位置。Mac 端 `QueryType` 仍然超时。使用者确认手动重启，未验证 90 分钟自动复位，
未取得本轮信任弹窗或 Finder 成功识别的反馈。

## 启动与回收

两次只读预检完全一致。15:13:20 从 Recovery 进入引导程序。15:13:26 核对目标后只执行一次 RAM 启动，
发送 123440 KB 用时 2.891 秒，Booting 用时 0.107 秒，均返回 OKAY，15:13:29 完成交接。
15:18:39 Mac 记录 iPhone 断开。15:18:52 同端口枚举为 Redmi，15:18:53 收到 Recovery 通知。
没有刷写启动分区、主动配对或再次开机。

`SWEETLOG` v1 有效窗口 315199 B，seq 263，4191 行，未环绕。原始窗口与解码文本逐字节一致，
SHA-256 `3ab1b20ad2d9be7dfdd04af9f0636fc826f424f928934f997c9af4aa7895008b`。
五处 `marbletime` 均为 `1797318352`，第 768 行完整匹配 494 B 参数。第 204 行 CFG1 八项都与预期相符，
第 206 行 SMP2 目标 `lockdownd`、rc=0，第 232 行等待 5400000 ms。未见 `PSCI SYSTEM_RESET` 或 `panic(cpu`。

## USB 分项结果

| 观察 | 结果 |
|---|---|
| Mac 同一物理端口 | 15:14:16 和 15:14:52 两次枚举为 480 Mbps iPhone，选中配置 5。重连后接口 1 由 usbmuxd 独占。 |
| Mac 服务检查 | 15:15:12 系统报 `kAMDTimeOutError`。15:16:39.840 匹配目标 USB 项，62078 连接成功，用时 3.16 ms。发送一次 289 B QueryType，15:17:03.846 等待 24.002 秒共收到 0 B。窗口内无断开，未继续版本查询。 |
| 设备协商 | PREF1 六次均为 5，VERSION、首个 IN 完成、SETUP 各两次。LINK1 三次 active 为 1、0、1，rc 均为 0。 |
| 设备转发 | 18 次本地连接。FLOW1 的 open、write、no-reply 各 18 条，win 均为 131072。最后 tosvc=5522，全部记录 fromsvc=0、usb_in=0。未达到 RUN1 输出阈值。 |

`write` 只记每条连接的首次写入，合计 5242 B。第一条首次 4 B，至 no-reply 时已写 284 B，
其余 280 B 正好补足 5522 B。18 条 no-reply 的 wrote 之和也为 5522 B。第 2869 行 289 B 写入在两次采样之间，
与主机请求大小相符。并发时 conn 计数会重复，不能据此唯一标识请求。套接字接受字节不能证明进程已读到请求。

## 服务采样

[重组工具](../../tools/read_sample_ring.py) 校验原始窗口、序号、计数、分段和填充。第 2549 至 2565 行和
3142 至 3158 行分别夹在 UI 心跳 88/89 和 208/209 之间。两轮各匹配并采到同一个 PID 75，分别扫描 222 和
220 个进程。两次 task 数据、两个线程的 PC、LR、SP 和所有帧逐项一致，skip=0、excess=0。没有缺段。

- TID 333 的栈可回溯到 dyld `start`，n=11，含末尾空返回地址，stop=end。两次均在 `lockstart_local`
  内的 `create_cesm_context` 获取硬件信息，进入 `mach_msg` → `mach_msg_overwrite` → `mach_msg2_internal`
  → `mach_msg2_trap`。这条路径先于 `FairPlayInitContext`、证书读取和 `remote_worker`。
- TID 452 的 n=1，stop=end，位于 `start_wqthread` → `_pthread_wqthread` → `__workq_kernreturn`。
  工作线程等待本身不用于判断服务阻塞。
- 同一台设备的服务日志由 186640 B 增至 187636 B。新增的 996 B 只有一段启动记录，最后一行仍是
  `_load_product_type: using Raptor Certs`。这份日志没有启动编号，作为旁证。

### 调用位置复核

实机 `lockdownd` 的 SHA-256 与[先前核对的 20H392 原件](../../docs/handoff/usb-lockdown-20H392.md)相同。
主程序用 `返回地址 - mh + __TEXT.vmaddr - 4` 还原调用点。共享缓存用同轮的 slide，PC 不减 4。
从同版系统缓存的 Mach-O 符号表核实导出函数，用 UUID 匹配的本地符号表补充 `dyld` 的 `start`。
只找最近的本地符号会把 syscall stub 误标到不相关的前一个函数。

| 核对点 | 证据 |
|---|---|
| 主程序调用序列 | 相对 `__TEXT` 的外到内调用点为 `+0xddf4`、`+0x10e54`、`+0x110bc`、`+0x51098`、`+0x34a70`、`+0x599e4`、`+0x2b6e4`。最后一处调入 `_mach_msg`。 |
| 当前初始化步骤 | `+0x110bc` 调用后的异常分支引用 `FairPlayGetHWInfo failed`，后续 `+0x110f4` 的异常分支才引用 `FairPlayInitContext failed`。用字符串标注已去符号的函数，未观测到错误返回值。 |
| IPC 类型 | 请求 ID 1203，预期回复 1303，正常回复 52 B。选项 3 为同时发送和接收，未设置发送或接收超时。两次取样落在同一调用点，无法区分发送与等回复，也无法排除中间曾重试。 |
| 服务端候选 | 实机 `fairplayd.H2` 的 MIG 表含 1200 至 1203 四项，四个入口都落在可执行代码范围内。1203 的最大回复为 52 B，与客户端吻合。现有样本没有记录实际端口持有者或接收事件。 |

## 下一步的区分条件

Recovery 只读核对确认 `/usr/sbin/fairplayd.H2` 文件存在且有执行权限。实机的启动缓存保留了任务、
`KeepAlive` 及 Mach 服务声明，已检查的 `disabled.plist` 未列出该服务。O 第 3669 至 4108 行的
一次快照（扫描 PID 1 至 700，219 个进程）可见 `lockdownd`，没有 `fairplayd.H2`。另核对同日 G 至 M
七个启动身份匹配的日志，进程快照结果一致。单次快照会漏掉短命进程，不能推断从未启动或必然崩溃。

若后续继续上机，优先核对 `fairplayd.H2` 的启动、退出状态及该请求的收发计数，区分未拉起、短时退出和
请求处理未完成。只需事件、时间和计数。保留原始服务、用户确认和信任流程。收到有效 QueryType 回复后再验机型、版本、Finder 和信任提示。
