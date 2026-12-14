# 0374 J · 八核浅休眠与电源键唤醒

2026-12-15，台北时间。对照为 [0373 I](../native-metal-0373-20261215-i/result.md)。本轮只改变板级休眠和恢复路径，
增加 CPU 阶段、显示电源代数与首帧记录。保留 I 的用户态、NativeMetal、固件、8333 µs 定时器和 8 核配置。
仅对指定的 marble 从 Recovery 执行一次 `fastboot -s "$SERIAL" boot`，KEEPALIVE，手动结束。无刷写、GPU 断电、
调频或额外 GPU 测试。30 秒是主核进入等待后的退出期限，不是自动重启，也不保证屏幕自动点亮。

## 本地证据

- `98f1612` 包含补丁、CI 标记及主机测试。标准树 `f35a3e5..014bb7f` 的 diff 与补丁逐字节一致，6 个文件、28 个 hunk。
  旧 ci-src 的 cpu.c 含 SWEET 改动，0065 无法重复应用。改从 XNU 标签 `xnu-8796.141.3`（`1b191cb`）提取原始文件，
  对涉及这六个文件的补丁依次执行 `git apply --check -p1` 和应用。结果与实机树 `fbc9d74..cf0d339` 的最终文件一致。
- 严格 clang/clang++ 语法检查和 ASan、UBSan 测试通过。覆盖目标核停机、保留 idle 上下文、主核最后等待、
  按键短按与读取失败、30 秒超时、早到中断、部分停机回退、缺失自发 IPI、重复睡眠时钟、显示代数和首帧 fence。
  同时通过标准与叠加版 IB 测试。主机替代了真实中断、调度和 MMIO，不能据此认定硬件唤醒成功。
- 本地增量构建在实机树提交前完成，包含六个修改文件。链接、CTF 与安装成功。反汇编确认 `haltCPU` 调用
  `processor_exit`，`ml_arm_sleep` 调用 `marble_sleep_wait` 和 `arm_init_cpu`，IOCPU 有 prepare 和 finish 调用。
  raw 19764920 B，SHA-256 `588fa0914b5e729079bdb8d47baec3fc2b4d4d51254c905bbc3ec00ed2cc5ca8`。
  唯一 CNTP_CTL 位于 `0x57f388`，NOP 后 `99e44df4e86d786461d49cc621d14563a2fb5b49fadb8e0833027f4f9a967c1d`。
- raw 和 NOP 后内核独立预链接均为 391107 条，未解析为 0。两套预链接文件和 37 项 RAMDisk 均逐字节一致。
  与 I 相比只有 `prelink.rel` 改变，SHA-256 `f1c5506517d24a6ff70590fdee70b8bcf017b7704a7f16ec8f69826d32b30347`。
  RAMDisk 为 `313b3b53f56143640f307d479d8eec780d4b8246816589a2c28a1561502ff309`。
- `images/native-metal-0374-20261215-j.img` 为 126377984 B，SHA-256
  `1f129ffca5d095d4349f982c4b58231f2f825f7f99fc5a32927970fe57f3584e`。命令行 585 B，与 I 仅
  `marbletime=1797288332` 不同。`marblebufs=30 marbleamp=0`，`marblelisten=0`，`marblefb_hz=120`。
  `2b4c25a` 验证了 I 和 J 的十个内核段、37 个文件及三份签名。三条新标记各一次，旧 halt 串缺席。
  错误频率、身份、旧内核、旧基线、旧重定位表、自动复位预期和缺失新标记均被拒绝。
- Recovery 只读检查通过。HX 块大小 4096 B，空闲 400973 块，旧 ring 为 279684 B、seq 118，符合 I。

```sh
python3 -I tools/test_retained_sleep.py --source "$XNU_SOURCE"
python3 -I tools/test_fb_owner_fence.py --source "$XNU_SOURCE"
python3 -I tools/test_gpu_ib_diagnostics.py --source "$XNU_SOURCE"
python3 -I tools/verify_native_metal.py images/native-metal-0374-20261215-j.img 1797288332 \
  --kernel 0374 --base out/native-metal-0374-20261215-j --keepalive --fb-hz 120
```

## 真机判据

1. 记录引导器交接、同端口 USB 枚举和操作者实际所见。到桌面后先滑动测试，再熄屏约 20 秒、短按电源键、
   解锁并滚动设置。若恢复正常，重复至三轮。区分黑屏、亮屏无触控、停在旧帧和可继续操作。若卡死，不重复启动。
2. 人工回 Recovery 后先核有效窗口、唯一身份 `marbletime=1797288332` 和完整命令行。身份不符不归因。
   核对 8/8 SGI1、RATECFG 120/8333/1、IB1 和 LOCK1 的 scan=0、两次 blit、合成进程及 GPU 异常、panic。
3. 每个 `MARBLE PM S1` 周期须有 `begin status=255 ticks=30`。核对 7 个从核和最后主核的 request、park，
   park 与 resume 的 cpu 必须等于 current。核对主核 wake、8 核 resume、`online status=255`、`IOCPUSleepKernel exit`。
   `wake status=1` 才说明等待期间采到 PON，0 为期限到，-1 为无法读键，-2 为连续提前唤醒。单列 skip、unready、
   refused、incomplete。未进入 PM 的快速亮灭屏单列。停核时周期落盘线程也暂停，尾部缺失不能定位最后执行的指令。
4. 电源键唤醒须结合 KEYS/HID、POWER1 由 off=1 到 off=0 和新一代 WAKE1。全屏拷贝需 held=1、B=10368000，
   非零目标 fence 已退休。复核恢复后的新提交或完成样本、触控及持续绘制，分别报告。三次完整 PM 周期均能操作
   才判重复恢复通过。单凭 USB 枚举或定时退出不判电源键唤醒通过。
