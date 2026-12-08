# 判据表：强制触发一次 Metal 发现——第 210 次开机

开机前冻结。变量：

1. `userland/metal/metalprobe.m`：先 `IOServiceGetMatchingService`（`IOAcceleratorES`
   与 `IOAccelerator` 各一次，并读 `MetalPluginName`），再 `MTLCreateSystemDefaultDevice()`。
2. `nw_station_shim.c`：在 wpa 监督循环**之前** fork/exec 一次探针（子进程失败不影响循环）。
3. `0347`：内核把探针写到 `/usr/libexec/marblemetalprobe`（0755）。

背景（#208/#209）：两种 IOClass 名字下都**没有进程读 `MetalPluginName`**，说明系统里
没有谁创建 `MTLDevice`（UI 走软件渲染），发现链从未被触发。

## 参数

- 镜像含 `metal.bin`(102,624)、`metal.plist`(746)、`metalprobe.bin`
- 内核：0340/0341/0342/0343/0344/0345/0346/0347
- `marblegpu=2 marblegpudelay=2000`（IOClass 用默认 `IOAcceleratorES`）
- 预算：**210/300**

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | shim 仍正常 | `MARBLE SHIM: supervisor uid=0 ...` 出现，wpa 仍被拉起 |
| B | 探针跑了 | console 出现 `marblemetalprobe: start`、两条 `match ... -> ...`、`MTLCreateSystemDefaultDevice -> ...` |
| C | **发现链到达** | 内核日志 `MarbleGPU: <进程> read MetalPluginName - Metal discovery is here` |
| D | 有人 open | `MarbleGPU: NativeAdrenoAccelerator user client requested by <进程>` |
| E | 落盘 | `MARBLE METAL: plugin staged binary=0 plist=0 probe=0 bytes=...` |

## 判定

- **B 有、C 无** → 探针能匹配到服务（B 里的 `match` 非 0），但 Metal 没来读：
  说明 iOS16 的 Metal 发现走的是别的入口（`IOGPUDeviceCreate` 那条，CoreAnimation 里
  出现 `IOAcceleratorES` 就是它的邻居）。下一步：改探针，直接用 `IOGPUDeviceCreate`
  或 `IOServiceGetMatchingService("IOGPU")` 试。
- **B 里 `match` 为 0** → 服务在注册表里根本不可见：问题在 publish 方式
  （`registerService` 未成功/挂在错误节点），而不是 Metal。
- **C 有、D 无** → 发现到了但没 open：bundle 加载或 `initWithAcceleratorPort:` 的问题。
- **A 不过（shim 崩了）** → 立刻回退 shim：
  `git show HEAD~1:vendor/foxlinne-wifi/Ath12kWifi/src/nw_station_shim_ios.bin > 该路径`。

## 非判据

- `MARBLE PRELINK: DIAG ...`、`sync timeout`、`Failed to free prelink info.`
- wpa 的 `en0: Failed to initialize driver interface`（历史已知，与本轮无关）。
