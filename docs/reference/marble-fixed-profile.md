# Marble 编译期固定启动 profile

自 `0398` 起，下面这些 marble 专用启动值由 XNU 编译期 profile 提供，正常
镜像的 boot-args 不再携带它们。`cpus=8` 是单独的内核常量，不属于可切换
profile；本项目只支持八核配置。修改数值需改 profile/内核常量、重编内核，
再重新打包并做完整静态验证。

| 项目 | 编译期固定值 |
|---|---|
| CPU | `cpus=8`，内核常量；`cpumask` 在 marble 上忽略，避免与固定八核冲突 |
| 串口 / GIC / watchdog | `serial=3`, `gicrstride=0x40000`, `wdt=-1` |
| root 设备 | `rd=ufsroot0`, `ufsroot=userdata` |
| root 范围 | `ufsroot_lba=0x3603600`, `ufsroot_blocks=5243387` |
| 写权限 | `ufsrw=1`, `rootrw=1` |
| 安装 / Wi-Fi 诊断 | `marbleaudioinstall=1`, `marblewififw=3`, `marblewifimhi=30`, `marblewifidrv=4` |

C 侧的唯一值定义在
[`marble_fixed_profile.h`](../../xnu/patches/0398-marble-compile-time-fixed-profile.patch)；
`PE_parse_boot_argn()` 对上述 key 先解析编译期值，不读取 cmdline 中可能存在
的冲突覆盖。镜像脚本会把与 profile 相同的旧参数静默从 cmdline 去掉；不同值
则拒绝打包并提示重编，不能用旧参数伪装成运行时 override。

开机 ring 会记录唯一 `MARBLE FIXED1` profile witness。静态镜像 checker 和 XNU
构建 marker gate 都要求它存在。M1 的其他运行时板级默认（例如 touch、
GLINK/I2C、battery、WPA）仍由 `marblecfg=m1` 处理；这次固定 profile 不改变
这些开关的语义。

**存储安全提示：**固定 root 范围和 `ufsrw/rootrw=1` 不消除 userdata 尾部
HFSX 与 Android f2fs 的覆盖风险。每次启动仍须先检查 userdata 几何、HFSX
卷头/free blocks 与 ring；不要为了省 boot-args 跳过 Recovery 前检。

当前只实现 `MARBLE_FIXED_PROFILE=1`（`m1-fixed`）；其它编号明确编译失败，
不是已经存在的多档配置。新增档位须实现相应定义并同步 witness/打包器。

0394 原 boot line 为 588 字节。读取其保存的 `static-preflight.json`，仅剥离
这 14 个固定 key、保持其余 token 完全不变，结果为 386 字节，净缩短
202 字节。此前 401 字节的预览额外加入了 15 字节的 `marblereboot=1`，
不能作为纯压缩的对比。这里是主机侧等价转换，不是已生成的 0398 镜像；
逐次构建的 `marbletime` 仍单独生成，不固定进 profile。
