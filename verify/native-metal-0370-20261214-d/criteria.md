# NativeMetal A725 · 0370 · D · 交互观察

2026-12-14。使用用户已有的实机授权，执行一次 `fastboot -s "$SERIAL" boot`。
硬件、0370 内核、prelink、驱动和探针沿用 [C](../native-metal-0370-20261214-c/result.md)。
只取消定时复位，保留 iOS HFS 根卷的插件和 loader 安装流程。无 Android 刷写或额外测试负载。
按操作者意愿结束交互，长按电源复位。手机返回后再单独拉取 D 的 ring，不能重新启动 D。

`images/native-metal-0370-20261214-d.img` 为 126377984 B，SHA-256
`38557a3146b19e568daa8dd11110cd580a0507bb5dbec0b14fb5f83e1c7a7200`。
`marbletime=1797245962`，569 字节，无 `marblereboot` 参数。D 和 C 整份 RAMDisk SHA-256 均为
`35c32e417115c00180aad402028ebe47caa52209d5f00e261ecc5a80693bbcfa`。已检查驱动编译、签名、
CNTP NOP、10 个内核段、37 项 RAMDisk、XR/AIR/DRAW marker。C 和 D 互换验证模式均被拒绝。
Android 预检正常，HX 空闲块 426996，旧 ring 161426 B、seq 45。

1. 单独记录 fastboot 交接、USB 枚举、操作者目视结果和日志。交接成功只证明引导器接收了镜像。
2. 询问锁屏或桌面是否可见，能否滑动、打开设置并返回，是否有闪屏、停帧、颜色异常或重启。
3. 设备返回后先核实 `marbletime` 与 ring 有效窗口。复核 C 的服务、特化和绘制判据，按进程记录
   交互期间的绘制完成、换帧、SMMU 和崩溃情况。若 ring 已回卷丢失启动身份，单独说明限制。
