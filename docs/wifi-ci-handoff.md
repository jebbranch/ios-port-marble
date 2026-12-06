# Wi-Fi 收尾：本地受控构建与交接（2026-12-02）

> 本页只讲「带 Wi-Fi 的内核怎么编、产物算什么、交接怎么放行」。
> 移植结论与源码索引在 [`wifi-foxlinne-port.md`](wifi-foxlinne-port.md)，
> 当前状态在 [`STATUS.md`](STATUS.md)。
> 第 75 轮已识别 QCA6490/PCIe 端点，但旧 MSI 预检在 SMMU/DMA 前失败。fallback 修正后的
> 新 raw kernel 已完整链接；第 77 轮修正启动参数后用户态运行，但仍在 MSI capability guard
> 退出，未进入 SMMU/DMA；预算 77/120，结果见独立 boot77 记录。

## 1. 已撤回的做法（公共 Actions 里的 Wi-Fi job）

`2fcdbd4` 曾在公共 `xnu.yml` 里加过一个 `wifi` job（artifact only）。静态可确定的问题有三个：

1. **非幂等的第二遍 DXB**：同一棵树重跑 `build.sh` 会再次执行 staging 脚本，
   `0019` 因 `bsd/pthread/marble_libpthread` 已存在而在编译前退出；清 obj 无效。
2. **`nm | grep -q` 在 `pipefail` 下误报**：`grep -q` 命中即退出，`nm` 写入已关闭的
   管道。用已有内核查 `_IOSleep` 时实际得到 `PIPESTATUS=74 0`。
3. **public artifact 不是保密边界**：公共仓的 workflow artifact 任何登录的只读用户
   都能下载；如果 job 跑通就会上传含厂商固件的内核。该改动未推送，也没有上传记录。

结论：公共 workflow **只保留普通内核**；带固件的任何产物都不出公共 CI / Release。

## 2. 唯一入口：受控本地构建

```bash
# 初次构建前预置 Wi-Fi 依赖与固件；不要覆盖已存在的锁定依赖
python3 tools/prepare_wifi_dependencies.py linux
python3 tools/prepare_wifi_dependencies.py freebsd
python3 tools/prepare_wifi_dependencies.py supplicant
python3 tools/prepare_wifi_dependencies.py prepare
python3 tools/fetch_wifi_firmware.py

# 受控构建：一个普通内核 + 一个全新输出目录
WIFI_CLANG=/abs/.../clang \
WIFI_LLVM_BIN=/abs/.../bin \
WIFI_XNU_SOURCE=/abs/path/to/local-pristine-xnu \
  bash scripts/build_wifi_dxb.sh /abs/path/to/plain-kernel /abs/path/to/new-output-dir
```

- `WIFI_CLANG` 要能编 ath11k/mac80211：需要 clang 19+。Apple clang 15 在
  `mac80211` 的 `typeof`/`offsetof` 组合上直接报 `expected expression`。
- `WIFI_LLVM_BIN` 可选，显式指定时指向带 `llvm-nm`/`llvm-objcopy`/`llvm-ar` 的目录。
- `WIFI_XNU_SOURCE` 可选，指向本地 XNU Git checkout；入口会核对 `xnu-8796.141.3` tag 的固定 commit，再浅克隆进全新 DXB 目录，避免重复远端完整 clone。`WIFI_DXB_SOURCE` 同样可选，用于复用本地固定版本 DXB checkout。其他 staging 依赖仍可能访问网络。
- 需要 arm64 macOS、兼容的完整 Xcode、`jq` 及 macOS 13.5（22G74）KDK；
  可用 `KDKROOT` 指定已备好的 KDK。脚本不会安装系统依赖，但 DXB 需要联网取固定版本
  的构建脚本和源码。第二个参数用已存在父目录下的**全新绝对路径**，路径不能有空格；
  若放在仓库下，使用已忽略的 `out/`，避免误提交产物。

脚本按固定顺序做四件事：

