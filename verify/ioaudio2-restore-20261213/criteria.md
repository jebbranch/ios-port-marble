# 0369 恢复原版 loader 后验证 IOAudio2

仅一次 `fastboot boot`，使用 `images/audio2-restore-0369-20261213.img`。
镜像 SHA-256 `62a0c655185a9c83d65319f733b7d6f7944d80d52fce8eddf820196d8603f02a`，
`marbletime=1797160325`，boot-args 584 B。与上一候选相比只新增 `sweetwpa=0` 并更新时间。
同一内核 `f844b3d42a07d19318b8abfc86d3fcc47d899d908cf753facbaeceb2fcdfd45d`，
一处 CNTP NOP、10 个段、7 个 marker、30 个 RAMDisk 文件、391107 条 prelink 重定位及
三个 prelink 文件摘要通过。再次通过补丁重放、严格 stub 编译、ASan/UBSan 与 18 组隔离测试。

设备已在 Recovery。现有卷头和上轮 `postflight.json` 相同，旧 ring 为 45430 B、seq 2。
用户确认设备未变并要求直接开始，沿用上轮 `.real` 身份核验，跳过重复读取。XNU 会把
该备份恢复至 iOS 卷中的启动路径。禁止刷机。保留 120000 ms 延迟和自动复位。

1. 只认本次原始 ring 有效窗口，须有唯一且相符的 `marbletime`、非零 total 和 seq。
   `marble_ufs.c` 中两者每次启动从零开始。不能拿窗口之外的旧记录判成功。
2. 要求看到 `MARBLE WPA: staging disabled`、`restore=0 path=/usr/libexec/launchd_cache_loader`，
   无后续 shim 安装，且能以同轮 `mediaserverd[PID]` 证实越过早期启动。文件内容另计。
3. 要求 Speaker 注册、该 PID 打开 IOAudio2、`notify uid=Speaker` 对应 PID、type=0、set=1、rc=0。
   以该 PID 的 type 0 VM 成功作为观测对照。PID 不写死，重启后各 PID 分开判读。
4. 需要 stream 200 的 512 帧、2048 B descriptor 及同一 PID 的 `type=0x100000c8 ok=1`
   且映射字节数非零。无请求、请求失败、仅激活、仅状态页映射分别记录。
5. 单独记录 stop 快照，非零样本数和峰值都大于零才算看到数据。无快照不能判断静音。
   `marbleglink=0 marblebringup=0 marblelisten=0 marbleamp=0 marblei2c=0 marblegpu=0`
   且 Metal、旧音频安装器关闭。本轮不验证 DSP 或听感。
6. `isolated glink=0 reboot=1` 和 `PSCI SYSTEM_RESET` 加设备实际返回为复位通过。
   若 panic、未返回或无新 ring，停止该候选的上机实验，不自动重试。
