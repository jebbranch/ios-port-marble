# docs 目录说明

文档按**用途**分，不再平铺。新增文档请放进对应目录，文件名保留日期。

## handoff —— 交接与可复现配方

给"接手的人"或"下一次开机的自己"看。回答：**现在怎么做**。

- `START-HERE.md` 可复现配方（环境、镜像、开机流程、MPSS 基带专用路径）
- `wifi-ui-contract-0389.md` Wi-Fi UI 契约当前交接
- `usb-bringup-2026-12-11.md` / `usb-lockdown-20H392.md` / `lockdown-ipc-0382-audit.md` USB 设备模式与 lockdown 线
- `touch-gic-interrupt-2026-12-18.md` / `torch-bringup-2026-12-12.md` /
  `haptics-status-2026-12-12.md` / `boot-profile-m1.md` / `ioaudio2-protocol.md` 其他专项参考

历史交接（HANDOFF-2026-11-05、HANDOFF-2026-12-07、GPU-HANDOFF-2026-12-06、
handoff-metal-2026-12-08、STATUS-2026-12-12、audio-*、wifi-* 旧交接）已移入 `archive/`。

## questions —— 待决问题与外部讨论

给"还没答案的事"看。回答：**卡在哪、问了谁、对方怎么说**。

- `QUESTIONS-2026-12-09*.md` 待确认问题（中英各一份）
- `questions-2026-12-08*.md` 上一批问题
- `blocker-2026-12-09-*.md` SMMU / GPT 等 12-09 前后 blocker 的往来与复盘
- `conflicting-requirements-2026-12-10.md` 项目里互相打架的要求

## status —— 当前状态与唯一编年史

- `STATUS.md` 当前状态快照（先看这个）
- `chronology.md` 唯一编年史，按时间记录每轮结论与证据

## archive —— 归档的历史文档（2026-12-26 整理）

被后续工作取代的判决、过程记录与旧交接，只作证据与背景，**当前状态不看这里**。
索引见 [`archive/README.md`](archive/README.md)。

- 旧 `status/CURRENT.md`、`status/BUILD-TREES.md`、`status/status-log.md`
- 旧音频线 `status/audio/`（AudioReach HAL / IOAudio2，暂停在 73/120 的时代）
- 旧 GPU / Metal 线 `status/gpu/`、`status/metal/`
- 旧 Wi-Fi 交接 `wifi-ci-handoff.md`、`wifi-station-handoff.md`、`wifi-foxlinne-port.md`
- 旧阶段性交接与临时稿（`wip-2026-12-07/`、`AUDIT-REQUEST*`、`audio-*` 等）

## reference —— 参考资料

给"要查细节"看。回答：**协议长什么样、资产从哪来**。

- `haptics-abi-2026-10-30.md` 触感 ABI
- `marble-fixed-profile.md` 编译期固定启动 profile
- `vendor-gpr-packets.md` / `vendor-graph.md` 厂商 GPR 报文与音频图（注意：其引用的音频判决已归档）
- `speaker-path.md` 扬声器链路
- `required-assets.md` 需要自备的资产与许可
- `metal-bridge-ci.md` Metal 桥的 CI 形态
- `marblelog.md` ring 日志机制

## 另外两个非文档目录

- `docs/traces/` 厂商 kprobe / GPR 抓包原始数据
- `docs/data/` 结构化数据（保留原位；其中引用的旧音频判决已归档，路径可能失效）

## 规则

1. 日期写进文件名，不写"最新""最终"这类词。
2. 过程记录进 `status/chronology.md` 或 `archive/`，结论进 `handoff/` 或 `STATUS.md`，没答案的进 `questions/`。
3. 移动文档后请同步 `README.md` 与 `AGENTS.md` 里的链接。
