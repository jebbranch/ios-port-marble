# AGX ABI 逆向：目前能拿到什么、卡在哪

## 已经打通的（可复用）

1. **设备根文件系统可直接读**：iOS 根是 userdata 上的 HFSX 卷
   （`ufsroot_lba=0x3603600` × 4096 = 卷起点），catalog 在块 183682（128 MB）。
   流程：
   - `adb reboot recovery`（TWRP 里 adbd 是 root）；
   - `work/iphone-x-recon/hfs/hfsread.py` 按需 `adb dd` 读块；
   - 把 catalog 一次拉成稀疏卷文件后，`ls/stat/cat` 全本地，秒级。
2. **`/System/Library/Extensions/AGXMetalA11.bundle` 确实存在**（cnid 147565），
   主可执行文件是 `ds.g10p`（1,156,640 B，块 520649 起 283 块）。
3. **dyld 共享缓存可解析**：cryptex 里 `System/Library/Caches/com.apple.dyld/`，
   `dyld20h392/dsc.py` 能列出镜像与本地符号，`cd.py` 能按 VA 读/反汇编。

## 卡住的两点

1. **`ds.g10p` 的头部是 `LPPM`**，不是 Mach-O——A11 的 Metal 驱动是可执行体但被
   封成了 Apple 私有容器（未解），不能直接反汇编。
2. **`IOAcceleratorES` 不在 IOKit 的本地符号表里**（`symbols_for_image` 只返回 53 条，
   没有 accelerator 相关的），说明客户端类在缓存里但没有导出名可供定位。

## 结论 / 下一步

精确的 selector 表与结构布局，需要先把 dyld 缓存里的 IOKit 镜像**导出成独立 Mach-O**
（实现 segment→fileoff 映射），再反汇编；或者换一条更省事的路：
**运行时 dump 结构体内容**（`sel=33` 的输入是否含 magic/字段、536 B 结构里哪些字段非零），
从真实数据反推布局。

当前阶段②的实现（`0354`–`0358`）停在"全接受"，位置与尺寸已知，语义未知。
