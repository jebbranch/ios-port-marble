# NativeMetal A725 · 0373 I · 120 Hz 软件刷新定时器

2026-12-15 台北时间。用户要求在 [H 轮](../native-metal-0372-20261215-h/result.md) 仍有残帧和割裂后
尝试 120 FPS 并继续至上机。只从 Recovery 对指定的 marble 执行一次 `fastboot -s "$SERIAL" boot`。
沿用 KEEPALIVE、HFS 插件与 ring 流程，用户结束交互后手动回 Recovery。不刷写分区，不改 GPU 频率、
电源或面板控制器。唯一实验变量为软件刷新节拍，H 为 16667 µs，I 为 8333 µs，均每个节拍允许拷贝。

## 本地验证

- `078ba19` 的 0373 补丁与实机树 `ef73b08..fbc9d74` 逐字节相同。先前从对象目录调用底层 make
  导致 `VERSDIR` 指向错误目录。`MakeInc.*` 均在源码 `makedefs/`，从源码根目录运行下列增量构建
  已成功编译 `MarbleFramebuffer.cpo`、链接、插入 CTF 并安装至本地 fakeroot。无须重跑 dxb 初始化。
- raw 为 19764640 B，SHA-256 `bb001dcd84ecbecfcfe348eccc78aaef99100816fc8b71b84a3e8ee1881060ce`。
  唯一 CNTP_CTL 在 `0x57f388`，NOP 后 `fd111fc58904fc911b511ecca46483f09133a1abd998b353603cdbad8b36bab9`。
  用原始和 NOP 后的内核分别预链接，均解析 391107 条，无遗漏。37 项 RAMDisk 与独立构建逐字节一致，
  SHA-256 `527245f1032a5e7af9eb7eec49670e4bee5a001312b7abc36941e3996b66a195`。与 H 仅 `prelink.rel`
  不同，新表 SHA-256 `e6c57a241944f0a18f5efc7ea5ce154eb870e249815c415d13956d19fb7abb4a`。
- `images/native-metal-0373-20261215-i.img` 为 126377984 B，SHA-256
  `00a4f7f6a880152d6cdde72dd7fb9d7a64fd3b769ab3e945a1991aa067c8a9fc`。命令行 585 B，
  与 H 仅末尾 `marblefb_hz=120 marbletime=1797271083` 不同。包含 `marblebufs=30 marbleamp=0`、
  `marblelisten=0`、`marblegpu=2`、`marblemetal=1` 和 `marbleprelink=1`，无自动复位或 IB 扫描覆盖。
- `8c47df1` 核对十个内核段、全部 RAMDisk 内容、三份签名和 SYNC1、COST1、RATE1、RATECFG、IB1、
  LOCK1 完整格式串。E/F/G/H/I 均通过。旧内核指定 120、互换 H/I 频率、错误身份、自动复位预期、
  旧内核或旧重定位表均被拒。重放与实机树一致，严格 clang++、ASan、UBSan、标准和叠加版 IB 测试
  通过。模拟 60/120 Hz 各三次连续入队，实际代码写出正确 RATECFG 且每拍有一次成功拷贝。
- Recovery 只读预检为 marble、HX、4096 B block、空闲 395619 块。旧 ring 为 H 的 310665 B、seq 171。

```sh
bash scripts/build_audio_hang_local.sh
python3 -I tools/test_gpu_ib_diagnostics.py --source "$XNU_SOURCE"
python3 -I tools/test_fb_owner_fence.py --source "$XNU_SOURCE"
python3 -I tools/build_native_metal_fb.py "$RAW_KERNEL" native-metal-0373-20261215-i --kernel 0373 --fb-hz 120
python3 -I tools/verify_native_metal.py images/native-metal-0373-20261215-i.img 1797271083 \
  --kernel 0373 --base out/native-metal-0373-20261215-i --keepalive --fb-hz 120
```

## 上机判据

1. 记录临时启动交接、同一 USB 端口的枚举和操作者反馈。复测上滑、连续下拉控制中心、滚动设置并
   返回桌面、熄屏再唤醒。重点比较残帧和割裂，分别记录流畅度、黑闪、触控及冻结。枚举无法证明桌面可用。
2. 回 Recovery 后先核实有效窗口、唯一 `marbletime=1797271083` 与完整命令行。身份不符则停止归因。
   要求 `MARBLE FB RATECFG: hz=120 tick_us=8333 flush_ticks=1`。H 同样是 `div=1`，单看分频无法区分两轮。
3. 核对两次 blit 状态和读回、backboardd 与 SpringBoard 提交及完成样本、崩溃、SMMU、GPU 恢复和 panic。
   成功全屏 SYNC1 应有 `div=1 held=1 k=2 B=10368000`，非零目标已退休。IB1 与 LOCK1 应均为 `scan=0`。
4. 用 RATE1 的 `copies × 1e6 / us` 比较中位数、峰值和连续超过 60 次/秒的窗口。H 中位 48.99、峰值
   57.00 次/秒。分列 `bad`、`busy`、`drop`、`gap50`、`late` 与 COST1。0373 的 `over16` 沿用旧字段名，
   此轮实际阈值为 8333 µs。记录包含闲置时间，软件节拍、完成拷贝率和物理面板刷新率须分别表述。
