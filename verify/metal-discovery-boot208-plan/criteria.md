# 判据表：Metal 发现链是否真的到达我们的服务——第 208 次开机

开机前冻结。#207 已回到 boot200 水平（`published chip=7030002` + `native Metal
initialization result=0`）且插件已落盘（`plugin staged bytes=102624/746`）。
本轮只加**观测**，不加行为：`0345` 让 accelerator 记录谁读了 `MetalPluginName`/
`IOClass`、以及谁来 `open`（带进程名）。

## 参数

- 内核：0340(落盘) + 0341(boot200 钩子) + 0342(trace 软) + 0343(拷贝探针) + 0344(PRNG 幂等) + 0345(发现探针)
- `marblegpu=2 marblegpudelay=2000`，插件 102,624 B 已在 fwblob
- 预算：**208/300**

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | 回到 boot200 | `Adreno 725 Metal accelerator published chip=7030002`；`native Metal initialization result=0` |
| B | **发现链到达** | 出现 `MarbleGPU: <进程> read MetalPluginName - Metal discovery is here` |
| C | **有人 open** | `MarbleGPU: NativeAdrenoAccelerator user client requested by <进程>` |
| D | kext 校验 | 有 `MARBLE KEXT: OK ... validate passed`；无 `start pointer is outside` |

## 判定

- **B 出现、C 不出现** → Metal 读到了插件名但没打开：问题在 bundle 加载
  （路径/Info.plist/principal class）或 `initWithAcceleratorPort:` 没被调用。
  下一轮：在插件里写 `os_log` 之外再加一条**文件**副作用（`/var/mobile/.marble-metal-loaded`），
  以便不依赖日志系统确认 bundle 被加载。
- **B 不出现** → Metal 根本没匹配到 `IOAcceleratorES`：问题在服务注册（IOClass 属性）
  或 Metal 的匹配键（可能要求 `IOAccelerator` 或 `IOGPU`）。下一轮先在 accelerator
  的 `start()` 里打印自己的 registry 名与 IOClass，再考虑加第二个同服务的 IOClass。
- **C 出现** → 发现链打通，进入 ②：按 `OriginalAcceleratorABI.h` 实现 user client selectors。
- **A 不过** → 回归，先比对与 #207 的差异。

## 非判据

- `MARBLE PRELINK: DIAG ...`（硬编码偏移的旧探针，值无意义）、`sync timeout`、
  `Failed to free prelink info.`。
