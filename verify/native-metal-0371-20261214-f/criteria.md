# NativeMetal A725 · 0371 F · 源画面持有、GPU 同步与面板拷贝耗时

2026-12-14，台北时间。针对 [E 轮](../native-metal-0370-20261214-e/result.md) 下拉控制中心、
打开 App、返回桌面时卡顿和花屏的问题，保留同一用户态和 `marblefb_hz=30`。按操作者要求调优后
从 Recovery 仅执行一次 `fastboot -s "$SERIAL" boot`。无定时复位，沿用原有 HFS 插件安装流程，
不刷 Android 分区，不改 GPU 频率或显示控制器寄存器。结束交互后由操作者手动重启。

## 变量及限制

构建树 `31f2bf5..d497913` 仅改 `MarbleFramebuffer.cpp`，对应补丁 `0371` 的 15 个 hunk。
参考 Topaz 0099 的共享状态计数和 FoXLinne 的 owner fence 处理。SwapEnd 取得源对象引用，
将 state 页 `+0x18` 的共享计数加一，排队期间保持引用。新 swap 只替换尚未取走的帧。
检查提交进程的 GPU 进度，忙时由定时器重试。未就绪且等待达到 100 ms 或已重试 32 次时放弃该帧。
成功时拷贝到独立的面板内存，随后归还引用。按绝对时间安排下一个节拍，拷贝耗时计入当前节拍。
这些改动一起验证显示路径，单轮不能区分三者各自贡献。面板仍在扫描同一块内存，可能仍有撕裂。

## 启动前核验

- `images/native-metal-0371-20261214-f.img` 共 126377984 B，SHA-256
  `2383668989f6b10393429e2b755f0307a69c62d9c71eefc4e0578dfc4991671c`。
  `marbletime=1797262884`，584 字节，除时间戳外启动参数与 E 完全相同。
- 0371 raw 内核 SHA-256 `46f4d67a81217c62be6a504950c23b0a2f2a19a741026b2cf2453df0cefd8ac7`。
  唯一 CNTP_CTL 指令改为 NOP 后 SHA-256 `87f062ce36e3fd7d04eb2057f828a339770b10a799d10974e0f62ea2a032ecd9`。
  新 prelink 共 391107 条重定位，无未解析项。37 项 RAMDisk 只有 `prelink.rel` 与 E 有差异。
- 七份涉及显示文件的补丁从创建文件开始重放，结果与构建树逐字节一致。真实方法经严格 clang++
  语法检查、ASan 和 UBSan 主机测试。覆盖连续替换、锁忙、目标冻结、重试上限、超时、熄屏唤醒、
  裁切、计时及无 GPU 路径。iOS 16.7 用户态三处编译检查、三个签名、十段内核和两条完整新 marker
  均通过。互换 E/F、错误刷新率、错误复位模式、旧身份和旧内核均被拒。
- Recovery 只读预检为 marble、HX，空闲块 399785，旧 ring 260269 B、seq 225，与 E 结束时一致。

```sh
python3 -I tools/test_fb_owner_fence.py --source "$XNU_SOURCE"
python3 -I tools/verify_native_metal.py images/native-metal-0371-20261214-f.img 1797262884 \
  --kernel 0371 --base out/native-metal-0371-20261214-f --keepalive --fb-hz 30
```

## 实机判据

1. 分开记录 fastboot 交接、同一 USB 端口的 iPhone 枚举和操作者目视结果。分别对比首次上滑、
   反复下拉控制中心、打开设置并返回、熄屏再亮屏，单列卡顿、花屏、黑闪和冻结。目视结果优先。
2. 回 Recovery 后先查有效 ring 窗口及 `marbletime=1797262884`。身份缺失或不符则不归因。
   沿用 E 的 blit、分进程提交与绘制完成、SMMU、合成服务崩溃和 panic 检查。
3. `MARBLE FB SYNC1` 成功样本需 `div=2 held>=1 k=2`，全屏单层 `B=10368000`，`ok` 递增。
   `f=target/done` 按有符号 32 位差值判断。非零 target 需已退休，零表示采样时无该进程活跃作业。
   `p>0` 且成功才证明某一帧经过重试后完成。`held` 只计源引用，用户态是否遵守共享计数仍待实证。
4. `us=帧龄/拷贝耗时/与上次完成间隔`。记录 `defer` 延后帧数、`drop` 被覆盖的待显示帧、
   `bad` 未拷贝帧及 `late` 错过的调度期限。按 `COST1` 对照成功数、均值、最大值、超过 16667 µs
   的次数和超过 50 ms 的间隔数。静止、息屏也会产生长间隔，不能直接折算交互丢帧率。
   缺新 marker 时显示同步未经验证。没有面板扫描或图像对照，不能仅凭日志宣称花屏消失。
