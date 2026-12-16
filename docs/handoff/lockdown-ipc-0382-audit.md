# 0382：本地审计已完成，服务端消息证据仍待实机

2026-12-16。接续 `599b0e1`、0381 O；本轮只做本地审计、修改、编译和打包，没有连接或启动设备。

## 结论与改动范围

既有 O 样本把 `lockdownd` 定位到 `FairPlayGetHWInfo` 的同步 Mach 调用；L、M、O 的同身份
launchd 日志有 288 次短时 `fairplayd.H2` 生命周期，全部 `exit(0)`。这些证据不能证明 1203 已送达，
也不能把退出码 0 当作服务就绪。没有可据此安全更改原生服务初始化的返回值或分支。

[0382 补丁](../../xnu/patches/0382-marble-lockdown-ipc-diag.patch) 增加默认关闭的 `marblelddiag=1`：

- 在根设备日志初始化后、用户进程启动前报告 LD1 arm；即使 `marblesample=-` 也能独立启用。
- 仅接受完整进程名 `lockdownd` 和 `fairplayd.H2`。以 `proc_uniqueid` 分配不复用的 actor，
  PID 重用及同进程并发不能混入另一个生命周期。actor 中的 `who=1/2` 分别表示客户端/服务端。
- 记录请求号、阶段、大小、结果、单调时间、线程号，以及经过 `VM_KERNEL_ADDRPERM` 的端口 token。
  token 只能辅助同窗口内配对，不能跨启动或跨端口生命周期当作稳定身份。
- 退出证人放在 `exit_with_reason` 确认唯一退出线程、释放 proc 锁之后。记录 wait status、是否当前进程、
  主程序地址、保存的用户 PC/LR 和原子计数；不读取用户栈或请求正文。其他线程代为退出时不取错任务寄存器。
- 每个 actor 保留最初 32 个 IPC 阶段，额外保留所有 1203/1303 阶段和客户端接收等待。
  actor 最多 64 个，日志最多 2048 条；触限、格式失败分别有独立标记。单写前后均有换行。

USB 转发、服务配置、超时、消息正文、证书、配对和用户确认均保持既有行为。没有新增 GPU 或硬件路径。

## 阶段定义与判读边界

| ph | 位置 | 能证明什么 |
|---|---|---|
| 8 | `mach_msg2_trap` 入口 | 客户端进入 trap；即使之后在向量/选项校验处返回，也有入口证人。 |
| 1 | `mach_msg_trap_send` 入口 | 开始内核发送路径。 |
| 2 | copyin 成功、调用 `ipc_kmsg_send` 前 | 已解析发送权；端口 token 来自仍持引用的消息。 |
| 3 | 发送路径返回 | `rc=0` 仅为 Mach 发送成功；不等于服务端收到或业务成功。所有发送函数的错误返回也记录。 |
| 4 | 接收函数入口 | 进入接收路径；本身不能说明已经等待、成功取得接收权或收到了消息。 |
| 5 | `mach_msg_receive_results_kevent` 成功出队后 | 该进程取得对应编号的内核消息，尚未复制回用户态。 |
| 6 | 接收错误返回或 copyout/put-to-user 完成后 | `rc=0` 表示复制完成；不解析 MIG/FairPlay 正文中的业务返回码。接收失败时 id 为 0。 |
| 7 | 接收权/special reply 预检失败 | 尚未开始等待的接收错误。 |

接收可能通过 continuation 返回，所以不能只在 trap 调用点的下一行记录结果。证人放在正常调用、
continuation 与 kevent 都会进入的 `mach_msg_receive_results_kevent`。消息 ID、大小及端口 token
必须在 `ipc_kmsg_copyout` 或 `ipc_kmsg_put_to_user` 改写/释放消息之前复制为标量；后面的记录不解引用 kmsg。
计数描述上述阶段，不代表协议返回码。退出计数逐项原子读取；并发退出前的其他线程事件可能仍在途，出现不一致就保持未决。

消息行使用 actor slot 和 actor 内事件编号。多核追加的物理顺序不等于事件发生顺序；解析器先按 actor 归组，
再检查编号，允许 actor 声明晚于同进程另一线程的消息行。最初 32 个阶段缺项、重复编号、身份混杂、
截断、计数不符、触及上限、缺少 arm/actor 阳性对照均拒绝归因。记录上限约束意味着长时间停留后可能无法使用该窗口；
此时不把“没有后续记录”写成“没有收发”。

## 本地验证

构建树基线是已落成 0381 的 `45a475297881bac282f3dd2e6eb2a311f453bdcd`；0382 源码为
`5c5f3034cb79eb8a5de7af55484edffcfb4c9424`。补丁等于两者的八文件 diff。不是用当前 dirty diff 生成。

[主机测试](../../tools/test_lockdown_diag.py) 在干净 0381 基线和原始 XNU 标准补丁链上分别
`git apply --check` 后 apply，八文件与构建源比较（标准 `bsd/conf/files` 保留自身布局，新增编译项恰好一次）。
实际发送、接收、退出与证人代码均经过 `clang -Wall -Wextra -Wformat=2 -Werror`、ASan、UBSan，验证：

- 成功发送/出队/copyout，并将真实 C 输出送入 [LD1 解析器](../../tools/read_lockdown_diag.py)；
- 长度、复杂消息 descriptor、用户数据提取、copyin、send、copyout 和接收预检错误；
- 消息已释放/字段已改写后仍能记录原始标量，无 UAF；
- 同进程 16 线程竞争唯一 actor、同 PID 新 UID 分离、完整进程名匹配及非目标不输出；
- 最大数值、无有效用户寄存器、actor/记录上限和格式失败，最长测试写入 225 B；
- 默认关闭、非法启用值、其他 board 的宏移除；
- 解析器的完整收发、异序追加、截断、错身份、缺项、触限和计数不一致拒绝。

完整 DEVELOPMENT/ARM64/MARBLE iOS-target 内核编译和链接成功。新源文件无警告。
早期编译发现新头文件未导出以及 BSD 看不到 task 内部结构，分别通过 `osfmk/ipc/Makefile` 导出和
OSFMK 层的只读地址 helper 修正；没有改构建器来放宽这两项错误。原子操作改用 C11 接口，消除本次新增的声明顺序警告。
严格 stub 不是完整内核 `-Werror` 构建：全树仍有原有警告。

USB 的 standard/unified 两套回放与事件回归通过；SMP2 40 轮、640 帧、锁与引用平衡及异常回归通过。
原 0381 O 镜像的完整 checker 回归通过。所有检查均无设备访问。

```sh
python3 -I -B tools/test_lockdown_diag.py --source "$XNU_SOURCE" --replay
python3 -I -B tools/test_lockdown_diag_reader.py
python3 -I -B tools/test_sample_ring.py --source "$XNU_SOURCE"
python3 -I -B tools/test_usb_mux.py --source "$XNU_SOURCE"
python3 -I -B tools/test_lockdown_jobs.py
```

镜像身份、哈希和冻结实机判据见 [P 本地结果](../../verify/native-metal-0382-20261216-p/local-result.md)
及 [P 判据](../../verify/native-metal-0382-20261216-p/criteria.md)。尚无 0382 实机结果；服务端的真实缺失项仍待设备验证。
