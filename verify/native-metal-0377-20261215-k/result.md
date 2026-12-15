# 0377 K 两次完成配置 5 和 VERSION，首选配置回复与描述符冲突

2026-12-15 台北时间。[判据](criteria.md) 已于启动前提交为 `f99465f`。Recovery 只读预检与交接前复检一致，
HX 空闲 387084 块，旧 ring 1303098 B、seq 1022。核过镜像 SHA-256
`4a66f0260ed2df08b2242ff370ee02a4ffdb80a426b46b08837709f9be41905e`，`marbletime=1797295231`。
只执行一次 RAM 启动，保持 KEEPALIVE。未刷写启动分区，未发起配对。

## Mac 端时间线

- 08:44:18 请求 Recovery 进入 bootloader。08:44:25.099 同端口出现 `18d1:d00d`，发送 123432 KB
  用时 2.956 秒，Booting 用时 0.107 秒，两步均 OKAY，合计 3.094 秒。08:44:29.947 引导器离线。
- 08:45:14.961 同端口以 480 Mbps 枚举 `05ac:12a8`，08:45:14.965 内核记录
  `AppleUSBCDCCompositeDevice selected configuration 5`。IORegistry 确认当前配置 5，PTP、Apple USB Multiplexor、
  NCM Control、NCM Data 均出现，接口 1 为 255/254/2、两个端点。类型 0x0f 的四次读取仍报 `0xe0005000`。
- 08:45:15.020 usbmuxd 记录设备连接。08:45:20.023 起 `SetConfiguration` 约每 5 秒报 `kIOReturnNotFound`，
  首次断开前共 19 次。首次还报 `MuxVersionInput couldn't send log level packet`。Mac 的 MobileDevice 连接
  62078 时本机已找不到对应设备，返回 `0xe8000084`。本轮没有证据证明请求到达手机里的 lockdownd。
- 08:46:50.662 主机记录端口断开，距首次枚举 95.701 秒。08:46:50.957 端口重新连接，08:46:51.476
  再次枚举 iPhone，08:46:51.478 再次选中配置 5。断开至重新枚举为 0.814 秒。08:46:51.522 usbmuxd
  记录连接，5 秒后重现相同错误。这里是同一次启动中的 USB 重连。
- 08:48:00–08:48:16，`Listen` 返回 0，未观察到目标位置的 USB 加入通知。接口 1 在这段时间内的 120 次
  采样均未见 usbmuxd 独占或接口级用户客户端。08:48:17 IORegistry 测试标识匹配、`SupportsIPhoneOS=Yes`、
  当前配置 5，`ListDevices` 全部 USB 条目为 0。`lockdown_probe.py` 和 `--list-only` 都停在列表阶段。

## Recovery 回收及判决

08:48:37.102 主机记录 iPhone 离线，08:48:50.566 枚举 Redmi。操作者确认已重启。Recovery 只读复检 HX 空闲
394898 块。`logs/ring-native-metal-0377-20261215-k.txt` 有效 334981 B、seq 203、5094 行，原始区和解码结果
一致，第 723 行唯一身份 `1797295231` 与完整命令行匹配。

- 两次均完成 `armed → set-complete → get-complete → version rc=8 → first-in-complete`，见第 334–420、
  3415–3422 行。首次重置前 `rx=2 tx=1 bad=0`，两次都没到 mux 的 `setup` 或 TCP。EP0 的 SET/GET 已完成，
  不能把这次守护进程错误归为 J 的控制端点冲突。也没有证据表明手机的 lockdownd 拒绝连接。
- 第 401 行 `c0/45 value=0 index=0 len=4`。本机 MobileDevice 的 usbmuxd（SHA-256
  `fe66dc9842b418d3faedf9dd3a376f23c61681888b3f7c6b45cb1f160fab7ffb`）arm64e 在 `0x10000e45c` 发起该请求，
  `0x10000e7e0` 起读取配置偏好，`0x10000eab8` 对比当前配置，`0x10000ebc4` 先释放现有连接再切配置，
  `0x10000ec68` 设置 5 秒轮询。K 返回 `3b 7a 09 00`，前三项没有一项等于唯一可用的配置 5。旧 ECID 解读有误。
  `0x10000b024` 将当前日志等级作为协议 2 的一字节载荷写出。K 只认 7，这一兼容性问题在本轮还未走到。
- 8/8 SGI1、两次 blit 及 native-v2 result=0，RATECFG 120/8333/1，62 个 IB1/LOCK1 样本均 scan=0。
  操作者报告卡顿集中在启动初期，随后恢复。194 对连续 UI/GPU 心跳，22 个在途样本 id 均不同，最长 9 ms，
  最后一个心跳 swap=4031/4031、copies=3903、live=0。MobileTimer 出现在进程列表，末五个统计窗口各有
  60–62 次拷贝。未捕获持续阻塞。四次亮屏均有同代 WAKE1，未进入 IOCPUSleepKernel，本轮无提前唤醒样本。

[J](../native-metal-0374-20261215-j/result.md) 首次枚举至断开为 96.256 秒，K 为 95.701 秒。
J 的 Q6 完成和随后 USB reset 分别在日志第 2186、2190 行，K 对应第 3412、3415 行。先后关系不足以确定原因。
K 已能在总线复位后重新完成配置及 VERSION。下一轮保持描述符和 Q6 时序，验证修正首选配置后接口能否保持连接。
