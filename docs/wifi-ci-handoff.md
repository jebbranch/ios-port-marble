# Wi-Fi CI 交接（2026-11-30 暂停点）

> 本文件是**会话中断处的现场记录**，不是收口文档。等 Wi-Fi 候选内核真正
> 上机验证后，结论应并回 [`wifi-foxlinne-port.md`](wifi-foxlinne-port.md)，
> 本文件可删。

## 一句话现状

代码改动已提交；CI 改动已写好但**未提交、未推送、从未运行过**。下一步是
把它推上去跑一次，看能不能产出带 Wi-Fi 的内核 artifact。

## 为什么会有这次改动

用户指出：设备和参考实现是**同款**（Redmi Note 12 Turbo / SM7475 / QCA6490），
除 SMMU bank 可能不同外硬件一致，应该尽量照搬参考（FoXLinne `UniXNU_marble`），
而不是自造。核查结论：

- `vendor/foxlinne-wifi/Ath12kWifi` 与 `vendor/foxlinne-wifi/board/*` 和参考仓
  同名文件**逐字节一致**（10/10 文件 cmp 通过），固定 commit `7a0d68f`。
- `xnu/patches/0300` 的上电→时钟→PHY→链路→端点流程逐段照搬参考的
  `MarbleWifi.cpp::run()`（同样的 rail 电压、GPIO 时序、ATU、BAR 分配）。
- **三处偏离**：SMMU bank 取法、DMA owner、MSI 中断方式。其中 bank 取法是
  最硬的一处硬编码，本轮已修。

### 「触摸 vs Wi-Fi 二选一」是个错误前提

用户原本认为触摸占 SMMU bank 74，所以 Wi-Fi 和触摸只能二选一。参考真机
记录推翻了这个前提：

| 参考记录 | stream 原值 | 解出 slot | 解出 bank |
|---|---|---|---|
| `records/wifi-runtime-2026-11-10.json` | `0x8049006f` | 111 | **73** |
| `records/wifi-smmu-2026-11-10.json` | `0x8048006f` | 111 | **72** |

同一批日志里 `MarbleTouch: SMMU ... bank=74 slot=5`。**触摸用 74、Wi-Fi 用
72/73，并存。** 硬件 SMMU IDR1=`0x6000004b` 低 8 位 = 75 个 context bank
（0..74），足够两者各用各的。

另外：**我们自己的触摸根本不占 SMMU**。`0186-marble-touch-geni-spi.patch`
明写 "no DMA buffer and no QUP SMMU context are needed"，走 FIFO/PIO。
所以在我们这棵树上写死 74 连对象都可能抄错了。

## 已提交的代码改动（commit `9377957`）

分支 `audio/0290-ampguard`，位于 `origin/main` 之上 1 个 commit。

`vendor/foxlinne-wifi/xnu/sweet_wifi_runtime.c`（+47/−20）：

1. 删掉 `SMMU_LOCAL_BANK 74` / `SMMU_LOCAL_CB` / `SMMU_GR_BYTES` /
   `SMMU_CB_BASE` 硬编码。
2. 新增 `SMMU_SW_BYTES 0xd0000`：映射整个 apps-SMMU 非安全窗口（与参考
   `smmuBypassStream` 一致），不再「GR0 + 单页 CB74」。
3. `smmu_reg()` 改为只在整段窗口内做边界检查。
4. `owns()` 从「只认 74」改为「只认本次从 IDR1 推导出的候选 bank」。
5. `start()` 读 IDR1 得到 `cb_count`/`smr_count`，生成候选列表：**从
   cb_count−1 往下，最多 8 个**（即 74,73,…,67）。`grant` 改为非 const 局部变量
   并填入候选。
6. 新增诊断 mark `smmu-banks`（打印 cb_count 与候选数）。

本地验证（都通过）：
- 五个适配文件 `-Werror -fsyntax-only`（Apple clang 15 + iOS/macOS sysroot）。
- `tools/wifi_smmu_host.c` 26 个场景通过，含「第一个 bank 被占则回退」。
- `tools/build_wifi_kernel_archive.py` 本地实跑 109 个无线对象、0 缺失导入、
  0 重复定义、0 XNU 符号冲突（约 13 秒）。
- stage 到已打 0302/0303 的树 + 4 个 host 测试（firmware / dma_plan /
  smmu / dma_arena）全部 PASS，用的就是 staged bundle 的真实字节。
- 确认改后的字符串 `smmu-banks` 在编出的 `sweet_wifi_runtime_adapter.o` 里，
  旧硬编码痕迹 0 处。

## 未提交的改动（**在工作区，未 commit**）

### 1. `tools/build_wifi_kernel_archive.py`（+15/−1）

