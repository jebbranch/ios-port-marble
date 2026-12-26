# 归档文档（历史，不代表当前状态）

> 整理于 2026-12-26。这里存放被后续工作取代的判决、交接与过程记录，只作证据与背景。
> 当前状态以 [`../status/STATUS.md`](../status/STATUS.md) 为准；按时间记录见
> [`../status/chronology.md`](../status/chronology.md)。
>
> 归档时保留了原目录深度（如 `audio/` 原为 `docs/status/audio/`），指向 `verify/`、`logs/`
> 的相对链接多数仍可解析；指向现行文档的旧链接可能已失效，以 `STATUS.md` / `chronology.md` 为准。

## 已归档

| 归档路径 | 原路径 | 截至 | 为什么归档 |
|---|---|---|---|
| `CURRENT.md` | `docs/status/` | 12-10 | 三合一镜像“渐进变卡”时代的现状快照，已被后续 GPU / Wi-Fi / 基带进展取代 |
| `BUILD-TREES.md` | `docs/status/` | 12-11 | 旧 `trees/dev`、`trees/release` 两条编译线布局；现行配方见 `START-HERE.md` |
| `status-log.md` | `docs/status/` | 11-15 | 旧 AudioReach HAL / 图的逐轮实验日志（音频线后来改用参考 MarbleAudio 栈） |
| `audio/` | `docs/status/` | 11-28 | 旧音频线的判决、closeout 与 HAL 记录（“暂停 73/120、无声”）；现行音频已由参考实现出声 |
| `gpu/` | `docs/status/` | 12-10 | 12-06～12-10 GPU GMU / m2v 时代的审计与诊断；之后 `0402` 已固化 NativeMetal v2 ABI |
| `metal/` | `docs/status/` | 12-09 | Metal m0/M1 与 metal2vulkan 旧路线记录；已被 NativeMetal v2 方案取代 |
| `wip-2026-12-07/` | `docs/status/` | 12-07 | 当天临时改动草稿 |
| `wifi-ci-handoff.md` | `docs/handoff/` | 12-02 | 旧 Wi-Fi 本地构建 / 交接（0303、boot77/78 时代）；0389 已底层全通 |
| `wifi-station-handoff.md` | `docs/handoff/` | 12-06 | 旧 station 守护进程接手指南（boot88–111 时代） |
| `wifi-foxlinne-port.md` | `docs/handoff/` | 12-05 | Wi-Fi 第一阶段移植记录；当前见 `STATUS.md` 与 `wifi-ui-contract-0389.md` |
| `STATUS-2026-12-12.md` | `docs/handoff/` | 12-12 | 旧状态快照 |
| `audio-status-2026-12-12.md` | `docs/handoff/` | 12-12 | 旧音频线状态（HAL hang 修复阶段） |
| `audio-ioaudio2-plan.md` | `docs/handoff/` | 12-14 | 旧 IOAudio2 路线计划；音频已由参考栈出声 |
| `audio-hang-repair-2026-12-12.md` | `docs/handoff/` | 12-12 | 旧 HAL OOB hang 修复记录 |
| `AUDIT-REQUEST-2026-12-12.md` | `docs/handoff/` | 12-12 | 旧音频 HAL 审计请求 |
| `AUDIT-REQUEST-2-2026-12-12.md` | `docs/handoff/` | 12-12 | 同上（第二份） |
| `HANDOFF-2026-11-05.md` | `docs/handoff/` | 11-05 | 11 月初阶段性交接 |
| `HANDOFF-2026-12-07.md` | `docs/handoff/` | 12-07 | 12-07 阶段性交接（GPU kext 装载阶段） |
| `GPU-HANDOFF-2026-12-06.md` | `docs/handoff/` | 12-06 | GPU GMU 阶段交接 |
| `handoff-metal-2026-12-08.md` | `docs/handoff/` | 12-08 | Metal 插件阶段交接 |

## 仍然有效、留在原目录的交接

- `docs/handoff/START-HERE.md`：当前验证过的构建 / 启动配方
- `docs/handoff/wifi-ui-contract-0389.md`：Wi-Fi UI 契约当前交接
- `docs/handoff/usb-*.md`、`lockdown-ipc-0382-audit.md`：USB 设备模式 / lockdown 线
- `docs/handoff/touch-gic-interrupt-2026-12-18.md`、`torch-bringup-2026-12-12.md`、
  `haptics-status-2026-12-12.md`、`boot-profile-m1.md`、`ioaudio2-protocol.md`（iOS 协议参考）
