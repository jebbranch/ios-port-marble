# USB 能连接，为什么 QueryType 仍然超时

[0381 O 的两轮实机采样](../../verify/native-metal-0381-20261215-o/result.md) 均把 `lockdownd` 主线程定位到
`create_cesm_context` 中 `FairPlayGetHWInfo` 发起的同步 Mach 请求。此时尚未进入 `remote_worker`。
这解释了 [0379 M](../../verify/native-metal-0379-20261215-m/result.md) 和 O 的共同现象，即本地套接字可连接、
能写入字节，服务查询却没有回复。M 没有采样栈，不能反推它一定停在同一点。

实机 `fairplayd.H2` 的服务表覆盖请求 1203，最大回复长度与客户端预期一致。启动配置、程序文件和执行权限均存在。
本轮进程快照未见 `fairplayd.H2`。下一步核对该服务启动、退出、请求收到及回复完成事件，保留正常配对和用户确认。
当前没有服务端实际接收或返回错误的证据。

## 哪些参考项目走通了

### Pong 的故障阶段最接近 marble

本地 UniXNU 快照 `f0e9322` 的 `docs/zh/devices/pong.md` 记录了 139 至 142 的进展。原设备仓库在本次查询时
返回 404。下表使用仍可访问的 `xz1c/UniXNU-pong` 提交 `ad5f7a0`。其中 141 文档与
[RMX3551 保留的版本](https://github.com/Axiang-dev/UniXNU-rmx3551/blob/45c829bf7479a132c9e989fa5ffd5fb6814e706a/migration/ipados18/services141-native-usb-pcm.md)
的 Git blob 都是 `7e260f8640cc8a3421db0719a5cc129b59829849`。两个副本算同一次实测。

| 参考 | 实现与实测 | 对 marble 的意义 |
|---|---|---|
| [Pong 转发代码](https://github.com/xz1c/UniXNU-pong/blob/ad5f7a04288c2b154a28fb064b952233e6472719/userland/usb-mux.c#L198-L242) 和 [140](https://github.com/xz1c/UniXNU-pong/blob/ad5f7a04288c2b154a28fb064b952233e6472719/migration/ipados18/services140-native-lockdown-audio-volume.md) | 用户态桥接物理 DWC3 提供的 IOKit 服务，内核负责回环套接字。分别记录写入和回复。修改启动身份后，QueryType 仍超时。 | M 的桥在内核中，同样已看到写入。只调整身份缺乏依据。 |
| [141 原生服务启动](https://github.com/xz1c/UniXNU-pong/blob/ad5f7a04288c2b154a28fb064b952233e6472719/migration/ipados18/services141-native-usb-pcm.md) | 22H374 的日志停在 UseRaptorCerts 更新后。该项目针对缺失的硬件初始化做了版本专用适配，随后 QueryType 和机型、版本、Build 均有真实回复。 | 应先验证原生服务能处理只读查询。Pong 同轮有其他改动，不能直接推断 20H392 的根因。 |
| [142 原生配对](https://github.com/xz1c/UniXNU-pong/blob/ad5f7a04288c2b154a28fb064b952233e6472719/migration/ipados18/services142-wake-usb-audio.md) | 收到 Pair 后才暴露主机连接状态缺失。项目把真实接口状态和插拔事件接到服务，并让描述符与系统身份一致。文末实机追加报告配对验证、启动会话成功，操作者确认 Finder 识别。 | M 已有发布端计数，尚缺消费端证据。[汇总页](https://github.com/UniXNU/UniXNU/blob/f0e93225383acbe946b3414cef7399dbfb9786e5/docs/zh/devices/pong.md#L686-L731) 的早期记录仍标记待确认，后续设备信息一节也记载了配对和 Finder 识别成功。 |

### FoXLinne 同机型和 UniXNU sheng 采用 Apple 设备栈

[MarbleUsb.cpp](https://github.com/FoXLinne/UniXNU_marble/blob/4f1be137e4be7ba69db37b2ba69306fba601f4cd/package/MarbleUsb.cpp#L529-L581)
与本地 `7a0d68f` 都在连接时发布 `IOResources.AppleUSBCableType=USBHost`，断开时移除，加载 AppleUSBXDCI，
并指定 `standardMuxOnly`。上游有额外的重连处理。[QcomDwc3](https://github.com/UniXNU/QcomDwc3/blob/f5edd26d8c539a4faff2c6de151ba4a3c8796bde/QcomDwc3.cpp#L724-L736)
和 [sheng 设备记录](https://github.com/UniXNU/UniXNU/blob/46e733132a52b16fb92f12802cfbe244814e6f2b/docs/zh/devices/sheng.md#L830-L871)
说明该属性用于触发启动事件，`configd` 提供设备描述。具体接口见 [USB 适配文档](https://github.com/UniXNU/UniXNU/blob/46e733132a52b16fb92f12802cfbe244814e6f2b/docs/zh/porting/usb.md)。

本机 `20H392` kernelcache 的 239 个标识符里有 `AppleSynopsysOTGDevice`、`AppleT8011USB`、`AppleUSBDeviceMux`
及 `IOUSBDeviceFamily`，没有 `com.apple.driver.AppleUSBXDCI`。0379 的 DWC3 已有唯一控制方，不能同时启动另一套栈。
0379 的 mux 发布路径没有设置该线缆属性。手机实际启动表同时配置 `RunAtLoad`，设备日志确认进程运行过。
线缆事件是否被消费可单独验证，当前证据不足以归因为缺少启动事件。

## 在本机上核对了什么

- Recovery 下按实机 HX 卷的当前目录与文件区段只读提取，原始文件和私密信息不入库。
  手机的 `/usr/libexec/lockdownd` 与 16.7.16 / 20H392 原版逐字节相同，1205152 B，
  SHA-256 `989b1dd4859125dc126eaab65e5281fd2e75b32b33e1e6c36c8ab453e2b31519`。
- 手机实际 `/System/Library/xpc/launchd.plist` 的 `com.apple.mobile.lockdown` 与同版原件相比，
  只有 `_PanicOnCrash` 键改名为 `_PanicOnCrasX`。IPv4 和 IPv6 都声明 62078，USB 事件与原件相同。
  `launchd` 能预先持有监听套接字，所以端口连接成功和服务调用 `accept` 要分别验证。
- 当前 `/private/var/logs/lockdownd.log` 为 186640 B，按行首的时间、PID 和 `main: Starting Up` 分段。
  187 段均报告 20H392，最后一行均为 `_load_product_type: using Raptor Certs`。末两段 PID 为 26 和 75，
  与 L、M 的进程快照顺序一致。服务日志缺少 `marbletime`，早期时间戳也未校时，不能把 187 段算作 M 内重启次数。
- 旧的 `.1` 里有两段在硬件查询报错后继续报告证书提取失败，随后进入启动会话初始化。
  旧记录只证明进程有过后续进展，不能证明当时 USB 查询成功。实际 `lockdownd` 进程存在也不足以证明已就绪。
- 对照匹配的 20H392 主程序，`main` 先调用 `lockstart_local`，其中记录机型、更新 `UseRaptorCerts`、
  初始化 CESM 并尝试读取证书。正常返回并完成后续启动步骤后才调用 `remote_worker`，设置 IPv4、IPv6 的
  读事件源，再进入 USB 通知注册。当前日志末行在这个顺序的前段。日志没有定位到某条指令。

## 0381 前的验证计划

保持 0379 的 USB 转发、用户态、身份和配对配置。检查 [进程采样器](../../xnu/patches/0054-marble-process-sampler.patch)
能否将 `lockdownd` 主程序加载地址、线程和栈完整送入 ring。实机构建树首采样在约 90 秒，间隔 120 秒。
M 实际参数 586 B，直接替换为 `marblesample=lockdownd` 将达到 594 B，超过 590 B。
仅从构建参数中删除 `marblebatt=0` 会恢复打包脚本的 `marblebatt=1`。0380 通过 [m1 配置](boot-profile-m1.md)
统一处理八项，N 候选已打包并校验为 494 B，仍需验证日志路径和冻结实机判据。

1. 同一身份至少两次有效线程样本，按主程序加载地址还原调用链。若一致停在服务启动期，再细分数据更新、
   硬件初始化及其他等待。未打印、地址不明或栈被截断时保持未决。
2. 若已进入事件循环，转查 `accept`、实际读取和响应入队。优先取各阶段计数，不记录请求正文。
3. QueryType 和三个公开版本字段都成功后，再分别核对当前连接通知、使用者看到的信任提示和 Finder 识别。
   不自动配对，不改信任数据。若后续明确出现 `UserDeniedPairing`，再单独核对上游文档记录的文件系统差异。
