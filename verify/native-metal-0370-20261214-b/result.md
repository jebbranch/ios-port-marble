# B 实机通过 551 映射，下一处失败在片元函数特化

2026-12-14。按[判据](criteria.md)启动一次，设备自动复位回 Recovery。`marbletime=1797244144`
与镜像一致。原始 `logs/raw/ring-native-metal-0370-20261214-b.bin` 的有效窗口为 470015 B、
seq 68，和 `logs/ring-native-metal-0370-20261214-b.txt` 逐字节一致。原始数据仅本地保存。

- 第 239、243、466–467、564 行确认 2 秒延迟、WPA 恢复及原生初始化均成功。四项安装均返回 0，
  字节数与判据相同。PID 24 的原生设备、chip、队列、非零 port `0xa03` 均匹配。第 824–858 行
  的两个 method 5 皆为 3104 B 输入、8 B 输出，fence 7/8，status 4，ab/54 读回 `bad=0 guard=0`。
- 9 个 `backboardd` PID 均在 `display_overdrive_lut_gen_lph` 的附件 0 和 1 报
  `mtl=551 storage=94`，首例在第 1004–1005 行。原 551 拒绝消失。每个 PID 随后两次报告
  `AIR compile failed fn=fixed_frag_lph_cph stage=2 status=-7 linked=0 detail=unsupported load result type`。
  统计按 `[NM-V2 pid=…]` 计，未重复统计 driver 通道。首例在第 1045–1050 行，退出原因见
  第 1328 行。全部 9 次均为 `Metal failed to specialize fragment function`，code `0x7`。
- 内核 VM 提交序号 4–10 都对应 `mediaserverd` 的 VM 及 queue `12884901889`。另有两次
  `FitnessWidget` 打开，未见 SpringBoard 打开，也未证实 `backboardd` 提交绘制或完成显示。
  无 SNAP、OWNER 或内核 panic 标记。第 4808 行为 GPU 复位。复位后 HX 空闲块 447977。

B 已使用，不重跑。下一步从同一 20H392 的 QuartzCore 库核对实际 load 类型、指针来源和编译条件。
