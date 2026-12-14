# NativeMetal A725 · 0370 · C · 常量采样器

2026-12-14。沿用 [B](../native-metal-0370-20261214-b/criteria.md) 的授权和流程。仅一次
`fastboot -s "$SERIAL" boot`，复用原内核、prelink、两轮 blit、loader 和自动复位参数。
仍会更新 iOS HFS 上的插件、探针和 loader。不刷分区，不附加 compute。唯一功能变化是
按 AIR 常量结构体中的引用查找采样器。另记录片元函数编译结果和已进入完成回调的绘制任务。

从 Recovery 下的 20H392 HFSX 卷只读提取 `QuartzCore.framework/default.metallib`，
单一 extent，1014944 B，SHA-256 `11c74cc42ce5137b73d44d427f75764f886656d4ddb374422d56b609ed2762d9`。
该库仅在本地。`fixed_frag_lph_cph` 中的两个读取在局部 sampler 和常量单字段包装之间选择。
主机重放用库中声明的必需常量，attachment_count 和 has_attachment_0 设为 1，分别取 generic 0 和 1，
其余必需常量设为 0。修复前均为 -7，修复后分别生成 128、113024 B IR3。两者都出现原库中的
`0x807bff0000080049` 采样器。实际特化以本轮真机为准。

`images/native-metal-0370-20261214-c.img` 为 126377984 B，SHA-256
`cc69d421b894d188a464c611cf2368f127d22f9eaf31a210e7c0ee620b33e80d`。
`marbletime=1797245293`，584 B，`metal.bin` SHA-256
`134b50d86dd095ffec995e56d1441b0abef1e58c38ca94c9080d856a08e07fa9`。严格语法检查、签名、
CNTP NOP、10 个内核段、37 项 RAMDisk、XR/AIR/DRAW 唯一 marker 均通过。HX 空闲块 447977，
旧 ring 470015 B、seq 68。

1. 核对原始 ring 的时间和有效窗口，检查启动参数、恢复和初始化。安装均应成功，长度应为
   `15990976/813/88320/69184`。按 B 的同一标准核对设备发现和两次 blit 读回。
2. 按 `backboardd` PID 检查 XR 551 → 94 和 AIR 的 `fixed_frag_lph_cph`、chip `0x7030002`、
   非零 IR3 长度，记录函数常量数、已打包和反射的采样器数。另查该 PID 的拒绝或退出原因。
3. 绘制完成需对应进程报告非零 fence 和 draws、`retired=1 wrc=0 completed=1`。DRAW 在
   present 回调前采样，不能证明屏幕显示。独立核对 VM、提交、SMMU 故障、SpringBoard 和复位。
   无 marker 时按最后有证据的步骤记录，不用其他进程的提交替代。屏幕表现由操作者确认。
