# HAL OPEN hang 修复

## 授权与范围

操作者在本会话授权修复和必要实机验证；自动重启必须通过 cmdline 的
`marblereboot=1`。仅对指定设备使用 `fastboot boot`，不启动 GPU 探测。
先证明 OPEN/CLOSE/UNMAP 与自动复位，再考虑连续流；不把静音或 buffer DONE 当出声。

## 审计纠正

原两份 AUDIT-REQUEST 的“半个 TX_DATA 头”结论不成立：
`CMD_TX_DATA=9`、`CMD_RX_INTENT_REQ=7`、`CMD_RX_DONE_W_REUSE=14`。
`ring-tl` 最后 `cmd=0xe / avail=8` 是完整的 RX_DONE；实际分支离线执行后
tail 从 3024 变为 3032，intent 112 释放。真正的 intent 请求只有一次且已回应。
本轮日志缺少 panic 不能证明 watchdog；当前 IOWatchdog 是不触发复位的兼容服务。

实际构建树基线为 `e721503`，与 `out/kernel.tl` 对应；除唯一 CNTP NOP 外
当前 raw kernel 与 kernel.tl 相同，镜像的 __TEXT_EXEC 也逐字节匹配。
xf/rxh/tl 三轮 raw 的有效窗口与 decoded 逐字节相同，身份都与对应镜像匹配。

确定的配置缺陷：profile=2 直接进 g_hal_bringup，却只对显式 halstream 检查 guard；
S1/IOVA/SHM 等消费者仍读原始参数，profile 未提供默认值。
真实 cmdline 的离线结果是 guard=0、入口仍进入，s1/iova/shmhi/listen/s1ap 都为 0。
旧 profile=1 是 800 B inline OPEN；profile=2 是读取共享描述符的 40 B OOB OPEN，
前者成功不能证明后者的 DMA 地址可读。

## 本地修复

- 用同一 resolver 读取显式参数及 profile=2 默认值；显式冲突不被静默覆盖。
- 恢复历史验证过的 32-bit IOVA `0x1ffe8000`、S1 AP=3、SHM 高字=1；
  guard、SMMU、图配置、早期功放绕过与 HAL bridge 共用该 resolver。
- HAL 入口统一经过 guard；电池线程及第二协议 owner 被拒绝。
- `marblereboot` 从零值禁用表移出，仅接受 0/1，按操作者要求用于有限测试后复位。
- 发 OPEN 前再检查实际 S1 bank/window、IOVA/PA 与 SHM 状态。
- `marblehalcheck=1` 只执行 OPEN/CLOSE/UNMAP，不 PREPARE/START、不提交 PCM、不开功放。

没有更改 GLINK 命令编号、intent 数量、残包处理或 RX tail 的规则。

## 证据与重放

`verify/audio-hang-repair-20261212/` 保存本地配置、adapter 检查和源码 overlay。
`baseline.patch` 是本轮三份既有文件的固定快照，`source.patch` 是只针对该快照的修复。
两者可在空目录按顺序 git apply；重放后四份源文件必须逐字节一致。
这条 dxb 本地分支包含此前尚未同步到公共 patch series 的改动，
因此本轮不声称 canonical CI patch-chain 已同步，也不推送或上传含固件产物。

26 个真实配置/入口场景通过，实际 adapter 62 项检查通过；核心遍历全部 65536 个
S16 值，共 136656 项断言通过。严格 stub 使用
`-Wall -Wextra -Wformat=2 -Werror` 及 ASan/UBSan。
整文件额外 Werror 检查暴露历史未用变量/参数等告警，须与基线对照；不把旧告警
通过关闭全局检查包装成“全树 Werror 通过”。

## 当前判决

第一轮实机通过：`OPEN / CLOSE / UNMAP` 全部 `status=0`，随后主动
`PSCI SYSTEM_RESET` 并返回正常 Android。新 ring `marbletime=1797082397`、
total=`156870`、sequence=`232`，raw/text 有效窗口逐字节一致。
同样的 `RX_DONE / avail=8` 后收到 OPEN 应答，实机否定了原文“半包”解释。
详见 [`check1-result`](../../verify/audio-hang-repair-20261212/check1-result.md)。

第二轮也通过：与 check1 同内核/prelink，只切 `marblehalcheck=0`；OPEN/PREPARE/START/
STOP/CLOSE/UNMAP 六项均 `status=0`，30/30 buffer DONE、reject/fault=0，正常
teardown 后主动 reset 回 Android。输入是内核正弦 1024 帧，衰减 1/32 后峰值 250；
其余 26624 帧静音，功放未开、HAL PCM 未证明。详见
[`check2 result`](../../verify/audio-hang-repair-20261212/check2-result.md)。
本任务累计新增启动 2 次；历史绝对总账未统一，不外推预算总数。
源码配置缺陷与修复效果已实机确认；旧轮最终硬件复位的具体来源仍未知。

## 后续用户态路线边界

用户明确选择延迟较低的 **IOAudio2 / mediaserverd mapped-buffer** 路线，不再使用
旧 AudioServerPlugIn / `/dev/marble-speaker` / `marble-audio=3` 播放栈。不要把两套
user client、缓冲区 ABI、时钟或功放状态机拼在一起。

check1/check2 都没有启用 `marbleaudioprobe`（ring 是 `gate flag=0 exp=0`），也没有
IOAudio2 user-client open、selector 或 audio-buffer map；check2 的 `MARBLE SINE`
来自内核自身。它们只验证 `marblebringup=2` 的 GLINK/AudioReach 后端。

较早的 IOAudio2 实验已证明 mediaserverd 能 open Speaker，并以 selector 6 激活
stream 200；当时未观察到 `clientMemoryForType(0x100000c8)` 请求。因此低延迟路线
目前只证明控制握手，**PCM 还未从 mediaserverd 到达内核，更未接到 AudioReach**。
后续应独立实现/验证 IOAudio2 stream memory 的所有权与消费，再接现有 bounded
AudioReach 后端；在真实 PCM 通过格式、帧数和峰值判据前保持功放关闭。详见
[`audio-ioaudio2-plan`](audio-ioaudio2-plan.md) 与
[`ioaudio2-protocol`](ioaudio2-protocol.md)。
