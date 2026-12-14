# C 实机完成系统合成绘制，SpringBoard 也提交了 Metal 命令

2026-12-14。按[判据](criteria.md)仅启动一次。`marbletime=1797245293` 与镜像一致，
`logs/raw/ring-native-metal-0370-20261214-c.bin` 为 SWEETLOG v1，seq 45，未回卷。
有效窗口 161426 B 与本地 `logs/ring-native-metal-0370-20261214-c.txt` 逐字节相同。
下表行号引用该文件。镜像、原始 ring 和 Apple 着色器库均留在本机。

| 行号 | 实机证据 |
| --- | --- |
| 241、245、465–466、563 | 启动参数匹配。恢复 loader 和初始化返回 0，四项安装成功，长度与判据一致。 |
| 785–856 | PID 24 自动发现 A725 的 `NMV2MetalDevice`，port `0x1e03`。两次 blit 均为 method 5、3104 B 输入、8 B 输出、fence 7/8、status 4，ab/54 读回均为 `bad=0 guard=0`。 |
| 956–969、1004–1005 | `backboardd` PID 59 只打开一次。预编译库仍被拒，但运行时路径继续，两个附件均为 551 → 94。 |
| 1063–1065、1690、1716 | `fixed_frag_lph_cph` 在 `0x7030002` 上使用 58 个函数常量。前四条特化结果为 128、256、256、384 B IR3，分别成功打包 1/1、2/2、2/2、3/3 个采样器。 |
| 1069–1107、1188–1196、1691–1707 | `backboardd` 队列 `8589934593`。前 16 条提交 `rc=0`，共 66 个 draw，目标均为 1125×2436。完成回调在第 1、2、3、4、8、16 次记录 fence 9、10、11、14、20、28，全部 `retired=1 wrc=0 completed=1`。 |
| 1109–1111、1158–1161、1784、1797–1798 | SpringBoard PID 28 用独立 VM 打开设备，3 次提交返回成功，fence 12、39、40。后两次是系统自行发起的 dispatch，未新增探针负载。此处没有逐次完成或结果校验。 |
| 1098、1217、1700、1708、1742、1918 | `MARBLE FB` 报告 6 次完整 BGRA 换帧请求，surface 2/3，1125×2436，行跨度 4608。 |
| 2014–2015 | 同 A/B，旧 shim 无结果后执行定时 PSCI reset。已回 Android，系统启动完成，HX 空闲块 426996。 |

本轮未见 `backboardd` 或 SpringBoard 崩溃，未见 AIR 编译失败、命令完成错误、SNAP、OWNER 或
内核 panic。6 条 SMMU CLEAR 出现在初始化及各次打开时。其他服务仍有崩溃记录，其中包括语音合成服务。

`presents=0` 记录的是 Metal command buffer 上的待呈现 drawable 数量。独立的 IOMobileFramebuffer
路径收到了换帧请求。`MarbleFramebuffer.cpp` 在检查源地址和按行复制到面板缓冲区之前就打印 swap，
因此还需目视确认实际像素、色彩、流畅性与闪屏。短窗口也不足以判定长期稳定性。C 已使用，不重启该镜像。
