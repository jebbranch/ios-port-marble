# 0383 Q 实机：FairPlayIOKit 零匹配，H2 在 1203 前退出

2026-12-18。0383 Q 按冻结判据只执行一次 RAM-only `fastboot boot`，没有刷写分区。
`Sending` 107544 KB 与 `Booting` 均返回 `OKAY`。设备随后运行到 iOS 用户态；采集时 ADB
已显示 Recovery。ring 覆盖约 374 秒的单调时间，设备返回 Recovery 的具体触发原因未从本轮证据确定。

## 启动前与 ring 身份

- 目标：serial `2aa26095`，fastboot product `marble`；`max-download-size=805306368`。
- 只读 HFSX 预检：卷头 `HX`、版本 5、allocation block 4096 B、total 4194304、free 379681。
- 候选：`images/lockdown-iokit-0383-20261218-q.img`，SHA-256
  `cca284ea677ae2b5ae26f33d0ceaf33ddc22fcdc3797f4d9ae8621376645383e`，110125056 B。
- 镜像参数为 512 B，身份 `marbletime=1797571862`；保留 `marbleiolog=fairplayd.H2`、
  `marblelddiag=1`、`marblegpu=0`、`marblemetal=0`、`marblesample=-`。
- Recovery 回收的新 ring：`SWEETLOG` v1，`total=355956`、`seq=292`，未环绕；
  `CFG1 marbletime=1797571862` 与 cmdline 相符。
- `tools/read_lockdown_diag.py` 校验通过：30 个 actor（lockdownd 1 个、fairplayd.H2 29 个），
  没有 LD1 limit/drop/truncation。

## 判据结果

29 次 H2 生命周期都有真实 IOKit 匹配记录。每次查询的字典均含
`IOProviderClass=com_apple_driver_FairPlayIOKit`，每次结果均为 `0 found`；
之后 29 次都以 `exit(0)` 退出，没有 `IOServiceOpen` 记录。29 个 H2 actor 的 IPC 计数
`txreq/rxreq/txrep/rxrep` 全为 0。

lockdownd PID 73 在同一 ring 窗口内对消息 1203 完成客户端发送（`client_1203_sent=1`），
但 H2 侧 `server_1203_dequeued=0`、`server_1203_copied=0`，也没有 1303。首个 H2 在
`us=94036548` 退出；lockdownd 约 0.97 秒后于 `us=95004088` 发起 1203。后续 H2 重启
仍重复零匹配和 `exit(0)`。

因此本轮满足冻结判据的阳性分支：**实机确认 FairPlayIOKit 匹配项缺失，并强力支持它是
H2 在处理 1203 前退出的直接启动门槛。** 这不证明把 Apple kext 加入异构内核就能安全启动，
也不代表 FairPlay 业务请求已成功。

## 与 USB / Metal 的关系

GPU/Metal 保持关闭；整个 ring 的 `MARBLE GPU LIVE1` 均为 `calls=0/0 sub=0/0`。
在这个没有 Metal/GPU 活动的窗口里，USB FLOW1 仍记录 `link=1`、5 个本地连接、
累计 `tosvc=1189` B，但 `fromsvc=0`、`usb_in=0`。因此，Metal 不是这次 USB 无回复现象的
必要条件，当前证据不支持“Metal 干扰 USB”。USB 链路能建立、请求字节能写入本地服务，
但没有应用层回复；这与 lockdownd 等待未运行到位的 H2 服务相符，二者的因果链尚不能仅凭
本轮日志完全证明。

## 后续边界

- Q 已用一次，不重跑；本轮没有写入设备分区，GPU/Metal 实测预算未消耗。
- 不直接把 `FairPlayIOKit` 塞入 0382 预链接；现有构建工具仍报告 34 个不可安全捕获的重定位值。
- 下一步限于本地分析如何安全提供所需服务或处理依赖；若要再上机，先建立新的单变量候选与冻结判据，并重新取得明确授权。

原始采集文件保留在本机忽略目录：`logs/raw/ring-native-metal-0383-20261218-q.bin`；
解码文本为 `logs/ring-native-metal-0383-20261218-q.txt`。完整 IPC 汇总由
`python3 -I -B tools/read_lockdown_diag.py <raw-ring> 1797571862 --text <decoded-ring>` 复现。
