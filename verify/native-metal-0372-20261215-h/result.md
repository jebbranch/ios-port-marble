# 0372 H 已以 60 Hz 临时启动，桌面交互待用户确认

2026-12-15 台北时间。H 的判据已在启动前提交为 `53a8df3`。启动前再次完成 Recovery 只读预检：
设备为 marble、HX/HFSX、4096 B block，空闲 406287 blocks，旧 ring 为 G 的 287723 B、seq 230。
工作树干净，镜像 SHA-256 为
`53915c3fdd9b6c3bbcf66218295f297a4129a688724e3574e97c66f2cc4ab07f`，身份为
`marbletime=1797268110`，命令行 584 字节并含 `marblefb_hz=60`。

- 唯一一次 `fastboot boot` 发送 123416 KB 用时 2.876 s，启动用时 0.106 s，均返回 `OKAY`，
  总计 3.032 s。仍是 RAM-only 启动，没有刷写 Android 分区。
- 01:16:16.741 同一 USB 端口先枚举为 Android（18d1:d00d，480 Mbps）；01:17:06.743
  枚举为 iPhone（05ac:12a8，bcdDevice 0x1006，480 Mbps），同端口交接约 50 s。主机选择
  配置 5，01:17:10.372 报 `0xe00002d6`，与 G/F 的配置失败一致。

H 保持 iOS 运行中，尚未拉取本轮 ring。请在桌面上重复 G 轮场景：首次上滑、连续下拉控制中心、
打开设置后返回桌面、熄屏再亮屏，并观察滚动、动画、花屏、黑闪、冻结和触控响应。用户反馈后回
Recovery，再核对 `marbletime=1797268110`、`div=1` 的 SYNC1、`scan=0` 的 IB1/LOCK1 和
RATE1/COST1 窗口。
