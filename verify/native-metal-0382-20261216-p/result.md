# 0382 P：1203 发送成功，40 次 H2 生命周期均未接收请求

2026-12-16 台北时间。操作者明确授权设备已连接后直接启动，不增加额外校验。
沿用已完成的本地核验和已提交判据。设备经 adb 从 device 状态重启至 bootloader，
22:09:07 发起 `fastboot boot images/native-metal-0382-20261216-p.img`。
发送 123456 KB 返回 OKAY（2.895 秒），Booting 返回 OKAY（0.107 秒），总计 3.060 秒。
本轮只启动一次，没有刷写。

操作者报告没有出现信任提示，已手动重启到 Recovery。22:18 取回日志；本轮不再启动。
未取得 Finder 成功识别或原生服务查询回复，90 分钟自动复位也未经验证。

## 有效窗口与结果

`SWEETLOG` v1，total=509086 B、seq=404，未环绕；原始 4198400 B 区域的 SHA-256 为
`c00b311d97ef6a16c1b7f417565499be2077955bb8c9f30acb80f1f60fbb0d73`。
原始窗口与解码文本相同，启动身份 `1797416673`、509 B 参数、CFG1、LD1 和 SMP2 均匹配。
LD1 解析接受 41 个 actor（一个 lockdownd 和 40 个 H2），没有 limit/drop 或初始事件缺项。

| 同窗口证据 | 结果与边界 |
|---|---|
| lockdownd PID 75，TID 368，1203 | 单调时间 62861277–62861288 µs 的 ph=8/1/2/3 齐全，发送 rc=0。随后 62861290 µs 进入接收等待。发送成功不表示 H2 已接收。 |
| H2 的 1203/1303 | 40 个生命周期的退出计数均为 req=0/0、rep=0/0；没有 1203 出队、复制回 H2 或 1303 发送。 |
| H2 退出 | 40 次均 self=1、rv=0，PC=`0x211ac6508`、LR=`0x1dd108400`，主程序地址各自有效。首个观察到的 IPC 至退出为 1225.870 ms，其余最小/中位/最大为 13.227/20.337/38.541 ms。这不是 exec 至退出的完整运行时长。 |
| lockdownd 采样 | s=0/1/2 都采到 PID 75 的两个线程，扫描数分别 225/223/228；主线程全部 PC/LR/SP/11 个帧一致，仍在 O 已定位的 FairPlayGetHWInfo 同步消息调用。 |
| USB FLOW1 | open/write/no-reply 各 17 条；末尾 tosvc=4947、fromsvc=0、usb_in=0。只证明本地套接字接受字节且没有观察到服务回复。 |

同版缓存的 Mach-O 符号表确认退出 PC 位于 `libsystem_kernel.__exit+8`（syscall 1 之后），
LR 对应 `libsystem_c.exit+0x34` 的返回地址。仅找最近本地符号会误标成 `gettimeofday` / `tzload`，
必须用导出符号和指令复核。这个封装地址没有给出 H2 内部选择退出的分支。

## 下一步

本地入口追踪已在 2026-12-18 完成一轮：H2 查询 `com_apple_driver_FairPlayIOKit`，P 预链接清单不含该 kext；
这仍只是候选原因。0383 Q 已用已有 `marbleiolog` 准备按进程记录真实匹配结果和 `IOServiceOpen` 返回值，
GPU/Metal 关闭，尚未启动，需操作者授权。见 [Q 本地结果](../native-metal-0383-20261218-q/local-result.md)
和[冻结判据](../native-metal-0383-20261218-q/criteria.md)。不改配对、证书或信任决定。

```sh
python3 -I -B tools/read_lockdown_diag.py logs/raw/ring-native-metal-0382-20261216-p.bin 1797416673 \
  --text logs/ring-native-metal-0382-20261216-p.txt
python3 -I -B tools/read_sample_ring.py logs/raw/ring-native-metal-0382-20261216-p.bin 1797416673 \
  --text logs/ring-native-metal-0382-20261216-p.txt
```