1. **符号审计**：直接拿入参那个普通 XNU 8796 MARBLE 内核当 `--kernel`，bundle 链接器
   的缺失导入、重复定义、XNU 冲突都对着它算。不另建、不下载「审计内核」。
2. **编 bundle**：固定 DXB 版本与源码锁（`source-identity.json`），四个固件校验后
   `incbin` 进可重定位对象。
3. **单遍构建内核**：只在**补丁应用之后、编内核之前**把 bundle stage 进 `dxb/xnu`，
   再用 `MARBLE_WIFI_EMBEDDED=1` 做**唯一一遍**正常构建。没有第二遍，也不清 obj 目录。
4. **符号门**：把 `nm` 的**完整输出**读进变量或文件再判（不用 `nm | grep -q`），要求
   `_marble_wifi_runtime_start` / `_nw_wifi_start` / `_marble_wifi_smmu_commit` 三个都在。

产物：`<new-output-dir>/kernel.wifi`

- 它是**原始 Mach-O 内核**，不是可启动镜像，不能直接 `fastboot boot`。
- 上机前还要按 [`START-HERE.md`](START-HERE.md) 过 `mkimage.sh` 与本地门：
  在原始内核副本上做一次 CNTP NOP，再用 `KERNEL` 指向副本打包；
  boot-args ≤ 590 B、marker 逐条核、判据表先 commit。不要取普通 Release 代替该内核。

## 3. 分发边界

- 普通 CI / Release：只有普通内核，不含固件对象，也不含 `kernel.wifi`。
- 带固件的产物（`kernel.wifi`、bundle、`report.json`）：**只留在本地输出目录**，
  不进 artifact、不进 release、不进仓库。
- 依据：`AGENTS.md` §1、[`required-assets.md`](required-assets.md)、
  [`wifi-foxlinne-port.md`](wifi-foxlinne-port.md) 的分发段。

## 4. SMMU 候选：数量读 IDR1，准入另算

- `IDR1` 用于校验 **context bank 几何和数量**；占用由当次 SMR/S2CR 和已准入 bank
  的 SCTLR 判定，不能从 `IDR1` 推断。
- 候选 = 「本启动路径明确准入的 bank 列表」∩「IDR1 给出的合法范围」。
  **目前准入列表只有 CB74**；CB72/CB73 只是参考机记录，不进列表。
- CB74 忙 ⇒ 退出。不降级到别的 bank，不扫描陌生 bank。
- SMMU 只映 GR 窗口（`0x4000`）和准入 bank 各自的 4 KiB context 页。**能映射、
  IDR1 合法、读回空闲，都不等于拿到该 bank 的权限**；S2CR/SMR 与占用判定仍按原规则走。
- 「触摸占 bank 74」不适用于本树：`0186` 的触摸走 GENI SPI FIFO/PIO，不用 QUP SMMU
  context；诊断镜像里触摸本来就是关的。

## 5. 本轮结果 / 交接状态

- 最新本地候选为 capability 拒绝诊断版：`dxb-build-09-caps/kernel.wifi` 已完整链接，
  镜像 `wifi-caps-boot78-candidate-20261202/wifi-0303-msi-boot78.img` 已封装并验证，
  SHA-256 `79517abdd6e99804e8f411a6f30ffa2c087dea7fae508b0357f7d3ae8211ddad`。
  只增加拒绝原因/offset/raw/errno 持久日志；16 个实际 walker 场景及 ASan/UBSan、bundle/hook/replay、
  全量 marker/CNTP/payload 门通过。尚未启动或推送，预算仍 **77/120**。见
  [`local result`](../verify/wifi-caps-local-20261202/result.md) 和
  [`boot78 criteria`](../verify/wifi-caps-boot78-plan/criteria.md)。以下保留前序构建与设备结果。

