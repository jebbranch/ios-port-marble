# 0402 — NativeMetal v2 ABI 进入补丁序列

## 缺口（为什么需要这个补丁）

2026-12-21 晚 GPU 是在**集成工作树**上打通的：内核侧
`iokit/Kernel/arm/MarbleGpu/Adreno740/*` 的 NativeMetal v2 ABI 只存在于
`profile-source-0398c`（0394 集成快照）/`work/wifi-ui-gpu-0394`，而
`xnu/patches/` 顺序重放产出的仍是 0312 时代的旧 stub ABI。

证据：0398 CI 内核里 `MARBLE QUERY` / `MARBLE DEVINFO` / `MARBLE ABI: #%u method=`
字符串 0 命中，实机 ring 只有 `MARBLE ABI: sel=` 标量调用，
`MARBLE GPU LIVE1 calls=0/0`；0396 集成内核同一 ring 是
`native Metal initialization result=0` + `calls=7011/7011`。

## 补丁内容

只含 `iokit/Kernel/arm/MarbleGpu/` 下 16 个文件、**+1092 / −51**：
Adreno740 的 `NativeAdrenoUserClient/GpuContext/Submit/Memory/SmmuContext/
SmmuMemory/Vm/Publish`、`ArmSmmu4KProgram.{c,h}`、`MarbleAcceleratorES.cpp`、
`MarbleAdreno.cpp`、`MarbleAdrenoRegisters.h`。不碰 Makefile/INCFLAGS、不碰
其他子系统，也不改任何已进 CI marker 门的字符串（153 条 × 51 删除行 = 0 交集）。

## 已验证

`replay.txt`：纯净上游 `1b191cb` + 顺序重放 0001–0401（367 应用 / 7 失败）后
`git apply --check` 通过；应用后 `diff -rq` 与集成快照 **逐字节相同**。

## 未验证 / 判据

- 未推送、未跑 CI、未上机。
- 通过判据（推 CI 后）：`kernel-profile` 内核对
  `MARBLE QUERY: abi=` / `MARBLE DEVINFO: chip=` / `MARBLE ABI: #%u method=`
  各有命中；上机判据仍是 `GPU LIVE1 calls>0`。
- 已知风险：本机重放漏了 3 个**畸形补丁**（0361/0362/0363，
  `corrupt patch at line N`，与 #522 的 0365 同类）。若 CI 的 applier 能应用它们，
  0402 的上下文可能错位——那种情况下先修那 3 个补丁，再重生成 0402。
