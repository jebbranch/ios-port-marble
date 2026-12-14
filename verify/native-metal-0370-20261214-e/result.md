# NativeMetal A725 · 0370 E · 30 Hz panel cadence did not remove UI stalls or corruption

2026-12-14，台北时间。按已提交的 E 轮判据，在 D 的交互镜像上只增加
`marblefb_hz=30`，从 Recovery 只执行一次 RAM-only `fastboot boot`。没有刷写 Android
分区，也没有改变 0370 内核、NativeMetal、固件或探针。

## 镜像与启动身份

- 镜像：`images/native-metal-0370-20261214-e.img`，126377984 字节。
- SHA-256：`05f99e16671b70b5f57bd9a33bf367ba0341e5dc9e09c7e3a0065a1ccccf5ff7`。
- 启动参数实际含 `marblefb_hz=30`，命令行 584 字节；没有 `marblereboot=1`。
- `python3 -I tools/verify_native_metal.py images/native-metal-0370-20261214-e.img 1797247139 --keepalive --fb-hz 30` 通过；CNTP NOP、内核 10 段、RAMDisk 37 项、三个签名及 XR/AIR/DRAW marker 均通过。
- 与 D 相比，完整 MARBLEFW RAMDisk SHA-256 仍为
  `35c32e417115c00180aad402028ebe47caa52209d5f00e261ecc5a80693bbcfa`。

## 操作者结果

操作者在锁屏、下拉控制中心、打开 App、返回桌面等密集 UI 更新场景中仍观察到明显卡顿，
并且仍出现花屏；随后已重启回 Recovery。把节拍从 D 的默认约 10 Hz 改到 30 Hz 没有消除
问题，因此刷新率参数单独不是根因。

## ring 身份与运行证据

Recovery 拉回的 ring 与本轮身份匹配：`marbletime=1797247139`，SWEETLOG v1，
`seq=225`，有效窗口 `260269` 字节且未回卷。启动行记录 `marblefb_hz=30`。

- backboardd 首批 16 次提交均 `rc=0`；SpringBoard 16 次提交均 `rc=0`。
- backboardd 完成回调抽样到 `n=2048`，抽样均为 `retired=1 wrc=0 completed=1`；显示驱动至少记录 2000 次 swap。
- 首 96 次 backboardd shader query 均命中；到 `q=128` 时累计 `hits=120 cold misses=8`，冷编译不能解释持续的交互卡顿。
- 全屏 surface 为 `1125x2436`、BGRA、`bpr=4608`；面板 framebuffer 为 `1080x2400`、stride `4320`、物理地址 `0xb8000000`。
- 未见 backboardd/SpringBoard 崩溃、SMMU SNAP/OWNER 或内核 panic；有 10 次 `MARBLE SMMU CLEAR`，不构成 SMMU fault 证据。

## 判决与下一步

E 证实 30 Hz 的 pending-swap 节拍已经生效，但没有解决卡顿或花屏。完成回调只证明命令
retired，swap 日志也早于像素复制；它们不能证明显示拷贝读取时 GPU 已完成或 surface 已停止
被 CoreAnimation 复用。下一轮保持 30 Hz，只改变显示路径：对待显示 surface 做 in-use
持有，并在 SwapEnd 采样的 GPU fence 未退休时把该帧延后；不直接改未知的 marble MDP/DSI
寄存器，不把 Topaz 的硬件地址照搬到本机。
