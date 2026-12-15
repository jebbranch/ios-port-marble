# 0378 L 通过 USB 列表和 62078 连接，QueryType 未收到首字节

2026-12-15 台北时间。[判据](criteria.md) 在启动前提交为 `6d128f1`。三次只读预检一致，目标为 Recovery
中的 marble，HX 空闲 394898 块，旧日志 334981 B、seq 203。启动前再次验证设备、实际镜像 SHA-256
`27a842140554d6df2a830d6cfb7eea7d61475e3448446229bbccf49d9212e329` 和判据提交。

09:42:10 从 Recovery 请求进入 bootloader，09:42:16 精确匹配后执行一次 `fastboot boot`。
发送 123432 KB 用时 2.893 秒，Booting 用时 0.107 秒，均返回 OKAY，共 3.082 秒。09:42:19 交接成功。
没有刷写启动分区。镜像身份 `1797298048`，`marblereboot=1`，ADSP 等待 5400000 ms。
交接后 90 分钟为 11:12:19，另需考虑内核启动、Q6 处理和休眠时间。实际复位时间未确认。

按操作者要求交接后停止轮询。收到“并没有”的反馈后恢复一次性只读检查。暂按未见信任提示记录，
Finder 和第三方助手各自的界面状态未确认。未发送 Pair、StartSession 或写入配对材料。

## Mac 端记录

- 主机 USB 日志显示，09:43:05.788 在 `0x00100000` 枚举为 `05ac:12a8`，480 Mbps，
  09:43:05.791 选中配置 5。09:43:05.851 usbmuxd 记录连接，早期 DeviceID 2357 的 62078 请求失败。
- 09:50:34.271 主机记端口断开。09:57:03.122 同端口重新枚举，03.125 配置 5，03.172 usbmuxd 连接。
  未判断断开的原因。两次各有四条 BOS `0xe0005000`，均继续完成配置。至 10:08 的 usbmuxd 日志中
  未见 K 的 `SetConfiguration` 或 `MuxVersionInput` 错误。L 的 Q6 延时与 K 不同。
- 09:57:23.181，usbmuxd 内的 MobileDevice 对 DeviceID 2363 报 `0xe800000c (kAMDTimeOutError)`，
  随后 AMPDeviceDiscoveryAgent 对同一 ID 还有 `Connection refused (61)`。不能将早期拒绝外推到所有请求。
- 09:58:25 `python3 -I tools/lockdown_probe.py --list-only` 首次精确匹配 USB 项。10:08 查到接口 1 的
  `UsbExclusiveOwner` 和 `AppleUSBHostInterfaceUserClient` 均为 usbmuxd。再次核对 `ConnectionType=USB`，
  `ProductID=4776`、`LocationID=1048576`、`DeviceID=2363`。排除另一物理端口和旧 Network ID。
- 10:08 `python3 -I tools/lockdown_probe.py` 通过 Connect，`stage=QueryType` 等待 6 秒后超时。
  10:13:08 另做一次限时只读验证，同一 ID 的 `Result Number=0` 用时 4.48 ms。向 Mac 上的 usbmuxd
  写入带长度的 QueryType 共 289 B，至 10:13:32 累计收到 **0 B**，连 4 B 长度字段也未收到。

能确认 Mac 接纳了 USB 设备、62078 曾连接成功。尚未验证请求是否送达服务进程或回复是否到达 USB IN。
未进入 GetValue，未取得机型、版本和 Build。没有配对拒绝证据。

## 回到 Recovery 后的日志

`SWEETLOG` v1 未环绕，1405224 B、seq 1810，原始有效窗口与文本逐字节一致。两处身份均为
`1797298048`，完整参数匹配一次。ADSP 记录等待 5400000 ms。11 条 PREF1 均为 current=5、
preferred=5、device=0、default=0、mode=0。一次总线复位前后均有 VERSION、首个 IN 完成和 SETUP。
RUN1 的 `v=2 setup=2 syn=76 connected=26 replies=0 refused=50 err=55` 与可见连接和拒绝计数相符。
未见 `service-reply`。L 没有按字节记录请求写入，无法判断服务是否读取了主机请求。
未见 `MARBLE GPU: PSCI SYSTEM_RESET`，仅能确认已回 Recovery，复位原因待定。
