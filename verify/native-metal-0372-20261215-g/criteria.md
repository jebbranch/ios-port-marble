# NativeMetal A725 · 0372 G · 关闭常规提交中的命令流诊断

2026-12-15 台北时间。操作者已授权编译 G 并上机。从 Recovery 进入 bootloader，仅对指定设备
执行一次 `fastboot -s "$SERIAL" boot`。保留 F 的交互模式、HFS 插件安装流程及日志写入。
无定时复位，不刷分区，不改频率、电源和显示控制器设置。由操作者结束交互，手动回 Recovery。

## 实验与基线

[F 轮](../native-metal-0371-20261214-f/result.md) 最后一条同步记录中，1365 次拷贝成功，
360 次未拷贝，另有 453 次排队替换。16 个未拷贝样本最后均为 `k=1 p=32`。G 保持 30 Hz、
源 surface 引用与 owner fence 逻辑。构建树 `d497913..8eabce0..ef73b08` 对应 `318154e`
中的标准补丁和本地诊断补丁。缺省跳过 IB 递归扫描及命令内容快照，增加锁与拷贝速率采样。
采样有额外开销，F 缺少同口径的持锁时间，不能直接计算持锁时间降幅。

## 上机前核验

- 镜像 `images/native-metal-0372-20261215-g.img` 为 126377984 B，SHA-256
  `16a583c4f919fbc3e02d0db0e5b252b5dfc62fe1c08d2003ed01154b26293c7f`。
  `marbletime=1797266755`。584 字节命令行除时间戳外与 F 逐字节相同，无 `marbleibdiag=`、
  `marblereboot=`。`marblefb_hz=30 marbletime=1797266755` 位于末尾，`marblebufs=30`、
  `marbleamp=0`、`marblelisten=0` 均完整。
- 已编译的 0372 raw SHA-256 为 `aa9403a140f91921d1146f51b98d3f27e78874c9956e94922677656fea05300d`。
  唯一 CNTP_CTL 在 `0x57f388`，替换成 NOP 后 SHA-256 为
  `ef097e123b14873c30c57bfa0454c651f4c199584303cc7a183b9116c0ac1b34`。
  预链接两次均解析 391107 条，无未解析项。与 F 实际镜像对比，37 项中只有 `prelink.rel`
  有变，其 SHA-256 为 `2e9ee5ab8a6248baaa08235cd9ff850f7e660fe0c749d7776c6ca67d2c9c847b`。
- 标准与叠加补丁重放、构建树对比、严格语法检查、ASan、UBSan、显示计时测试及三处 iOS
  16.7 编译检查通过。90112 B 模拟命令流在叠加版缺省读取 0 个诊断字，显式开启时为 22684。
  `d34ebac` 核对十段内核、37 项 RAMDisk、三份签名、SYNC1/COST1/IB1/LOCK1/RATE1 完整格式串。
  E/F/G 正例通过，互换 F/G、旧内核、旧预链接、错误身份、复位模式和刷新率均被拒。
- 只读预检为 marble、Recovery、HX，空闲 405371 块。旧 ring 为 237599 B、seq 147，与 F 一致。

```sh
python3 -I tools/test_gpu_ib_diagnostics.py --source "$XNU_SOURCE"
python3 -I tools/test_fb_owner_fence.py --source "$XNU_SOURCE"
python3 -I tools/build_native_metal_fb.py "$RAW_KERNEL" native-metal-0372-20261215-g --kernel 0372
python3 -I tools/verify_native_metal.py images/native-metal-0372-20261215-g.img 1797266755 \
  --kernel 0372 --base out/native-metal-0372-20261215-g --keepalive --fb-hz 30
```

## 实机判据

1. 分别记录 fastboot 交接、同端口 iPhone 枚举和目视交互。复测首次上滑、连续下拉控制中心、
   打开设置再返回桌面、熄屏后唤醒。单列卡顿、花屏、黑闪与冻结。USB 枚举不足以确认桌面。
2. 回 Recovery 后先对有效 ring 窗口、唯一 `marbletime=1797266755` 与完整参数。缺失或不符
   则停止归因。核对两次 blit 读回、backboardd 与 SpringBoard 的提交和完成样本、服务崩溃、
   SMMU 故障、GPU 恢复和 panic。成功的全屏 SYNC1 应有 `div=2 held>=1 k=2 B=10368000`，
   非零目标按有符号 32 位差判断退休。
3. IB1 和提交 `LOCK1 m=5` 必须均出现且 `scan=0`。按方法与进程分别列出 `held_us`、
   `wait_us` 和返回码。`slow` 按方法累计，持锁或等锁达到 8000 µs 即计一次。其他方法只记慢调用，
   样本有选择偏差。任何 `scan=1` 或缺少上述证据均不能确认对照成立。
4. 从同一条末次 SYNC1 对比 `bad/(ok+bad)` 与 F 的 20.87%，目标低于 2%。`drop`、`defer`
   另列。RATE1 用 `copies × 1000000 / us` 报告各窗口成功拷贝速率，检查 `busy`、`bad`、
   `gap50`、`maxgap_us` 并与 COST1 交叉核对。连续操作目标为每秒 25–30 次拷贝。窗口包含静止、
   息屏和跨窗口间隔，不能直接当作物理帧率或低帧。花屏及流畅度以交互反馈为准。
