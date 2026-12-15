# 0377 K 已临时启动，Mac 两次选中配置 5，usbmuxd 尚未列出设备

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

## 当前判决与待回收项

主机 USB 枚举和配置通过。usbmuxd 收到连接事件，但持续可用的 USB 条目、真实机型和版本读取、助手软件识别均未通过验证。
K 对外声明一项配置、值为 5，[真机记录](../../docs/handoff/real-iphone-usb-dump.txt) 声明五项。
该差异能否解释守护进程报错，需先看两段 CTRL1/MUX1，核对配置请求值、状态完成、VERSION、首个 IN 完成及 SETUP 的先后。

[J](../native-metal-0374-20261215-j/result.md) 首次枚举至断开为 96.256 秒，K 为 95.701 秒。
J 的 Q6 完成和随后 USB reset 分别在日志第 2186、2190 行。K 需核对同一事件顺序，时间接近不足以确定原因。
交接时未结束交互测试。回 Recovery 后先核完整命令行与 ring 身份，再判读 UI/GPU LIVE1、PM IRQ1、POWER1 和 WAKE1。
