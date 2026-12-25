# 下一步 · GLINK before QRTR/QMI

0408 已经证明主动 SMP2P 是必要的，而且顺序正确。下一步沿同一条整链路
继续推进 GLINK，避免直接跳到 QRTR、QMI 或 `CommCenter`。

参考 `UniXNU_marble/package/MarbleModem.cpp` 和现有 `QcomGlink` codec，GLINK
准备应放在 PAS4 segment load 完成之后、`AUTH_AND_RESET` 之前

1. 在 AP↔MPSS partition 下创建或复用 item 478，大小 32 bytes
2. 创建或复用 item 479，作为 AP→MPSS FIFO，大小 0x8000
3. 查找 item 480，作为 MPSS→AP FIFO。它可能在 AUTH 前尚未出现
4. 用 item 478 的四个 index 建立 TX/RX `QcomGlinkFifo`
5. 初始化 GLINK version 1 和 intent reuse
6. 发送 `VERSION`，处理 `VERSION_ACK`
7. 等待或打开 MPSS channel，记录 `OPEN`、`OPEN_ACK` 和 remote open
8. 在 `AUTH_AND_RESET` 后轮询 FIFO，记录 GLINK version、channel、intent 和
   RX/TX message 计数
9. GLINK 稳定后再挂 QRTR node 0，再做 QMI DMS/UIM/NAS 服务发现

0409 的第一版建议只做 GLINK handshake 和服务发现 witness。不要在同一轮加入
RMTFS server、IPA/GSI、QMAP、VoLTE 或 PDP data plane。每一层分别记录
`map_rc`、item offset/size、FIFO descriptor、version result、channel state、
QRTR peer count 和 QMI service list。

0408 ring 中没有 GLINK、QRTR 或 QMI marker，所以这些能力仍然未声明。0408
本身不重跑，也不修改已经确认的 active SMP2P 结果。
