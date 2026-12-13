# 0370 · Speaker 格式协商与映射存续期采样

与 0369 恢复轮相比，唯一改变的输出行为是把 Speaker 当前格式和可用格式固定为与映射匹配的
48 kHz 双声道 S16。保留原来的 512 帧、2048 B 描述符、状态页及其他节点。观测代码仅记录
调用结果、缓冲统计和两个旧设备名的查找，未启用旧插件安装、图、功放、GPU 或媒体载荷。
保留 `sweetwpa=0` 恢复路径，iOS 根卷上的两个历史插件目录保持原样。

仅一次 RAM 启动。`images/audio2-s16-0370-20261213.img` 的 SHA-256 为
`50394ec0b1c2030d11f7d893b00a4af4995243eb69fc2691a688b6bac24c08c4`。
`marbletime=1797166901`，584 B。dxb `31f2bf5` 基于 `19d6233`，本地编译链接完成。
raw kernel `d4aa522c51c1873a0930ce3fbe8a82c6b981babc3e64b7c628da42dfb2cb860e`，
唯一 CNTP NOP 后 `8e2fca908c445b8ec49a7ea842143d870d5d6c7927d65fcd9d1ec84eac9a2820`。
四个源文件重放一致，0370 共 14 个 hunk。严格 stub、ASan/UBSan、18 组隔离开关、瞬态写入、
关闭与线程失败、57 个格式创建失败场景、两个旧节点的过滤和限额均通过。镜像的 14 个 marker、
10 个段、30 个 RAMDisk 条目与重新生成的 391107 条 prelink 重定位已核对。

1. 仅解析与 `marbletime` 匹配的原始 ring 有效窗口，核对文本一致性和本轮隔离参数。
2. 要求 `FORMAT: ok=1 stream=200 rate=48000 frames=512 bpf=4`，loader 恢复、iOS 用户态、
   实际 mediaserverd PID、Speaker 通知与 `0x100000c8` 的成功 VM 映射均不得回退。
3. 按 PID 分开记录 `CALL` 的 selector、参数形状和结果。selector 6 激活与引擎启动分别判断。
   `LIVE` 至少有两个不同 reads 值才说明观察持续。若 active 未增长，不能声称覆盖了激活期间。
4. `nz>0 peak>0` 才表明曾看到非零内容，`changes>0` 另证内容变化。`status` 只是状态页前八个
   64 位字中曾见非零的位图。报告采样间隔为请求的 4 ms，可能漏过更短写入。不开功放，不采集音频原文。
5. 同 PID `LEGACY` 只证明存在旧设备名查找，缺失不能证明插件没有加载。手动重启只记操作事实。
   无有效 ring 或 panic 则停止本候选，不重试。原始日志和固件留在本地。
