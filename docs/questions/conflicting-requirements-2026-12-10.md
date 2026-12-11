# 项目里互相打架的要求（2026-12-10）

按"哪两个要求冲突 / 冲突在哪 / 现在怎么绕"来列。这些不是 bug，是设计上的二选一，
但目前大多没有显式记录，所以在不同轮次里反复踩到。

## 1. WiFi 的隔离闸门 vs 触摸/音频

- **闸门**：`marble_wifi.c`（补丁 0303 加的 `sw_wifi_isolated()`）要求
  `sweettouch / marble_touch / sweetadsp / sweetglink / sweetgpu` **全部为 0**，
  否则 WiFi 主路径直接返回。
- **冲突**：要触摸（`marble_touch=1`）、要出声（`marbleadsp=1 marbleglink=1`），
  就不可能满足闸门；反过来满足闸门就等于纯 WiFi 机，摸不了也没声。
- **来历**：调试期由外部建议加入的安全检查，**操作者确认不需要**。
- **绕法（本轮采用）**：闸门只按 `sweet*` 名字查参数，而触摸实际走 MarbleHID、
  音频走 `marbleadsp/marbleglink`，所以把 `sweet*` 全填 0 能骗过闸门、功能照开。
  但这样参数多 6 个（约 85 字节），挤占 607 字节的 boot-args。
- **正解**：删掉闸门（本轮正在重编的内核就是这么做的）。

## 2. prelink 必须与内核同源

- `marbleprelink=1` 要求 `out/prelink/prelink.bin` 由**当前这颗内核**重算。
- **冲突**：任何内核改动（音频、GPU、WiFi）都要重算 48 MB prelink；
  一旦拿错（比如 WiFi 内核配了 GPU 内核的 prelink），表现是卡 shim 或直接 panic。
- **本轮踩点**：第一次 WiFi 尝试就配错了 prelink。

## 3. 音频 payload 与内核版本绑定

- `marble-audio=3` 会把 12-09 的 HAL 塞进 MARBLEFW1。
- **冲突**：12-06 及更早的内核不认识这个条目，开机停在 `XNU jumping` 后没动静
  （本轮 wifi3 就是这样）。
- **含义**：音频 HAL 和内核是一对，不能跨版本混搭。

## 4. boot-args 只有 607 字节

- 每一项功能都靠启动参数开关，参数越加越多。
- **冲突**：WiFi 隔离那 6 个参数就占 85 字节；再叠音频/GPU/调试项就逼近上限，
  超了会被截断，表现为"某个功能莫名不生效"。
- **本轮实测**：WiFi 版 513 字节（安全），但这是删了 `marblemfc/marbletdm` 等旧项之后的结果。

## 5. CI 构建 vs 本地直接改树

- CI 只按 `xnu/patches/` 编号补丁构建。
- **冲突**：12-09 的音频、12-10 的 GPU 诊断都是**直接改树**，没有对应补丁。
  于是本地能编出"有声有诊断"的内核，CI 编不出来；CI 编出来的 WiFi 内核又不含这些改动。
- **现状**：本轮 WiFi 内核 = CI 那套补丁 + 我手改的闸门，音频是 12-02 的老实现。

## 6. KEEPALIVE vs 日志采集

- `KEEPALIVE=1` 去掉 `marblereboot=1`：设备停在 iOS 可以玩。
- **冲突**：iOS 下 USB 不枚举，`adb`（其实是 TWRP）读不到 ring；
  只有复位后（默认 `marblereboot=1`）才能拉日志。
- **含义**：能玩的时候看不见日志，能看日志的时候不能玩。二者只能选一个。

## 7. GPU 开启 vs 稳定性

- GPU 一开，backboardd 周期性撞 SMMU fault（未修），会周期性复位/黑屏。
- **冲突**：要稳定用（音频、UI）就得 `marblegpu=0`；要看 GPU 就得接受周期性故障。
- **现状**：可玩镜像一律 `marblegpu=0`。

## 8. 工具链体积 vs 项目盘容量

- WiFi 流水线要求 Clang 19；brew 没有预编译包就会**源码编译 LLVM**（约 6–7 GB、1 小时+）。
- **冲突**：项目盘一度只剩 5.5 GB（99% 满）。
- **本轮解决**：改用 LLVM 官方预编译包（1.4 GB，13 分钟下载），并清出约 10.5 GB。

## 9. 真时区 vs 无法进 iOS

- 设备时钟靠 `marbletime=` 设定；真正的 `Asia/Taipei` 要写 `/var/db/timezone/localtime`。
- **冲突**：`adb` 只能到 TWRP，进不了 iOS 根；要写 HFS 根只能靠内核启动时的安装器
  （音频 HAL 就是这么写进去的），但那条路径目前只服务于音频 bundle。

## 10. 音频时钟票 vs 休眠

- 息屏后 HAL 停流，`stopOutput()` 会 `AR_OP_PRM_RELEASE` 释放时钟票；
  醒来再 `PRM_REQUEST` 失败（`stage=-13`），之后一直没声。
- **本轮改动（未验证完）**：停止时不再释放时钟票，代价是待机功耗略高。
  这是"能恢复出声"与"省电"之间的小冲突。

## 建议

前 4 条都是可以一次性消除的工程债：
- 删掉 WiFi 隔离闸门（正在做）
- 把 prelink 重算做成 `mkimage.sh` 的自动步骤（按 KERNEL 哈希做目录名）
- 音频 payload 加版本标记，内核不匹配时明确报错而不是卡死
- boot-args 超 607 时在打包阶段就报错（现在静默截断）
