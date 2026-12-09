# 内核 Audio 改动快照（2026-12-09）

来源：`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10/dxb/xnu`
状态：已在本地构建树编译通过（`kernel.development.marble` 包含全部符号），**尚未开机验证**。
计划：验证通过后回灌为补丁（新增 0367 系列），不要直接改补丁序列里的旧文件。

## 方案

参考项目（FoXLinne-UniXNU_marble）的音频实现**原样**放进
`iokit/Kernel/arm/MarbleAudio/`，唯一改动是传输层：它原本自带一套 GLINK/ADSP 栈，
这里替换成我们已经在用的 `bsd/dev/marble_glink.c`（adsp_apps 通道），通过
`MarbleAdsp.h` 的 `marble_adsp_channel`/`marble_adsp_send` 接口对接（`MarbleAdspShim.cpp`）。

移植文件（与参考项目逐字节一致）：
- `MarbleAudio.cpp`：板级层 —— GENI SE15 I2C、AW88263 x2 (0x34/0x35)、AudioReach TDM 96 kHz
  PCM32、`/dev/marble-speaker` 字符设备、DMA 的 SMMU stream（SID 0x1801，IOVA 0x30000000）
- `audio/ShengGpr.c` `audio/ShengAudioReach.c`：GPR 与 AudioReach/APM 协议编码
- `GeniI2c.c`、`MarbleAdsp.h`、`audio/MarbleSpeakerAbi.h`、`audio/MarbleAmplifierProfile.inc` 等

## 我方修改（`patched/`）

- `bsd/dev/marble_glink.c`
  - 客户端挂接 API：`marble_glink_client_attach/send/start`
  - 发送队列（16 × 512 B，带锁）——客户端线程只入队，FIFO 只由 pump 线程碰
  - `g_client_pump` 线程持续 drain RX，否则探测函数返回后 DSP 的回复无人读取
  - `marble-audio=` 非零时跳过旧的 APM/功放/合成音诊断路径（同一通道不能有两个协议主人）
- `bsd/dev/marble_adsp.c`：Q6 起来、`marble_glink_probe()` 之后调用 `marble_audio_bringup()`，
  并加 `marbleaudiosoak`（默认 120 s）让自动复位前留出握手/播放时间
- `bsd/dev/marble_audio.c` / `marble_ufs.c`：旧函数改名 `marble_audio_legacy_probe`
  （与参考项目导出的 `marble_audio_probe[64]` 诊断数组重名，链接冲突）
- `iokit/conf/files.arm64`、`iokit/conf/Makefile.arm64`：新文件与 include path

## 启动参数

- `marble-audio=1`：只启动板级线程（DMA 前不准备 SMMU 会拒绝启动）
- `marble-audio=2/3`：准备 SMMU stream + DMA 窗口 + 启动线程（当前用 3）
- `marbleaudiosoak=<ms>`：自动复位前的等待时间

## 保留的已知 bug

参考项目记录：**锁屏后扬声器无声**（MobileKeyBag 锁定状态导致 HAL 不再 StartIO）。
按用户要求原样保留，不修。

## 用户态

`userland/audio/marble_audio_plugin.c` 改为写参考的 `/dev/marble-speaker` 包协议：
32 字节头 + 每个 48 kHz 立体声帧重复成两对 PCM32（即 96 kHz 采样保持），
StartIO/StopIO 发 START/STOP。二进制已重新编译（`userland/audio/out`，87,344 B，
小于 AppleAOPAudioPlugin 的 65 块槽位 264,256 B），但尚未写入设备分区。
