# 现状（2026-12-10）

三合一内核（Wi-Fi + 触摸 + 音频）第一次真正跑起来了，但**长时间运行会渐进变卡**，
问题未解决。以下按"已验证 / 已知问题 / 下一步"写。

## 已验证

| 能力 | 状态 | 证据 |
|---|---|---|
| Wi-Fi 扫描/关联/WPA2/DHCP/ARP | ✅ | `MARBLE WIFI NET: scan result ...`、`192.168.228.154`、`arp in op 2` |
| 触摸 | ✅ | `MARBLE HID: touch ... edge` |
| 音频（出声） | ⏸ 曾是 ✅（`MarbleAudio: output started`）；**2026-12-22 更正**：以 [`audio-closeout.md`](audio/audio-closeout.md) 为准，最近三轮有效听测均无声，`EOS_RENDERED` 从未到达 |
| Wi-Fi 与触摸/音频共存 | ✅ | 删掉隔离闸门（补丁 0366）后三者同时在线 |
| Wi-Fi 闲时不再刷事件 | ✅ | `event` 从 781 次降到 7 次（link 事件节流 + 不再逐条落盘） |
| 息屏后重新出声 | ⚠️ 部分 | PRM 时钟请求超时从 2 s 放宽到 6 s；`stage=-13` 从 5 次降到 1 次，仍会偶发 |

## 已知问题

1. **渐进变卡直至卡死**（最重要）
   - 现象：画面交换从 54/100 tick 掉到 10 再到 0；音频在 tick≈200 后完全停止；最后整机不响应。
   - 已排除：马达故障（那 48 次 fault 是操作者反复按电源键产生的震动反馈）、内存压力、日志同步超时。
   - 未排除：热降频（此前实测"发热量惊人"，日志没有温度采样）、音频线程吃 CPU、网络栈堆积（有 5 次 `tx frame dropped (queue full)`）。
   - 判据：需要对照开机——`cpus=4`（不关 Wi-Fi）或 `marblewifi=0`（8 核）各跑一次。

2. **GPU 周期性 SMMU fault** 仍未修，因此可玩镜像一律 `marblegpu=0`。

3. **真时区**：时钟靠 `marbletime=` 偏移，iOS 根写入路径尚未打通。

## 两条线

- **release 线**：`trees/release/` 只放可启动产物与配方。当前稳定可玩镜像是
  `trees/release/images/shim-stable-audio.img`（音频 + 触摸 + CPU 渲染，无 Wi-Fi）。
  三合一镜像 `trees/release/images/shim-all3-wifi.img` 现在属于 **dev**，因为 1 号问题未解决。
- **dev 线**：`trees/dev`（原 `dxb-build-10`），唯一权威编译树，可增量 `make install`。
  改动先进这里，稳定后再导出成 `xnu/unified/marble-unified-*.patch`。

## 下一步

1. 做 1 号问题的对照开机，确定是热还是驱动。
2. 若确认热：把 Wi-Fi 扫描与轮询进一步压到"只在设置页打开时活动"。
3. 稳定后把三合一镜像提升为 release。
