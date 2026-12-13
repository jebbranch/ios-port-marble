# 0369 首次启动在早期 launchd 中止

按 `5dc4207` 冻结的 [判据](criteria.md) 启动一次，未重试。镜像 SHA-256 为
`e735baa83e60d3164146ac3fd8340c3e681a2438172b4537037f7501cf35c249`。
本地 `logs/raw/ring-audio2-notify-0369-20261213.bin` 的 `SWEETLOG` v1 头给出
`size=4194304 total=45430 seq=2`。从偏移 4096 开始的 45430 字节与解码文本逐字节一致，
SHA-256 为 `8d3c5f96ef705fba6a30e5499834a35ba3017a720ffe1604b4190d35b98b9a4d`。
第 430 行的 `marbletime=1797142739` 与镜像相符。计数器每次启动会重新计数，本轮小于
前一轮。原判据中的跨启动计数增长条件未通过。窗口之外的残留数据不参与判断。

| 检查 | 结果 |
|---|---|
| Speaker 发布 | 第 112–114 行，已注册 |
| 隔离 | 第 238、247、430 行，I2C、GPU 关闭，参数含 `marbleglink=0 marbleamp=0 marblemetal=0 marbleaudioinstall=0` |
| 启动依赖 | 第 251 行，内置 WPA 写入 50,904 B shim，未执行 Metal 覆盖 |
| launchd | 第 624 行止于 `init_featureflags`，用户拍摄的 panic 屏显示 `boot task is not a platform binary`，指向 `launchd_cache_loader`。ring 未保存这条 panic 文本 |
| mediaserverd、通知、VM、PCM | 全部未到达，无法评价 0369 对映射的影响 |
| 预定复位 | 未见 `PSCI SYSTEM_RESET`。返回 Recovery 后的只读检查见 [postflight.json](postflight.json) |

上轮 Recovery 只读核对发现，启动文件前 50,904 字节与内置无签名 shim 相同，
`/usr/libexec/launchd_cache_loader.real` 与原版 20H392 文件相同。此次复核本地只读系统卷的
build、签名和 SHA-256，原件 72,336 B，`codesign --verify` 通过，摘要为
`e1f0b581b73222465a36778af0c3260d7f52ab0e24c374b9111c599830b1e00f`。
再次启动前仍须对设备上的备份重新取证。

`bsd_init.c` 中 `marble_patch_ios_cache()` 先于 Metal 和音频安装器执行。即使 RAMDisk
没有 Wi-Fi 文件，编进内核的 `marble_wpa_install()` 默认也会安装 shim。下一个独立实验
只增加 `sweetwpa=0`，使其执行已有的 `marble_wpa_restore()`。该路径会写回 iOS HFSX
上的 loader，必须在本轮日志和启动后文件中分别检验结果。原候选不得重复使用。
