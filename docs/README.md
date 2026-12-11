# docs 目录说明

文档按**用途**分四类，不再平铺。新增文档请放进对应目录，文件名保留日期。

## handoff —— 交接与可复现配方

给"接手的人"或"下一次开机的自己"看。回答：**现在怎么做**。

- `START-HERE.md` 可复现配方（环境、镜像、开机流程）
- `HANDOFF-2026-11-05.md` / `HANDOFF-2026-12-07.md` 阶段性交接
- `GPU-HANDOFF-2026-12-06.md` / `handoff-metal-2026-12-08.md` GPU 与 Metal 的交接
- `wifi-ci-handoff.md` / `wifi-station-handoff.md` / `wifi-foxlinne-port.md` Wi-Fi 三条线的交接
- `usb-bringup-2026-12-11.md` USB 设备模式：现状、已踩的 10 个坑、验证清单

## questions —— 待决问题与外部讨论

给"还没答案的事"看。回答：**卡在哪、问了谁、对方怎么说**。

- `QUESTIONS-2026-12-09*.md` 待确认问题（中英各一份）
- `questions-2026-12-08*.md` 上一批问题
- `blocker-2026-12-09-*.md` SMMU fault 这条 blocker 的往来与复盘
- `conflicting-requirements-2026-12-10.md` 项目里互相打架的 10 条要求

## status —— 现状与过程记录

给"现在到哪一步"看。回答：**已经验证了什么、还差什么**。

- `STATUS.md` 当前状态总表
- `CURRENT.md` 最新一次（2026-12-10）的结论与两条线状态
- `BUILD-TREES.md` 编译树布局与构建配方
- `chronology.md` 唯一编年史，按时间追加
- `status/audio/` 音频各阶段记录（11-07 至 11-15）
- `status/gpu/` GPU 审计、诊断、待评审
- `status/metal/` Metal 插件从 m0 到 submit-fixed
- `status/wip-2026-12-07/` 当天的临时稿

## reference —— 参考资料

给"要查细节"看。回答：**协议长什么样、资产从哪来**。

- `haptics-abi-2026-10-30.md` 触感 ABI
- `vendor-gpr-packets.md` / `vendor-graph.md` 厂商 GPR 报文与音频图
- `speaker-path.md` 扬声器链路
- `required-assets.md` 需要自备的资产与许可
- `metal-bridge-ci.md` Metal 桥的 CI 形态
- `marblelog.md` ring 日志机制

## 另外两个非文档目录

- `docs/traces/` 厂商 kprobe / GPR 抓包原始数据
- `docs/data/` 结构化数据（保留原位）

## 规则

1. 日期写进文件名，不写"最新""最终"这类词。
2. 过程记录进 `status/`，结论进 `handoff/`，没答案的进 `questions/`。
3. 移动文档后请同步 `README.md` 与 `AGENTS.md` 里的链接。
