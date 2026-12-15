# 0377 K · 界面卡死、提前唤醒与 USB 配置 5

2026-12-15，台北时间。对照为 [0374 J](../native-metal-0374-20261215-j/result.md)。
0375 `fdcb5bc` 和 0376 `6098489` 分别增加独立进度与唤醒采样。0377 `20f2110` 修正物理端点与 FIFO，
分离 USB mux 和 ECM。运行参数只改 `marbleusb=2` 为 `3` 和时间戳。保留八核、120 Hz 软件定时器、
休眠保护、Metal 用户态和固件。USB 活动变化也可能影响唤醒，不能单靠前后差异归因。
用户授权从 Recovery 对指定 marble 执行一次 `fastboot -s "$SERIAL" boot`，KEEPALIVE，手动结束。
不刷分区，不主动断电或调频，不热挂探针，不主动配对。

## 启动前证据

- `test_retained_sleep.py`、`test_fb_owner_fence.py`、`test_gpu_ib_diagnostics.py` 和 `test_usb_mux.py`
  通过重放、严格编译和主机模拟。标准与实机 USB 都覆盖配置 5、EP0 状态完成、拆合包、重连和停止失败。
  `lockdown_probe.py` 的分段回复模拟通过，能拒绝仅网络设备、重复目标、连接拒绝及版本错误。Recovery 匹配为 0。
- 实机源码 `0f17be1`。raw 19781712 B，SHA-256 `69827c1728df4651aa2d03489221e31be42fb57364666f1f3c83f6a9686aaa42`。
  仅 `0x57f388` 的 CNTP_CTL 替换为 NOP，结果 `a759b5762f782d1889ed5f3356e62afcfa6b2611467948c13a2553e36209c9d5`。
  两套预链接逐文件一致，391107 条重定位、0 未解析。与 J 相比预链接只变 `prelink.rel`，
  SHA-256 `bfceb43f0d317d835d5aad503727bed89660964860ef728fe3242163b7fe1e35`。
  独立 RAMDisk 与镜像中 95541484 B 完全一致，`5d25036b9be0a9e9902ece4288e412f7e7c6dd0b317f7998d1406433028c6dc1`。
- `4ab27f4` 验证 J、K。K 镜像 126394368 B，SHA-256 `4a66f0260ed2df08b2242ff370ee02a4ffdb80a426b46b08837709f9be41905e`。
  命令行 585 B，`marbletime=1797295231`，`marblebufs=30 marbleamp=0`，`marblelisten=0`，无自动复位。
  校验 10 个内核段、37 个文件、3 份签名和 5 条新增完整标记。逐项拒绝旧时间、内核、基线、重定位表、
  错误 USB 模式、频率、自动复位预期及缺失标记。Recovery 只读检查 HX 4096 B，空闲 387084 块，旧 ring 1303098 B、seq 1022。

```sh
python3 -I tools/verify_native_metal.py images/native-metal-0377-20261215-k.img 1797295231 \
  --kernel 0377 --base out/native-metal-0377-20261215-k --keepalive --fb-hz 120
python3 -I tools/lockdown_probe.py --list-only
python3 -I tools/lockdown_probe.py
```

## 实机判据

1. 分别记录引导交接、同端口 USB 枚举和操作者所见。回 Recovery 后先核有效 ring、完整命令行与唯一身份
   `1797295231`，不符不归因。核对 RATECFG 120/8333/1、scan=0、绘制、触控及 panic、GPU 故障。
2. 桌面滑动作为对照，息屏 20–40 秒后短按电源键，重复两三次，最后打开时钟。若失去响应留约 10 秒供落盘。
   按同一 b 配对 UI/GPU LIVE1，观察 vs、swap 进出、copies、f、q 及同一在途 id 的 pid、m、phase、ms、lost。
   若 ms 持续增长，2 指等待锁，3 指锁内执行。vs 前进但 swap 停止时查合成链。单凭 fence 年龄或心跳消失不判死锁。
3. 按 cycle 关联 PM S1、IRQ1、八核 park/resume、online=255 与 PM 退出。区分 -2 连续提前唤醒、-1 读取失败、
   0 到期与 1 检出按键。核对 waits、short、run、first/last、same、gap、badcv、end。记录 pending INTID 分布，
   不把单次采样当根因。结合实际等待时间、按键、POWER1 和同代 WAKE1 的 held=1、非零已退休 fence、B=10368000 判断恢复。
4. USB 逐层核验同端口 `05ac:12a8`、480 Mbps、配置 5 和接口、usbmuxd 唯一 USB 目标、Connect 62078、
   QueryType `com.apple.mobile.lockdown`、GetValue `iPhone10,3 / 16.7.16 / 20H392` 和助手软件实际显示。
   对照 CTRL1、MUX1 的 set-complete、version、setup、loopback-connected、service-reply 及复位和错误。
   分开报告各层。助手信任、PTP、NCM 和其他服务不由设备名称或版本读取推断。
