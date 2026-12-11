# GPU 内核里程碑与迁移评估 — 交接（2026-12-06）

给 WorkBuddy 的完整交接。所有结论都有实机日志/CI 证据，路径在文末。

## 1. 已达成的里程碑

设备：Redmi Note 12 Turbo（marble，SM7475 / Adreno 725），RAM-only `fastboot boot`。
XNU 8796 + iOS 16.7.16 (20H392) 用户态，内核为 **arm64、macOS-target**（现状）。

GPU 内核路径（`marblegpu=2`，50/51 之后需要 Apple kext）：

| 阶段 | 证据 |
|---|---|
| CX / GMU / HFI / 投票 | checkpoint 10–25 全 0 |
| GX 上电 | `HFI command=30 status=0`、`GX RBBM status=1 secure=1`、`GMU initialization result=0` |
| GPU Context/SMMU | checkpoint 31–37 全 0，`status=0 step=7 routes=4 output_bits=36` |
| 寄存器编程 | 41/42、70–77、43/78/79、44 全 0 |
| CP init | `CP init=0 fence=1 seen=1 RBBM=1 fault=0` |
| CP 实际执行 | `CP write=0 fence=2 seen=2 scratch=a7257475` |
| ZAP | `ZAP PAS command=1/2/5 status=0` |
| Secure exit | `secure mode exit status=0 fence=3` |
| CPU↔GPU 一致性 | `dirty=64/64 read=1024/0 write=1024/1024 status=0` |
| Publish 服务 | 走到 `IOGPUFamily` 加载前 |
| SPI 中断 | `SPI 332 attached edge=0 slot=0`，checkpoint 51=0 |
| 边界 | `OSKextLoadKextWithIdentifier("com.apple.iokit.IOGPUFamily")` → `0xdc008011`（无 kext summary） |

预算：**132/300** 次启动（Wi-Fi + GPU 共用；CI 轮次不计）。

## 2. 代码位置与构建

- 分支：`audio/0290-ampguard`，最新 GPU 提交 `2dd8825`（#369）。
- 全部 GPU 内核代码在 **`xnu/patches/0312-marble-gpu-gmu-start.patch`**（唯一真源）。
  - `iokit/Kernel/arm/MarbleGpu/MarbleGmu.cpp`：我们自己的 GMU-first 实现 + 早期预分配。
  - `MarbleGpu.cpp` / `MarbleGpu.cpp`：boot hook、worker、checkpoint。
  - `MarbleAdreno.cpp`：CP 前端（取自参考项目，前线固化）。
  - `Adreno740/**`：参考项目的完整 CP 栈（ios18/stack 变体）。
  - `ArmSpi.cpp`：**我们新写**的 GICv3 SPI attach（利用 marble `sleh_irq` 的单 handler 路径）。
  - `stub_adreno.cpp`：GOP handoff、pmap audit、boot log、accelerator、root log 的 inert stub。
  - `MarbleZap.cpp`：ZAP PAS 加载器，固件从 RAMDisk 取。
- 构建/镜像：CI workflow `xnu`（workflow id 391630205），手动 dispatch `ref=audio/0290-ampguard`。
  `scripts/fetch_wifi_kernel.sh <run-id>` → `scripts/mkimage.sh`（wifi 内核 + RAMDisk）。
- 实机启动命令模板（本次使用）：

```
KEEPALIVE=1 D22AP_ADT=.../d22ap.adt ADSP_FW_DIR=.../adsp-fw \
KERNEL=out/kernel.wifi.adsp CPUS=8 bash scripts/mkimage.sh \
  marblewifi=3 marblewifitouch=1 marblewifinet=1 marblewifireside=0 \
  marblewifimhi=30 marblewifidrv=6 marblehap=0 \
  marblegpu=2 marblegpudelay=20000 marble-adreno=1 \
  marbleadsp=1 marbleadspdelay=3000 marblebatt=1 marbleglink=1 \
  marble_touch=1 marbletouch=0
fastboot boot images/shim-iosroot-adsp.img
```

- 固件（本地，不进仓库）：`~/Desktop/marble-ios/work/gpu-fw/`
  - `gmu_gen70000.bin`（GMU）
  - `a730_sqe.fw`（SQE）
  - `a730_zap.mbn`（本地由 `a730_zap.mdt + b01 + b02` 重建，12088B：
    header 0x94 @0、b01@0x1000、b02@0x2000；sha `d3f27310…`；
    ZAP SCM 1/2/5 已实机通过，说明布局被接受）
- `scripts/mkfwblob.py --gpu-extra` 和 `mkimage.sh` 会自动把上述文件打进 MARBLEFW1 RAMDisk。

## 3. 本轮定位/修复的关键问题

1. **70 s 延迟后 16 MB 连续分配落在高位页不可回读** → boot hook 早期预分配 GMU 缓冲，
   板级电源就绪后再启动（`MarbleGpu.cpp` + `MarbleGmu::preallocate`）。
2. **ADSP 60 s 固定等待** → 加 `marbleadspdelay` boot arg（patch 0313），实验用 3 s。
3. **16K VM 页 vs 4K MMU granule**：
   - 本 port 在 >1 GiB 内存时 `PAGE_SHIFT_CONST=14`（16K VM 页），而 TCR.TG0=2/TG1=1（16K granule）。
   - `NativeAdrenoQueryCpu4K` 硬性要求 4K → Allocate 返回 `kIOReturnUnsupported`。
     已放宽为接受 4096/16384 VM 页，并打印拒绝原因。