`llvm_tool()` 原来只认 PATH 或显式 `--llvm-bin` 目录。改为依次尝试：
显式目录（存在才用）→ PATH → `xcrun -f <tool>` → `brew --prefix llvm`/bin。
原因：Xcode 带 `llvm-nm` 但不带 `llvm-objcopy`/`llvm-ar`，Homebrew 的 keg 带
版本号，无法写死路径。

本地已验证：显式 `--llvm-bin` 仍走原路径；不传时会解析到 xcrun/brew。

### 2. `.github/workflows/xnu.yml`（+220）

新增 `wifi` job（`needs: build`），以及扩了 push 触发路径
（`vendor/foxlinne-wifi/**` 和四个 wifi 工具脚本）。

job 流程：

1. checkout；下载 `build` job 的 `xnu-kernel` artifact → `kernel.audit`
  （bundle 链接器要拿真实 XNU 符号表做导入审计）。缺内核则报错退出。
2. `Deps`：`brew install jq gum bash cmake ninja ccache llvm`，把 brew llvm
   的 bin 加进 PATH（为了 `llvm-objcopy`/`llvm-ar`），设 `DEVELOPER_DIR`。
3. **Install Clang 19**：下载 Android NDK r28c（`android-ndk-r28c-darwin.zip`，
   ~950 MB，URL 已验证 HTTP 200），解到 `$RUNNER_TEMP`，导出 `WIFI_NDK`。
   *原因见下节「未定的问题」。*
4. Fetch build script：同 `build` job，fetch dxb + 打 sed + 建 ccache wrapper。
5. Restore ccache（key 前缀 `ccache-wifi-`，restore-keys 兜底到 `build` 的 key）。
6. Fetch locked dependencies and firmware：`prepare_wifi_dependencies.py`
   依次 `linux`/`freebsd`/`supplicant`/`prepare`，再
   `fetch_wifi_firmware.py`（四个固件按 manifest 校验 sha256，落到
   `out/wifi-full/firmware`）。
7. Build Wi-Fi bundle：`build_wifi_kernel_archive.py --kernel kernel.audit
   --out wifi-bundle --firmware out/wifi-full/firmware --clang $WIFI_NDK/bin/clang
   --llvm-bin $WIFI_NDK/bin`，再断言 report：passed / 无缺失导入 / 无重复定义 /
   无 XNU 冲突 / 产物名是 `sweet_wifi_bundle.o`。
8. Build plain kernel：`bash build.sh | tee /tmp/plain.log`——这一遍让 build.sh
   自己 clone xnu、打 sed、应用补丁系列，并编译出基线内核。
9. Stage bundle and rebuild with Wi-Fi（`SWEET_WIFI_EMBEDDED=1`）：
   `stage_wifi_kernel_bundle.py --xnu dxb/xnu`，清掉 `build/xnu.obj`、
   `build/xnu.sym`、旧的 `kernel.development.sweet`，再跑一次 `build.sh`。
   然后断言：产物存在；含格式串
   `SWEET MARK: wifi runtime v1 embedded=%d admitted=%d`；符号
   `_sweet_wifi_runtime_start` / `_nw_wifi_start` / `_sweet_wifi_smmu_commit`
   都在。复制为 `kernel.wifi`。
10. Confirm isolation markers：`wifi handoff v1` 与 `wifi pcie v2` 各恰好 1 处。
11. upload-artifact `xnu-kernel-wifi`（`kernel.wifi` + `wifi-bundle/report.json`，
    retention 3 天）。
12. **if: failure()** 时把编译错误摘要写成 `wifi-build-error.txt` 并
    upload-artifact `xnu-kernel-wifi-errors`（retention 7 天）——因为 job log
    要 admin 权限才能读。

**产物绝不进 release**：只走 artifact。原因见下节守则。

已做的离线校验：YAML 可被 `yaml.safe_load` 解析；所有 `run:` 块 `bash -n`
通过；NDK URL 返回 200；`needs: build` 与 artifact 名字无冲突。

## 为什么只用 artifact、不进 release

守则原文三处（已核实，非转述）：

1. `AGENTS.md` §1：**「仓库不含 Apple / Qualcomm / Xiaomi 的二进制固件、IPSW、
   HFS 用户态镜像。」**
2. `docs/required-assets.md` 第 5 行：**「请不要把这些文件上传到本仓库或任何
   公开渠道。」**；第 11 行 ADSP 固件「专有固件，禁止再分发」。
3. `docs/wifi-foxlinne-port.md` 第 318–319 行：**「带固件的二进制仅用于本地
   构建，不进入公共 Release。」**

补充事实：`kernel-latest` release **实际是公开可匿名下载的**（实测 200，
17.5 MB），当前其上那个内核是**没有 Wi-Fi 栈**的版本（`nw_wifi_start` 等符号 0 个）。
所以「不发 public」不是已经有人在执行的机制——是**目前还没编出过带固件的内核**。

用户指示：走 artifact，因为含厂商私有代码，「如果 Public 容易吃 DMCA 炸仓库」。

