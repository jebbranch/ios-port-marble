# 编译树布局

两条线，一条只管"能玩"，一条只管"试错"。树放在数据盘，仓库只放补丁与产物索引。

## 目录

```
/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/
├── trees/
│   ├── dev/                 唯一权威开发树（原 dxb-build-10），可增量 make install
│   │   ├── dxb/xnu/         源码（tag xnu-8796.141.3 + 统一补丁 + 直改）
│   │   ├── dxb/build/       目标文件
│   │   ├── dxb/fakeroot/    安装产物（在这里取 kernel.development.marble）
│   │   └── dxb/patches/     DXB 自己的补丁（不是本项目的编号补丁）
│   ├── release/             可启动产物 + 配方，不含源码
│   │   ├── patch/           marble-unified-YYYYMMDD.patch
│   │   ├── kernel/          kernel.all3
│   │   ├── prelink/         prelink.bin / .rel / .plist（必须与 kernel 同源）
│   │   ├── images/          shim-*.img
│   │   └── SHA256SUMS
│   └── toolchain-llvm19/    Clang 19.1.7 预编译包（Wi-Fi 流水线要求）
├── kdk-13.5/                KDK_13.5_22G74.kdk（编内核必需）
└── wifi-bundle/             ath11k 的 .o 集合（bundle staging 用）
```

## 两条线怎么用

### dev（试错、打日志、加功能）

```bash
D=/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/trees/dev
cd $D/dxb/xnu
make install -j8 VERBOSE=YES MARBLE_WIFI_EMBEDDED=1 \
  SDKROOT=macosx TARGET_CONFIGS="DEVELOPMENT ARM64 MARBLE" \
  SRCROOT="$PWD" OBJROOT=$D/dxb/build/xnu.obj SYMROOT=$D/dxb/build/xnu.sym \
  DSTROOT=$D/dxb/fakeroot FAKEROOT_DIR=$D/dxb/fakeroot \
  KDKROOT=/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/kdk-13.5/KDK_13.5_22G74.kdk \
  KERNEL_BUILDS_IN_PARALLEL=1
```

产物：`$D/dxb/build/xnu.obj/DEVELOPMENT_ARM64_MARBLE/kernel.development.marble`

- `MARBLE_WIFI_EMBEDDED=1` 必须给，否则 `makedefs/MakeInc.def` 不会链接 `marble_wifi_bundle.o`，Wi-Fi 运行时符号会消失。
- 结尾的 `config_all` 报错（`wild:` 符号通配符）不影响已链接好的内核；用 `make -k` 可以越过它。

### release（只取产物，不编译）

1. 从 `trees/release/kernel/` 取内核；
2. **prelink 必须按这颗内核重算**（`tools/prelink_build.py`），不能复用别的内核的 prelink，否则卡 shim 或 panic；
3. 打包：
   ```bash
   KERNEL=<kernel> CPUS=8 KEEPALIVE=1 \
   D22AP_ADT=<d22ap.adt> bash scripts/mkimage.sh \
     marbleprelink=1 marblegpu=0 marble-audio=3 \
     marblewifi=3 marblewififw=3 marblewifimhi=30 marblewifidrv=4 \
     marblewifinet=1 marblewifireside=3600 marbletime=<epoch+28800>
   ```

## 当前两条线的产物

| 线 | 镜像 | 组合 | 状态 |
|---|---|---|---|
| release | `images/shim-stable-audio.img` | 音频 + 触摸 + CPU 渲染 | 稳定可玩，无 Wi-Fi |
| dev | `images/shim-all3-wifi.img` | 音频 + 触摸 + Wi-Fi + CPU 渲染 | 能力全通，但长跑渐进变卡 |

## 不要再做的事

- 不要把别的内核的 prelink 拿来配新内核。
- 不要在没跑 `MARBLE_WIFI_EMBEDDED=1` 的情况下只 `make install`，那会静默丢掉 Wi-Fi 运行时。
- 不要用 `adb devices` 判断 iOS 是否在运行：iOS 下 USB 完全不枚举，只有回到 TWRP 才有 adb。
