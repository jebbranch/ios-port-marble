# NativeMetal A725 · 0370 E · 面板拷贝从每 6 个节拍改为每 2 个节拍

2026-12-14。操作者授权调优后直接启动。沿用 [D](../native-metal-0370-20261214-d/result.md)
的交互配置，只增加 `marblefb_hz=30`。从 Recovery 执行一次 `fastboot -s "$SERIAL" boot`。
无定时复位，不刷 Android，保留原有 iOS HFS 插件安装流程。操作者结束后再取 ring。

`images/native-metal-0370-20261214-e.img` 为 126377984 B，SHA-256
`05f99e16671b70b5f57bd9a33bf367ba0341e5dc9e09c7e3a0065a1ccccf5ff7`。
`marbletime=1797247139`，584 字节。与 D 逐字节比对，除启动参数、ADT 随机种子、空 cpio 的
压缩内容和长度外均相同。完整 MARBLEFW RAMDisk SHA-256 仍为
`35c32e417115c00180aad402028ebe47caa52209d5f00e261ecc5a80693bbcfa`。
严格编译检查、CNTP NOP、10 段、37 项、3 个签名及 XR/AIR/DRAW 标记通过。D、E 互换刷新参数、
E 按 60 Hz 或定时复位检查均被拒。HX 空闲块 409341，启动前 ring 270839 B、seq 124。

```sh
python3 -I tools/verify_native_metal.py images/native-metal-0370-20261214-e.img 1797247139 --keepalive --fb-hz 30
```

1. 分开记录镜像交接、USB 枚举和目视结果。比较首次上滑和反复滑动、列表滚动，单列黑闪、停帧和重启。
2. 设备返回后核对 ring 身份、有效窗口、实际启动参数 `marblefb_hz=30` 和无定时复位。按 D 的标准
   检查探针、合成绘制完成、换帧、缓存未命中、故障和进程退出。
3. 0370 的 `AppleCLCD::start` 使用 `60 / hz`，`vsyncFired` 有新画面才按节拍拷贝。每帧最多按
   一个全屏 BGRA 层估算约 10.37 MB，30 Hz 时仅写入量约 311 MB/s。此目标不代表实测帧率。
   未清缓存，首次上滑改善可能也与 D 已缓存的着色器有关。无时间证据不据此归因黑闪。
