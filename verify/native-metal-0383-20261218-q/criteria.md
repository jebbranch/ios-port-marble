# 0383 Q 冻结判据：FairPlayIOKit 匹配结果

2026-12-18 冻结。本文件先于任何设备启动提交。此轮只诊断，不更改配对、证书、信任决定或服务返回值。

## 候选与唯一诊断变量

- 镜像：`images/lockdown-iokit-0383-20261218-q.img`
- SHA-256：`cca284ea677ae2b5ae26f33d0ceaf33ddc22fcdc3797f4d9ae8621376645383e`
- `marbletime=1797571862`，boot-args 512 字节，低于 590 字节上限。
- 沿用已验证的 0382 P 内核和预链接；不加任何 kext。
- 唯一新增诊断目标：`marbleiolog=fairplayd.H2`。保留 `marblelddiag=1` 作为 1203、1303 与进程生命周期的对照。
- `marblesample=-`，避免为已知的 lockdownd 等待栈增加无关采样。
- `marblegpu=0 marblemetal=0`；RAMDisk 不含 GMU 固件或 Metal 插件。

## 一次启动后的判读

先核对新 ring 的 `marbletime` 必须为 `1797571862`，并确认 ring 窗口完整。LD1 必须有 arm、lockdownd 与
`fairplayd.H2` actor；如有 limit、drop、截断或混轮次，本轮不作否定性结论。

| 观察 | 判读 |
|---|---|
| `IOK fairplayd.H2: matching` 字典包含 `IOProviderClass=com_apple_driver_FairPlayIOKit`，结果 `0 found`；同一窗口 H2 随后 `exit(0)`，1203/1303 计数仍为 0 | 支持“FairPlayIOKit 匹配项缺失导致 H2 在处理请求前退出”。仍不代表 FairPlay 业务请求成功。 |
| 同一匹配结果为一个或多个，且随后有 `IOK fairplayd.H2: open ... -> <非零>` | 匹配已发生；按记录的 IOKit 返回值定位 open 拒绝，不再归因于“服务不存在”。 |
| 匹配成功、open 返回 0，但 H2 仍在 1203 前退出 | 服务打开已过；继续本地追其后续初始化路径。 |
| H2 actor 存在但没有对应 IOK 记录，或日志触限/不完整 | 证据不足；不把缺行当作零匹配。 |

若 0 匹配得到实机确认，下一步仍不能直接加入 Apple kext：0382 内核下单独构建该 kext 的预链接当前因 34 个未能安全重定位的值而被工具拒绝。须先另行分析重定位，不能绕过拒绝门。

## 执行边界

需要操作者明确授权后才执行一次 `fastboot boot`，不刷写。保持 USB 连接，启动后等待约 60–90 秒让 H2 至少运行数轮，再手动回 Recovery 并报告屏幕现象。若卡住或 panic，按守则手动回 Recovery。

当前尚未启动。
