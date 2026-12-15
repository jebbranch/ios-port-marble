# 0381 O · 确认 lockdownd 在启动阶段的执行位置

2026-12-15 台北时间。操作者同意上机验证。仅对指定的 marble 执行一次 `fastboot boot`，不刷写、不主动配对、
不修改信任设置。沿用 [M](../native-metal-0379-20261215-m/result.md) 的用户态、USB、音频上限、120 Hz
和 90 分钟复位配置。0380 N 没有上机。O 沿用 N 的 m1 和采样目标，改为分段直写持久化日志。
本轮用于定位服务的执行阶段，未改动服务本身。只做限次的主机端只读检查，保留操作者的交互时间。

## 启动前证据

- `029e541` 与实机构建树 `45a4752` 的两文件差异逐字节相同。标准树和构建树均通过严格语法与格式检查、
  ASan、UBSan、40 轮模拟、锁和引用计数测试。每轮 16 帧，最长单次写入 127 B。两套 USB 回归通过。
- `7a374b1` 核对 0380 N 和 0381 O。O 原始内核 19804328 B，SHA-256
  `8f9ecda63f94b19c778d48674a77a14f3eada65c68949a23e3de37af0d41c5ed`。唯一 CNTP_CTL 在 `0x57f388`，
  改为 NOP 后为 `0d6b01fc4ad3bed4b3c6940f09a6ab95ac9e22953a34a1bdfa052be6fbadfc32`。
  两套 prelink 相同，391107 项，未解析 0。独立 RAMDisk 与镜像中的内容一致，10 个内核段、37 项文件、
  三个签名、CFG1 和 11 条 SMP2 标记通过。真实 PE 解析器在 M、N、O 上得到预期值。
- `native-metal-0381-20261215-o.img` 为 126402560 B，SHA-256
  `087479dc0886092d0e3fe9561e52d8a7e1060c802695a418ad5db8e6903850d7`。实读 494 B，
  `marbletime=1797318352 marblecfg=m1 marblesample=lockdownd marbleusb=3 marblebufs=30 marbleamp=0`
  及 `marblelisten=0 marblereboot=1 marbleadspdelay=5400000` 均符合预期。
- `5251c95` 从实际采样代码的模拟输出重组 640 帧，验证环绕、旧尾部和 11 种异常。用 M 原始日志验证身份拒绝。
  Recovery 首次只读检查为 HX，块大小 4096 B，空闲 380519 块。旧日志 374621 B，seq 370，电量 100%。

## 判据

| 观察 | 可作出的判断 |
|---|---|
| 序列号及目标匹配，发送和 Booting 均 OKAY | 完成一次 RAM 启动交接。Mac 同端口枚举、进入桌面、操作者看到的信任提示分别记录。 |
| 同端口 iPhone、配置 5、精确匹配的 USB 项、62078 连接、QueryType 回复 | 逐项判断。QueryType 有效后才检查公开的机型、系统和 Build。无回复不能推断用户拒绝。 |
| SWEETLOG 有效窗口与解码文本一致，所有可见身份均为 `1797318352` | 只分析该窗口。核对完整命令行、CFG1 八项和 arm 的目标、rc。环绕导致早期记录丢失时列为缺证。 |
| 同轮 begin/done，匹配、采样及线程计数一致，四帧一组按轮次/PID/TID 连续可重组 | 分开记录未匹配、无寄存器、漏采、回溯停止原因。截断、缺组、混入旧身份的样本不用于归因。 |
| 至少两轮可定位到同一个进程和线程，主程序和共享缓存按各自基址还原 | 重复调用链支持持续等待的判断。若已进入事件循环，转查实际收发。单次栈或普通工作线程等待均不足以下结论。 |
| LINK1、FLOW1、RUN1、复位标记 | 区分接口状态发布、请求写入、回复入队和 USB IN 完成。仅据同身份的复位标记确认计时复位路径。 |

```sh
python3 -I -B tools/test_sample_ring.py --source "$XNU_SOURCE"
python3 -I -B tools/verify_native_metal.py images/native-metal-0381-20261215-o.img 1797318352 \
  --kernel 0381 --base out/native-metal-0381-20261215-o --fb-hz 120 --sample lockdownd
python3 -I -B tools/read_sample_ring.py logs/raw/ring-native-metal-0381-20261215-o.bin 1797318352 \
  --text logs/ring-native-metal-0381-20261215-o.txt
```
