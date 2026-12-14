# NativeMetal A725 · 0372 H · 60 Hz 面板拷贝

2026-12-15 台北时间。用户已明确要求在 G 轮明显改善后尝试 60 FPS。本轮只改变
`marblefb_hz=30` → `marblefb_hz=60`；保持 0372 内核、Metal 用户态、预链接、GPU 固件、
surface 持有、owner fence 和 IB 诊断关闭逻辑不变。从 Recovery 仅执行一次
`fastboot -s "$SERIAL" boot`，不刷写 Android 分区。H 为 KEEPALIVE 交互镜像，结束后由用户
手动回 Recovery。

## 上机前核验

- 镜像 `images/native-metal-0372-20261215-h.img` 为 126377984 B，SHA-256
  `53915c3fdd9b6c3bbcf66218295f297a4129a688724e3574e97c66f2cc4ab07f`。
  `marbletime=1797268110`，命令行 584 字节。包含 `marblefb_hz=60`、`marblebufs=30`、
  `marbleamp=0`、`marblelisten=0`、`marblegpu=2`、`marblemetal=1`、`marbleprelink=1`；
  不含 `marblereboot=1` 或 `marbleibdiag=`。
- 0372 内核和 CNTP NOP 与 G 完全相同：raw SHA-256
  `aa9403a140f91921d1146f51b98d3f27e78874c9956e94922677656fea05300d`，NOP 后
  `ef097e123b14873c30c57bfa0454c651f4c199584303cc7a183b9116c0ac1b34`。RAMDisk SHA-256
  `5aca4be053a81cc152b1d93821696d7a5cabb2265abffdaa39fd109b6a5b1246`；G/H 的 37 项中除
  启动命令行外所有内核、预链接、Metal、ADSP 和 GPU 固件字节均一致。
- `tools/verify_native_metal.py ... --kernel 0372 --keepalive --fb-hz 60` 通过；反向的
  H-as-30、G-as-60 均被拒。标准/叠加补丁重放、严格 clang++、ASan、UBSan、显示同步测试
  和三处 iOS 16.7 编译检查在 G 前已通过，H 不含源码变化。
- Recovery 只读预检：设备为 marble、状态 recovery、HFSX/HX、4096 B block，空闲 406287
  blocks；旧 ring 为 287723 B、seq 230，来自 G 的结束状态。启动前不改动 userdata。

```sh
python3 -I tools/build_native_metal_fb.py "$RAW_KERNEL" \
  native-metal-0372-20261215-h --kernel 0372 --fb-hz 60
python3 -I tools/verify_native_metal.py images/native-metal-0372-20261215-h.img 1797268110 \
  --kernel 0372 --base out/native-metal-0372-20261215-h --keepalive --fb-hz 60
```

## 实机判据

1. 记录 fastboot 交接、同一端口的 iPhone 枚举和用户目视结果。复测首次上滑、连续下拉控制
   中心、打开设置再返回桌面、熄屏后唤醒。单列卡顿、花屏、黑闪、冻结及触控响应。单看
   USB 枚举不能证明桌面工作。
2. 回 Recovery 后先核对 ring 有效窗口、唯一 `marbletime=1797268110`、完整命令行，确认
   `marblefb_hz=60`。身份不符则停止归因。继续核对两次 blit 的 status/读回、backboardd
   与 SpringBoard 提交和完成、SMMU、GPU 恢复、panic 与进程崩溃。
3. G 的 SYNC1 基准为 `div=2 held=1 k=2 B=10368000`，H 应为 `div=1 held=1 k=2`；
   仍要求非零 target 已退休。IB1 和 LOCK1 必须全为 `scan=0`。`LOCK1` 的持锁/等锁采样
   是性能证据，不是完整竞争计数。
4. 比较 RATE1 的成功拷贝速率、`bad`、`busy`、`drop`、`gap50` 与 G：G 的窗口中位数为
   29.92 次/秒，唯一未拷贝比例为 0.0189%，COST1 平均 1687 µs、最大 3244 µs。H 的
   目标是接近每秒 60 次实际拷贝；若 `drop` 激增但 `bad=0`，说明生产者仍以更高频率替换
   待处理帧，不能单独宣称 60 FPS。RATE1 窗口包含静止、息屏和跨窗口间隔，用户观感优先。
