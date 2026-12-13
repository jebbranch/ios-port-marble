# 0369 已通过原生 Speaker 映射，未观察到播放数据

按 `abfd980` 冻结的 [判据](criteria.md) 执行一次。操作者确认进行了交互，随后手动重启
返回 Recovery。预定的 PSCI 复位未测，按操作者要求不排查复位原因。

本地 `logs/raw/ring-audio2-restore-0369-20261213.bin` 是 SWEETLOG v1，容量 4194304 B，
`total=211059 seq=51`。从偏移 4096 开始的有效窗口与解码文本逐字节一致，SHA-256 为
`37e87062f39de299ac0998b423c06fdd4fca59199808f5d6452c9348730c93a1`。
窗口中只有一个 `marbletime=1797160325`，与镜像相符。以下行号指该窗口的解码文本。

| 检查 | 本轮证据 |
|---|---|
| 早期启动 | 248–249 行 WPA staging disabled、`restore=0`，无后续 shim 安装。SpringBoard 和 mediaserverd 已运行。未另读 loader 全文 |
| 隔离 | 238、246 行 I2C 和 GPU 关闭。无 GLINK 图、功放配置或新安装音频插件的日志 |
| 客户端 | 717、2336、2360 行确认 mediaserverd 的 PID 为 28。808–812 行打开 Speaker，状态页 VM 65536 B 成功，通知 `type=0 set=1 ref=0x29 rc=0` |
| 输出映射 | 814、825、830、833 行共 4 次返回 512 帧、2048 B 描述符。815、831、834 行共 3 次 `target_pid=28 current=1 type=0x100000c8 ok=1 bytes=2048`。不把描述符请求数当作 VM 成功数 |
| 配置与启动 | selector 3 一次，输入 32 B。selector 6 共 31 次，激活 15 次，停用 16 次。未见 selector 0/1 或 trap 调用。Codec 通知注册和注销各 37 次 |
| 数据 | 16 次 stop 均为 `nonzero=0 peak=0 hash=0xd2063dc5`，包含 2793 行按键后的 6 组启停。停用时才取样，无法排除中间有瞬态数据。未证明 PCM、DSP 或声音 |

## 路由的干扰因素

在 Recovery 中按当前 HFSX catalog 只读检查了两个 HAL 目录。`AppleAOPAudioPlugin.driver`
下的 `Info.plist` 为 `com.marble.audio`，工厂 `MarbleAudio_Create`。可执行文件的前缀与
本地 `out/audio-payload/audio.bin` 逐字节相同，含 `Speaker` 与 `/dev/marble-speaker`，
全文件长度 264256 B，SHA-256 为 `b017a753e26f12ee3b5fa3f3f3dc9242dceaac362b8b75143d8127069c286bc1`。
另一个 `MarbleAudio.driver` 的 Info.plist 也注册同一工厂。`marbleaudioinstall=0` 只阻止
本轮写入，无法排除上轮落盘插件继续参与设备枚举。尚无本轮旧插件 StartIO 的证据。

与 iPhone X 的 `ioservice.txt` 第 13104 行对照（该快照是 20D67，目标是 20H392），
当前 Speaker 缺少 `current format`，
并公布了当前 2048 B 描述符无法容纳的宽采样格式。系统的 `Codec` 配套节点同时缺少实际流。
后续单独验证这些因素。保持原生 IOAudio2 路线，勿把旧插件的播放或合成音算入验证。