4. **pmap panic**：`dramPage/dramWord` 用 `ml_io_map_unmappable(...,0x1000)` /
   `ml_io_unmap(...,0x1000)`，在 16K 页内核触发
   `pmap_remove_options()` MACH_ASSERT（end 不对齐 16K leaf）。已改为按 `PAGE_SIZE`
   对齐映射（探测块映射两页），panic 消失。
5. **armcpu_spi_attach stub**：返回 unsupported。已用 `ArmSpi.cpp` 实现 GICD 编程 +
   per-CPU router；`SPI 332` 实机 attach 成功。

## 4. 本地验证工作流（重要，避免反复烧 CI）

目录：**`~/Desktop/marble-ios/work/gpu-stage/`**（持久，重启不丢；见其中 README）

- `tree/`：从 0312 patch 展开的 staging 源树。改代码改这里。
- `tools/regen_full_0312.py`：重新生成 0312 patch。
  **注意**：`files.arm64` / `Makefile.arm64` 的基线是 post-0311（`tools/base-iokit_conf_*`），
  不是上游原始文件。
- `tools/localcc.py <Name>`：用 CI 同款 clang++ 参数编译 `Adreno740/<Name>.cpp`；
  `tools/localcc_c.py` 编译 PM4。
- `objects/`：编译产物；用 `xcrun llvm-nm -g objects/*.o` 检查：
  - 不允许同一全局符号在两个对象中都有定义（`-fno-common`）；
  - 未定义符号必须由内核或本组对象满足（本轮完整链接只缺
    `boot_log_export_put`、`native_pmap_user_mappings`，已 stub）。
- `cache/job364.log`：一次完整 CI 日志（编译/链接错误模板）。
- 本机 Xcode 15/SDK14、CI Xcode 16/SDK15：语法/符号可验证，链接器行为以 CI 为准。

## 5. Metal 迁移可行性结论（2026-12-06）

**不需要 arm64e。** iPhone X (D22AP) 的 iOS 16 kernel/kext 是 **arm64**：
本地 iPhone X kernelcache（iOS 16.3.1，`xnu-8792.82.2`，T8015）解压后是单 arm64 切片。
arm64e 只用于 A12+；参考项目用 arm64e 是因为其用户态/kernelcache 来自 iPhone 11,8 (A13) iOS 18。

需要做的迁移（数周级，风险较高）：

1. **iOS-target 内核**：当前 `-DXNU_TARGET_OS_OSX`；参考项目默认
   `UNIXNU_XNU_TARGET=ios`（`-DXNU_TARGET_OS_IOS`）。原因：macOS-target 的 IOKit
   类 vtable/容器布局与 iOS kext 不兼容（参考注释与 accelerator ABI 审计均提到
   168 vs 272 vtable entries）。
2. **Prelink**：移植参考的 XnuPrelink：
   - `ios18/sources/XnuPrelink/*.py` 约 8.4k 行；
   - 内核补丁 `patches/XnuPrelink/ios18-layout.patch` +
     `xnu-10063.141.1-{sparse-index,security-init}.patch`（很小，但需适配 8796）；
   - 需要**与 20H392 匹配的 D22AP kernelcache**（本地只有 16.3.1 的 8792 kernelcache）；
   - kext 信任/签名处理（port 已有 AMFI/`cs_enforcement_disable=1`，但仍需验证）。
3. 之后才是 accelerator ABI（`NativeAdrenoAccelerator.cpp` 绑定原始
   IOAccelerator/IOGPUFamily 类）+ Metal 插件 addon（bindfs 挂载到
   `/System/Library/Extensions`，参考有现成方案）。

**风险分水岭**：先把 8796 用 iOS-target（arm64 不变）编译并在实机启动，
验证现有 UFS/显示/触控/用户态仍可用。若可用，prelink 路线才值得投入；
若不可用，应停止而不是继续叠 hack。

## 6. 建议的下一步（给 WorkBuddy）

1. 新分支：CI 增加 `XNU_TARGET_OS_IOS`（arm64）构建，其余参数不变；
   通过后做一次 `fastboot boot` 启动验证（判据：用户态启动、UFS、显示、触控、
   Wi-Fi 至少能加载）。
2. 同时获取 iPhone X 16.7.16 (20H392) IPSW 的 kernelcache，确认
   `com.apple.iokit.IOGPUFamily` / `IOAcceleratorES` 的存在与版本。
3. 若 1 成功：移植 XnuPrelink 到 8796（先做最小 prelink：只带 IOGPUFamily 及其依赖闭包）。
4. 每一步保持 `marblegpu=2` opt-in，默认启动不受影响。

## 7. 约束（必须遵守）

- 只允许 `fastboot boot`；禁止 flash / erase / format / set_active / oem 写。
- 不碰 GPT/persist/modemst；RAM-only。
- 固件（Apple/Qualcomm）只放本地 RAMDisk，不进公开仓库。
- 一次开机一个会话；开机前判据冻结；预算 300 次，当前 132。
- 本地 staging 在 `~/Desktop/marble-ios/work/gpu-stage/`；仓库 patch 是唯一真源。

## 8. 证据索引

- 实机 ring：`work/xnu-gh/logs/ring-gpu-cp16k-367.txt`（CP/ZAP/secure）、
  `ring-gpu-spi-369.txt`（SPI/checkpoint 51）、`ring-gpu-publish-368.txt`（一致性探测/pmap 修复后）。
- 时间线：`work/xnu-gh/docs/chronology.md` 2026-12-06 节。
- CI：run 47617532962（#369，成功）、run 47615564586（#368，成功）。
- 参考实现：`refs/FoXLinne-UniXNU_marble/`（Adreno740、MarbleAdreno、XnuPrelink、
  profiles/ios-18.7.11-22H384.toml）。