## 已核实的关键事实（下次不用重查）

- 现有 release 内核（`kernel-latest`）**不含 Wi-Fi**：`SWEET MARK: wifi
  runtime v1` 0 处（0301 那个 1 处只是 0303 补丁里的格式串字面量），
  `nw_wifi_start`/`sweet_wifi_runtime_start`/`ath11k` 符号全 0。
- 现 `build` job **从不**构建/嵌入 Wi-Fi：workflow 里 `SWEET_WIFI_EMBEDDED`
  出现 0 次、`sweet_wifi_bundle` 0 次。
- 0303 的启动钩子整段在 `#if SWEET_WIFI_EMBEDDED` 之内，不定义它就不编译。
- 本地磁盘仅剩 ~3.4 GB，**无法本地编完整内核**；编译只能走 CI。
- 本机 Xcode 15.0.1、Apple clang 15；`/Library/Developer/KDKs` 为空
  （但 dxb 会自己下 KDK，见 `build.sh` 的 `KdkSupportPkg` manifest）。
- 本机有 NDK r28c（clang 19.0.1）在
  `~/Library/Android/sdk/ndk/28.2.13676358/...`，`llvm-nm/objcopy/ar` 齐全。
- `/tmp` 会被清空，任何要留的东西只能放仓库或 scratchpad。
- 仓库 public：`jebbranch/ios-port-marble`；CI 只在 push 到 `main` 且路径命中
  时触发。当前分支是 `audio/0290-ampguard`，**不满足分支条件**。

## 未定的问题 / 下次第一件事

### 1. CI 用哪个 clang 编 bundle（**唯一的技术未决点**）

- 代码按 **Clang 19** 验证（`docs` 也这么写）。
- 实测 **Apple clang 15 编不过**：`out/mac80211/cfg.c:874` 等把
  `offsetof(typeof(kseq), …)` 放进 `_Static_assert` 里，Apple clang 15 报
  `expected expression`（4 个 TU 失败：`mac80211_{cfg,rx,parse,status}.o`）。
  这是 `typeof` 与 `offsetof` 的组合支持差异，不是简单加个 flag 能绕。
- 因此 workflow 现在下载 **NDK r28c（clang 19.0.1）**，与本地验证环境一致。
- 备选（更省事、用户倾向「删删改改就行」）：
  - `brew install llvm@19`（19.1.7，但 `bottle: False`，需源码编译，CI 上不
    现实）——**不推荐**。
  - 用 runner 自带更老的 Xcode？不行，方向反了。
  - 结论建议：**保留 NDK 下载**，但可以加 `actions/cache` 缓存解包结果以免
    每次都下 950 MB。本次会话已写过一个带 cache 的版本但被中断，未落盘——
    下次若要加，注意 `cache` 的 path 用 `${{ runner.temp }}/android-ndk-r28c`。

### 2. 第一遍 plain build 是否真的必要

- 目的有两个：让 build.sh 自己把树 clone+打补丁（stage 需要已打补丁的树），
  并给 bundle 审计一个同 commit 的内核。
- 代价：`SWEET_WIFI_EMBEDDED` 会进 `DEFINES`，改变每个编译命令，ccache 全 miss，
  等于编两遍内核。用户说 runner 一轮约 **7 分钟**，两遍仍在 60 分钟 timeout 内，
  **无需优化**。本会话中途试过「手工复刻 build.sh 的 clone/sed/apply 以只编一次」，
  被认为过度复杂、且最易静默出错，已回退到简单的两遍方案。

### 3. 推送触发

- 要让 `wifi` job 跑起来必须 **push 到 `main`**（当前在
  `audio/0290-ampguard`）。需确认：直接提交 main，还是开 PR（但 PR 不触发
  这个 workflow）。
- 推送前建议先把上面两个未提交改动 commit。

### 4. 上机前

- 产物是 `kernel.wifi`，还要按 `START-HERE.md` 用 `mkimage.sh` 生成启动镜像
  并过本地门（CNTP NOP、boot-args ≤590、marker 逐条核、判据表先 commit）。
- 73→74 之外第 75 次开机尚未执行；预算仍 **74/120**。
- 第一轮只验：端点身份、SMMU 配置读回（看 `smmu-banks` 选出哪个 bank）、
  实际固件传输完成记录；**不把配置读回当 DMA 成功**，不宣称扫描/关联/DHCP。

## 下次开工建议顺序

1. `git add` 两个未提交文件并 commit（`wifi: build the embed-kernel in CI, artifact only`）。
2. 决定推 main 还是先本地 `act`/CI 演练一遍（至少 `bash -n` + `yaml` 已过）。
3. push 到 main，等 `wifi` job；失败就看 `xnu-kernel-wifi-errors` artifact，
   **不要**只看 job log（需 admin）。
4. 成功后下载 `xnu-kernel-wifi`，按 `START-HERE.md` 打包镜像，过本地门再上机。
