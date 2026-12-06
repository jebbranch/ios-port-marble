# 判据表：kmod_info 副本——第 156 次开机

开机前冻结（操作者已就寝，此表先写好，醒来一句话即可开机）。

唯一变量：`prelink_build.py` 给 **13 个真 kext 各复制一份 `kmod_info` 到 blob 的空洞里**，
并把 plist 的 `_PrelinkKmodInfo` 指向副本。内核与 #155 完全相同
（`0320` RWX + `0321` shim + `0324` 放行 W^X）。

## 为什么

#155 的失败：

```
Kext com.apple.iokit.IOReportFamily module start pointer is outside of kext range
  (start 0xfffffe0004823954 - kext starts at 0xfffffe0004006c40)
...
panic: Kernel instruction fetch abort at pc 0x0000000000000000
```

离线核对发现：Apple 把**多个 kext 的 `__DATA` 压在同一片页上**，
`IOReportFamily` 的 `_PrelinkKmodInfo`（`0x7a093c0`）正是它自己 `__DATA`
的第一件事物，而 `0x7a093c0` 同时落在别的 kext 段的数值范围内。
只要段拷贝有先后，这块字节就可能被后来者覆盖——于是 OSKext 读到的
`kmod_info` 属于别人（实测它的 `name` 是 `com.apple.iokit.IOReporting`）。

与其去猜哪些结构"安全"，不如每颗 kext 都拿一份**私有副本**：
放到 blob 里已放置段之间的第一个空洞，字段按 delta 修正
（`next/address/start/stop` 四个地址字段）。

## 离线自检（已通过）

13 份副本全部满足：

| kext | kmod@ | address 与 plist load 一致 | start 在 blob 内 |
|---|---|---|---|
| IOSlowAdaptiveClockingFamily | 0x4016a80 | ✅ | ✅ |
| IOStorageFamily | 0x4016b50 | ✅ | ✅ |
| IOReportFamily | 0x40169b0 | ✅ | ✅ |
| AppleARMPlatform | 0x40164d0 | ✅ | ✅ |
| CoreAnalyticsFamily | 0x4016740 | ✅ | ✅ |
| ApplePMGR | 0x4016670 | ✅ | ✅ |
| corecrypto | 0x4016cf0 | ✅ | ✅ |
| IOCryptoAcceleratorFamily | 0x4016810 | ✅ | ✅ |
| CoreTrust | 0x4016dc0 | ✅ | ✅ |
| AppleImage4 | 0x4016e90 | ✅ | ✅ |
| AppleMobileFileIntegrity | 0x40165a0 | ✅ | ✅ |
| IOSurface | 0x4016c20 | ✅ | ✅ |
| IOGPUFamily | 0x40168e0 | ✅ | ✅ |

- 镜像：`marbletime=1796579466`；plist 2,116,394 B / 20 条；rel 27,395 条

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | prelink 一遍 | `27395 pointers rewritten`（若出现 54790 说明第二次 setup 又跑了，属已知噪声） |
| B | plist + kpi | `plist 2116394 bytes ... served`；无 `library kext ... not found` |
| C | **IOReportFamily 通过 start 检查** | 不再出现 `module start pointer is outside of kext range` |
| D | 无 NULL 跳转 | 不再出现 `instruction fetch abort at pc 0x0000000000000000` |
| E | 走到哪 | 记录新出现的错误原文；判断 IOGPUFamily 是否进入 load |

## 判定

- **C、D 过** → kmod_info 归属问题解决，看 D 之后的第一个新错误。
- **C 仍在，但 `kext starts at` 变成 `0x4016xxx`** → 副本被用上了，但 `start` 仍不在
  段范围内：下一步要用探针把该 kext 头部段表打印出来（段命令是否被平移）。
- **C 仍在且地址不变（0x4006c40）** → 副本没生效：检查 plist 里 `_PrelinkKmodInfo`
  是否指向 `0xfffffe0004016xxx`。

## 非判据

- `MARBLE LOG: sync timeout`；`ml_static_mfree` 探针（不应出现）。
- `54790` 的重复计数：`0320` 的 bsd_init 调用与 shim 各跑一次，值相同、幂等，已知。
