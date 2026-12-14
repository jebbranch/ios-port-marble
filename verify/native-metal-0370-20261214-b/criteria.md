# NativeMetal A725 · 0370 · B · iOS 16 格式 551

2026-12-14。按用户授权，仅 `fastboot -s "$SERIAL" boot` 一次。沿用
[A 的条件](../native-metal-0370-20261214-a/criteria.md)，包括 90 秒 ADSP 延迟、自动复位、
原有两个 blit 和签名安装流程。0370 会恢复 loader 并更新 iOS HFS 上的插件、探针和 loader。
不刷 Android，不增加 compute 负载，不重发。只调整 551 的颜色平面，并记录实际映射。

`images/native-metal-0370-20261214-b.img` 为 126373888 B，SHA-256
`a54a85b795c4bbfc42588e0c43935e28f226a87bb667f6350879ce1f3ce2f053`。
`marbletime=1797244144`，584 B。`tools/verify_native_metal.py` 已核对 0370 CNTP NOP、
10 段、37 项、prelink、签名及 marker。与 A 逐项比对，仅 `metal.bin` 改变，SHA-256
`17bb03b05114424af3ab79ea9619384ca9f885f77f21fe9ebc1249f9b6dca81a`。XR marker 在本镜像中唯一。
已通过 arm64 iOS 16.7 严格语法检查和两种 feature 配置的格式单测。Recovery 只读预检得到
HX、445249 个空闲块，旧 ring 428743 B、seq 49。

1. 先核实原始 ring 的有效窗口和本轮时间，检查 `marblegpu=2 marblemetal=1 sweetwpa=0`、
   初始化和恢复返回值及四项安装结果，期望全 0，长度为 `15989312/813/88320/69184`。
2. 按 A 的发现、队列、两次 method 5、fence、status 4、ab/54 及保护区标准独立核对探针。
3. 要看到 `backboardd` 的 `MARBLE NMV2 XR` 对 `display_overdrive_lut_gen_lph` 报
   `attachment=0 mtl=551 storage=94`。记录同 PID 后续的管线结果、提交或首个错误。
   仅原拒绝日志消失不能证明已建管线。此映射不证明精确 XR/sRGB 或独立 alpha 平面。
4. 按进程和 VM 区分渲染提交、返回值、故障、崩溃及复位。只有命令提交不能证明显示正确。
   另记 SpringBoard、实际合成和操作者可见现象。无有效 ring 时不推断运行结果。
