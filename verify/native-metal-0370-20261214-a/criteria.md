# NativeMetal A725 · 0370 · A

2026-12-14，用户已授权真机 GPU 验证。这个镜像只做一次 `fastboot -s "$SERIAL" boot`。
保持 0370 内核和同源 prelink，切换到原生用户态。保留两轮 blit，不附加 compute 工作负载。
关闭音频安装、功放、GLINK 与 WPA 安装。先恢复原 loader，再由 0370 写入已签名的探针专用
loader、探针及插件（NativeAdrenoMetal 和 A11 位置）。这会改变 iOS HFS 根卷上的文件。
没有 Android 刷写。90 s ADSP 延迟后预期进入 GPU 自动复位分支，未回设备时不重发。

`images/native-metal-0370-20261214-a.img`，126373888 B，SHA-256
`e199514e8a135ab8c7838f12633829bd148a7becebb6a99dc80a8020275d3bdc`。
`marbletime=1797241381`，584 B。原始 0370 与 [原判据](../ioaudio2-s16-20261213/criteria.md) 一致，
已核 CNTP NOP、10 段、37 项、三件可执行文件签名和 marker，RAMDisk 无 Turnip。
`metal.bin` SHA-256 `69ea0570d6cab4f45427bb1c37f298e55bb36fd8d52c5724513371a9bdb61077`。
检查用 `python3 -I tools/verify_native_metal.py images/native-metal-0370-20261214-a.img 1797241381`。

1. 只认原始 ring 的有效窗口，启动参数中 `marbletime` 必须匹配，且本轮 `marblegpu=2 marblegpudelay=2000 marblemetal=1 sweetwpa=0`。旧日志、未完成启动或 panic 均单列。
2. 查 GPU 初始化、loader 恢复、`plugin staged` 四项返回值及长度 `15989216/813/88320/69184`，然后看探针 PID、服务匹配与插件发现。手动载入仅供诊断。
3. 原生发现需 `A725-8796-v1`、`NMV2MetalDevice`、设备名带 `Adreno 725`，分别核对 method 15、非零 `acceleratorPort` 和 `NMV2CommandQueue`。缺行标未知。
4. 两次提交各核对探针 PID、method 5 输入 3104 B、成功返回 8 B 非零 fence、完成状态 4、无错。对同一 4096 B buffer 的中间 3968 B 先写 `ab` 再 `54`，两轮均需 `bad=0 guard=0` 且 `native-v2 result=0`。内核侧另计提交和 fence 记录。失败记录最后有证据的步骤。
5. 分开记录 backboardd、SpringBoard、其他进程的连接、崩溃和 SMMU 错误。只在有实际提交的窗口评估 fault。blit 不能证明桌面合成成功，闪屏以操作者目视为准。原始资料只在本地保留。
