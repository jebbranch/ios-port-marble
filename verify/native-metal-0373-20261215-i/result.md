# 0373 I 已证实 8333 µs 定时器，息屏后停在首个 CPU 的 halt 请求

2026-12-15 台北时间。[判据](criteria.md) 已在启动前提交为 `a9f67b8`。启动前工作树干净，
复核目标为 Recovery 中的 marble，HX 块大小 4096 B，空闲 395619 块。旧 ring 为 310665 B、seq 171，
与 H 结束时一致。再次核对 585 B 命令行中的 `marblefb_hz=120 marbletime=1797271083` 与镜像
SHA-256 `00a4f7f6a880152d6cdde72dd7fb9d7a64fd3b769ab3e945a1991aa067c8a9fc`。

- 02:03:49 从 Recovery 进入引导器，02:03:55.634 主机识别到 Android（18d1:d00d）。
  仅执行一次 `fastboot boot`，发送 123416 KB 用时 2.893 秒，启动用时 0.107 秒，均为 `OKAY`，
  总计 3.067 秒。没有刷写 Android 分区。
- 02:04:00.444 引导器断开。02:04:45.602 同一端口以 480 Mbps 枚举为 iPhone（05ac:12a8，
  bcdDevice 0x1006），相隔 45.158 秒。读取类型 0x0f 描述符四次返回 `0xe0005000`。主机选择配置 5，
  02:04:49.237 报 `0xe00002d6`，与 H 一致。02:04:57 主机设备树仍可见 iPhone。

操作者无法目测是否达到 120 Hz，反馈息屏后按键无法唤醒，表现像 GPU 死机。已回 Recovery，不重复启动。
有效窗口 SWEETLOG v1，seq 118，279684 B，未回卷，与解码文件逐字节相同，SHA-256
`ed1afd07f725d38c405498b318da1debde92585877380cf121702c699cf7ba20`。唯一 `marbletime=1797271083`
与完整命令行匹配。HX 仍有 400973 个空闲块。

## 刷新和绘制

- 第 120 行 `MARBLE FB RATECFG: hz=120 tick_us=8333 flush_ticks=1`。35 个连续 RATE1 窗口覆盖
  202659557 µs，完成 1610 次拷贝，末次 `total=1611`。中位数 54.42 次/秒，最高 60.75 次/秒，仅
  一个窗口超过 60。`bad=1 busy=0 drop=15 gap50=22`。末次 SYNC1 `ok=1560 defer=862 drop=15 bad=1 late=3`，
  COST1 平均 1573 µs，最高 3036 µs。没有持续 120 FPS 的证据，未测面板扫屏频率。
- 28 次成功 SYNC1 均 `div=1 held=1 k=2 B=10368000`，非零目标都已退休。12 条 IB1、21 条方法 5
  LOCK1 全为 `scan=0`。两次 blit 均 status 4，读回 ab、54 且 `bad=0 guard=0`。backboardd、SpringBoard
  分别 16 和 5 个成功提交，backboardd 13 个完成样本均退休，最后到 n=2048。未见两进程崩溃、
  SMMU SNAP/OWNER、GPU 恢复或内核 panic。另有 dasd 等进程崩溃记录。

## 未唤醒的证据链

第 1125、1172 行有一次正常的 display off/on。第 3608 行按键后 display off，随后 locationd 和
sharingd 通知超时，仍收到 `DK: allowPowerChange`。第 3624–3625 行 `IOCPUSleepKernel enter` 后是
`MARBLE CPU: cpu=7 parking (halt)`。第 4419–4464 行仍有两对电源键按下、松开及 HID 上报，USB
与进程采样也继续工作。窗口内再无 `IOCPUSleepKernel exit`、display on 或提交完成。

XNU 8796 的 `IOCPUSleepKernel` 顺序调用各目标的 `haltCPU()`，对象编号 7 仅代表目标。实机树
`fbc9d74` 的该函数在调用者上屏蔽虚拟定时器、Group 1 和中断后永久 WFI，未通过 `processor_exit`
切换到目标核，首个请求就无法返回。标准补丁链同一处仍为 panic 占位。两种实现都阻断系统唤醒。
尚无证据表明这一次是 GPU 自身挂死，需在完整 PM 返回后检查首个新帧。
