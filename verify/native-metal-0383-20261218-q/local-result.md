# 0383 Q 本地准备：观察 fairplayd.H2 的 FairPlayIOKit 匹配

2026-12-18。本轮只做同版二进制分析和本地打包；没有连接设备、读取设备状态或启动镜像。

## 本地分析

同版 `fairplayd.H2` 的入口路径会调用 `IOServiceMatching("com_apple_driver_FairPlayIOKit")`，
取得匹配项后再调用 `IOServiceOpen`。0382 P 使用的 20H392 预链接清单不含 `com.apple.driver.FairPlayIOKit`；
对照的 iPhone X 20H392 kernelcache 含该 kext，参考 I/O Registry 转储中也有一个
`registered, matched, active` 的同名服务。

离线 Unicorn 路径探索中，将 `IOIteratorNext` 合成为空结果时，模拟程序返回 `0`；合成非空结果后会继续到
`IOServiceOpen`。容器、bootstrap、IOMainPort 和 IOKit 返回值均为人工 stub，**这只是控制流线索，不是实机证据**。

用 0382 P 的内核尝试生成 `FairPlayIOKit` 单 kext 预链接时，现有工具拒绝继续：
`uncatchable=34`、`no symbol in our kernel=0`。这些值来自目标 kext 的 `__DATA_CONST,__const`，
目标落在内核符号地址附近但不是精确符号地址。未改重定位规则，也未尝试把该 kext 塞进镜像。

0382 P 内核已经带有按进程筛选的 IOKit 日志：`marbleiolog` 可记录
`IOServiceGetMatchingServices` 的匹配字典与命中数，并记录 `IOServiceOpen` 的服务类和返回值；
每次查询最多输出 180 字节分段，整轮最多 400 次。0383 Q 只通过
`marbleiolog=fairplayd.H2` 启用这项既有诊断。

## 候选镜像

| 项 | 本地结果 |
|---|---|
| 镜像 | `images/lockdown-iokit-0383-20261218-q.img` |
| SHA-256 / 大小 | `cca284ea677ae2b5ae26f33d0ceaf33ddc22fcdc3797f4d9ae8621376645383e` / `110125056` B |
| 启动身份 / 参数 | `marbletime=1797571862` / 512 B（预算 590 B） |
| 内核 | 与 0382 P 同一内核，SHA-256 `fecb03884a74502df281a7b0cf493df2f443558ed25646b62b4dd0000ec869b1` |
| 预链接 | 与 0382 P 相同，`prelink.bin/.rel/.plist` 三份哈希逐一匹配 |
| RAMDisk | 30 个文件，79,247,871 B；保留既有预链接和 ADSP，未带 GMU 固件或 Metal 插件 |
| GPU / Metal | `marblegpu=0 marblemetal=0` |
| IOKit / IPC 诊断 | `marbleiolog=fairplayd.H2`、`marblelddiag=1`；进程栈采样关闭 |

本地核验通过：0382 内核段逐段匹配；0382 的 LD1、SMP2、CFG1 与 framebuffer marker 数量符合已验证清单；
m1 profile、启动参数唯一性与 590 字节预算通过；RAMDisk 表和边界有效；三份预链接文件与 P 相同；
镜像内不含 GPU/Metal RAMDisk 文件。没有改 XNU 源码，因此没有新增 stub 编译项。

关键输入与检查：

- P 预链接索引：[prelink.plist](../../out/native-metal-0382-20261216-p/prelink/prelink.plist)，SHA-256
  `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`；未含
  `com.apple.driver.FairPlayIOKit`。
- 同版 kernelcache：[kernelcache-20H392.macho](../../../iphone-x-recon/artifacts/kernelcache-20H392.macho)。
- iPhone X 参考 I/O Registry：[ioservice.txt](../../../iphone-x-recon/dyld/ioservice.txt)；其中该服务为
  `registered, matched, active`。原始转储未复制进本仓库。
- Profile 检查：`python3 -I -B tools/test_marble_profile.py --source "$XNU_SOURCE" --image images/lockdown-iokit-0383-20261218-q.img`
- 镜像结构检查同时核对了 payload 的各内核段、RAMDisk 边界/文件表、预链接哈希及 GPU/Metal 负载缺席。

## 结论边界与下一步

当前最有力的候选原因是：H2 启动时找不到 `com_apple_driver_FairPlayIOKit`，因而在处理 1203 之前正常退出。
这尚未由 marble 实机确认；模拟器结果不能替代真实 IOKit 匹配记录。

下一步需要一次新的、单次 `fastboot boot` 来收集 0383 Q 日志。此镜像关闭 GPU/Metal，不更改配对、
证书、信任或服务行为。**尚未启动；执行前等操作者授权。**
