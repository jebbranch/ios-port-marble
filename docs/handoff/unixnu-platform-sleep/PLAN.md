# 接 UniXNU platform sleep（给下一次会话的执行清单）

来源：https://github.com/UniXNU/ArmCpu （`ArmCpuSleep.h` + `ArmCpu.cpp`）
我们这边缺的三块，按顺序做：

## 0. 前置检查
- [ ] `osfmk/arm64/cpu.c:1025 ml_arm_sleep()` 里没有 `arm64_platform_sleep_hook`，
      需要加这个 weak hook（UniXNU 的板级补丁）。这是**第一件必须做的事**，
      没有它 ArmCpu 的 `armcpuPlatformSleep` 根本不会被调用。
- [ ] GIC distributor 基址：我们代码里没搜到 `gDist`，要从 DT（`/soc/interrupt-controller@...`）
      或 `marble_*` 平台层拿。ArmCpu 用它读 `GICD_CTLR(0x000)`、`ISENABLER(0x100)`、
      `ICENABLER(0x180)`、`ISPENDR(0x200)`。
- [ ] PSCI conduit：`/psci` 节点的 `method` 属性（"smc" 或 "hvc"）。我们的 shim 已有
      `marble_psci_cpu_on`，复用它判断 conduit 最省事。

## 1. 加 hook（osfmk/arm64/cpu.c）
```c
extern void (*arm64_platform_sleep_hook)(boolean_t boot_cpu) __attribute__((weak_import));
...
if (arm64_platform_sleep_hook) arm64_platform_sleep_hook(is_boot_cpu);
```
位置在 `ml_arm_sleep()` 进入等待之前，**boot core 最后调用**（UniXNU 的约定：
非 boot 核先 `CPU_OFF`，boot 核最后进入等待）。

## 2. 移植 ArmCpuSleep.h
整份照抄（纯 header，static inline，无依赖）。放在
`iokit/Kernel/arm/ArmCpuSleep.h`。

## 3. 移植 sleep 实现
把 UniXNU 的这几个函数搬到 `MarbleCPU.cpp`（或新建 `MarbleSleep.cpp`）：
- `sleepCoreOff()`：关虚拟定时器 → 关 `icc_igrpen1_el1` → PSCI `CPU_OFF(0x84000002)`
  → 失败则 `daifset #15` + WFI 兜底
- `sleepBootWait()`：保存 GICD 使能 → 只留唤醒源 → 关全部 → 开 keep → `prepare()`
  → 设 `CNTV_CVAL`（唤醒截止/tick 取更近者）→ 开 Group-1 → WFI 循环
  → 收到中断先问 `should_wake`，否则确认并计 storm（1000 次/毫秒内 → 屏蔽该线）
  → 退出时 `restore()`、恢复 GICD 使能
- `sleepArmTimer()` / `sleepAcknowledge()` / `psciCall()` / `waitClear()`

## 4. 注册板级唤醒源
我们的唤醒源至少要有：
- 电源键（PMIC GPIO → GIC SPI，INTID = 32 + n）
- USB（DWC3 的 wakeup 中断）
- 虚拟定时器 PPI 27（内部用）

用 `armcpu_sleep_register(&board)` 注册，`prepare/restore` 里挂起/恢复
DWC3、UART、I2C、SPI。

## 5. 启动参数
`platform-sleep=1`，可选 `platform-sleep-wake-after=N`（N 秒后定时唤醒，先用它验证
"能睡能醒"，再逐步加真实唤醒源）。

## 风险
- 唤醒源没配对 → 睡下去醒不来（只能长按电源）。
- 建议第一版只加 `platform-sleep-wake-after=30`，不注册任何外部唤醒源，
  验证 `WFI → 定时器 → 恢复` 这条链路通不通，再逐个加真实源。
- 若碰到 timer 相关 UNDEF panic，查 UniXNU 的 `marble-virtual-timer-only.patch`
  （Gunyah 会 trap `CNTP_CTL_EL0` 写，只能用虚拟定时器）。