- 2026-12-01 第 75 次旧镜像运行识别 QCA6490/PCIe 端点且未见 panic；runtime 在 MSI 预检
  以 `errno=45`（`ENOTSUP`）退出，尚未进入 SMMU 配置或 DMA。修正后的代码仅要求合法
  64-bit MSI capability，允许 ath11k 尝试 32-vector → 单 vector fallback，并记录 `msi-cap`。
- 新源码已由受控入口完成完整 DXB/XNU 单遍链接，当前 raw kernel：
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-08/kernel.wifi`，31,352,280 bytes，
  arm64 Mach-O（非启动镜像），SHA-256 `ff17c1087de6c3c9c5423cc154cf8b8db89a9057576a8da4859dac531b2c646d`。
  XNU `8796.141.3` (`1b191cb58250d0705d8a51287127505aa4bc0789`)，DXB
  `663906528d1cd5ea8fde7de6f16de73db9511549`；Clang 19.0.1、KDK 13.5（22G74）、SDK 14.0。
- 独立复核通过：bundle 109 个对象、缺失导入/重复定义/XNU 冲突均为 0；最终内核含三个 Wi-Fi
  入口符号及 runtime/handoff/PCIe/MSI marker。`-Werror -fsyntax-only` 通过。DXB 上游补丁跳过项
  与 `dxb-build-03` 完全一致；本地构建入口的项目补丁跳过门通过。
- 旧镜像 `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-0303-candidate-20261201/wifi-0303-20261201.img`
  包含修正前的 MSI 预检，已用于第 75 次，不能作为新候选。新候选为
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-candidate-20261202/wifi-0303-msi-20261202.img`，
  65,122,304 bytes，SHA-256 `50a4f0b319b3ef9b0fccf45d552d889e613351b4d1178b10b158ee4d18dfadc1`；
  `marbletime=1796182798`、boot-args 434 B。副本 CNTP 唯一位点 `0x10be348` 已 NOP，原始 raw kernel 未改。
- 本地门通过：payload 确定性重建后字节相等；Android boot image kernel body 等于 shim Image，且 shim Image 以
  该 payload 结尾；93 个累计 workflow markers、runtime/handoff/PCIe/MSI 字串和四个 Wi-Fi 符号在位；
  bundle 109 个对象且缺失导入、重复定义、XNU 冲突均为 0。五个 adapter 以 Clang 19 重编后与 bundle
  对象逐字节一致，bundle 总对象与 staged XNU link input 相等；XNU hook verifier、handoff/PCIe host 模型、
  0299/0300 replay 和 runtime `-Werror -fsyntax-only` 通过。
- 上述为静态构建完成时的状态。第 76 次设备结果及 boot-args 拼写错误见
  [`verify/wifi-msi-boot76-plan/result.md`](../verify/wifi-msi-boot76-plan/result.md)。
  修正后的 boot77 候选由 `tools/build_wifi_msi_image.py` 生成，正确 tunable 键核验和新判据见
  [`verify/wifi-msi-boot77-plan/criteria.md`](../verify/wifi-msi-boot77-plan/criteria.md)。第 77 轮已完成身份/HFSX/ring
  核验并获明确授权，仅启动一次；新身份 ring 显示用户态运行，但 `errno=45 milestone=5`、无 `msi-cap`。
  当前设备已回 recovery，预算 **77/120**，完整结果见
  [`verify/wifi-msi-boot77-plan/result.md`](../verify/wifi-msi-boot77-plan/result.md)。不得重复 boot77；后续轮须另冻判据、完成前置核验并获新授权；
  不复用第 75/76 次判据。设备轮只判端点/MSI、SMMU 配置和实际 DMA 固件传输，不把配置读回当成 DMA 成功，
  也不宣称扫描、关联或 DHCP。
- 第 75 次只验三件：端点身份、SMMU 配置读回（看准入列表里有没有选中）、
  本轮持有的 DMA 缓冲对应的固件传输完成记录。配置读回不算 DMA 成功，
  也不宣称扫描、关联或 DHCP。
