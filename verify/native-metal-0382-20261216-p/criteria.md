# 0382 P：核对原生服务的 1203 / 1303 消息链路

2026-12-16。只完成本地准备，**尚未获得本轮启动授权，尚未访问设备，启动次数为 0**。
下表在任何实机验证之前冻结并提交。设备到位后另行确认一次 RAM 启动，执行前重新核对目标身份、
Recovery 根卷签名及可用块数。不会重跑 0381 O。只允许 `fastboot boot`；不刷写、不主动配对。

保持 O 的用户态、USB 实现、m1 八项、120 Hz、音频关闭和最多 30 个 buffer、90 分钟定时复位设置。
唯一实验变量为 0382 LD1 观察仪器，显式增加 `marblelddiag=1`。待验证窗口先观察第一轮服务生命周期，
约 90 秒和 210 秒继续采样 `lockdownd`；64 actor 或 2048 条上限触发后视为缺证，不自动再开机。
服务每 10 秒重启时 actor 上限大约在十分钟后达到，不以 90 分钟后旧尾部日志作无收发证据。

候选 `images/native-metal-0382-20261216-p.img`，126418944 B，SHA-256
`2a1ca6174e9b4a7e3cdc0b2039245e3b0985cf82cc381119716cf4f493e9f4e5`。
`marbletime=1797416673`，启动参数实读 509 B，比 O 只多 `marblelddiag=1`（及本轮时间戳）。
完整离线证据见 [local-result.md](local-result.md)。

| 同一启动窗口中的观察 | 可作出的判断 |
|---|---|
| ring 有效窗口、全部 marbletime、完整 cmdline、CFG1 和 SMP2 arm 匹配 | 身份可用；否则不分析本轮消息。 |
| LD1 arm=64/2048/32，有 lockdownd 和 H2 actor；无 limit/drop、截断、混轮次或缺初始编号 | 仪器具备阳性对照；缺少任一项只标记证据不足，不把缺行当作未执行。 |
| 客户端 1203 `ph=8/1/2/3`，其中 ph3 rc=0 | 进入 trap、完成 copyin、Mach send 成功。ph8 后无 ph1 只能定位在更早校验段。send 成功不证明服务端接收。 |
| H2 的 1203 `ph=5`、`ph=6 rc=0`，端口 token 与客户端发送阶段吻合 | 分别证明出队、复制到服务端用户态；同号不同 token、跨端口生命周期或无法唯一配对时不声称同一请求。 |
| H2 的 1303 `ph=2/3 rc=0`，客户端 1303 `ph=5/6 rc=0` | 分别证明回复发送和复制给客户端；正文未被检查，不称 FairPlay 业务成功。 |
| 同 actor 的 exit / counts，UID/PID 对齐；`self=1` 且 mh/PC/LR 有效 | 记录真实 wait status 和退出调用点；若没有收到 1203，不能称收到后拒绝。self=0/无寄存器不做调用点归因。 |
| SMP2 至少两轮完整样本 | 核对 lockdownd 是否仍在原调用链；栈变化不能单独证明请求完成。 |
| USB QueryType 得到有效原生回复，随后公开的 ProductType / ProductVersion / BuildVersion 成功 | 逐项记录应用层进展。62078 连接、内核写入或 ph3 不能代替 QueryType 回复。 |
| 实际连接通知、用户看到的信任提示、Finder 识别 | 分开记录。不主动 Pair，不修改信任资料。 |

若 H2 在初始事件阶段退出而未进入接收路径，先依据 PC/LR 和同版程序确认初始化依赖；若 1203 已送达但
没有 1303，再调查处理路径；若 1303 已复制给客户端而 USB 仍无回复，继续核对客户端后续启动和套接字读取。
所有分支都要求本轮阳性对照和完整证据，不用本地合成成功代替实测。

```sh
python3 -I -B tools/verify_native_metal.py images/native-metal-0382-20261216-p.img 1797416673 \
  --kernel 0382 --base out/native-metal-0382-20261216-p --fb-hz 120 --sample lockdownd
python3 -I -B tools/read_lockdown_diag.py "$RAW_RING" 1797416673 --text "$DECODED_RING"
python3 -I -B tools/read_sample_ring.py "$RAW_RING" 1797416673 --text "$DECODED_RING"
```
