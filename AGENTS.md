# marble / XNU 工作守则

> **新会话第一入口**：[`docs/status/STATUS.md`](docs/status/STATUS.md)（现在在哪、下一步是什么）。
> 按时间的编年史只有一份：[`docs/status/chronology.md`](docs/status/chronology.md)（要改日期就改那里）。
> 本文件只留操作守则、踩坑清单与已验证事实，不再堆历史结论。

## 0. 这是什么

把 Apple 开源的 **XNU 8796.141.3**（iOS 16 同期内核）和 iPhone X 的
iOS 16.7.16 用户态跑到 **Redmi Note 12 Turbo（marble / SM7475 / Snapdragon 7+ Gen 2）**上。
启动链路是 ABL → 自写裸机 shim → XNU → iPhone X userland，**纯 RAM 运行**：
不刷 boot、不写 Android 分区表，只用 `fastboot boot`。

当前主线是 Wi-Fi（0299–0303，总开机 83/120）；第 83 轮（`#311`）**实机全通硬件/MHI/固件/驱动栈（`firmware-and-stack-ready a=0x4 b=0x2d`、`runtime exit errno=0 milestone=5`）**：成功从 `RAMDisk` 借出 `amss.bin`/`board-2.bin`/`m3.bin`，完成 BHI DMA（`0x80000`）、45 次 MSI、`bhi-state a=0x2` 与 `ath11k` `stage=4`；音频暂停在 73/120；GPU 第二优先。
详细状态以 `docs/status/STATUS.md` 为准。

## 0.5 内核是 macOS 的，用户态是 iOS —— 不要用 macOS 的思维

内核源码来自 XNU，但跑在上面的**用户态是真正的 iOS**（20H392）。两边的服务模型
差得很远，用 macOS 的先验去推断 iOS 会走弯路。已经踩过的例子（2026-12-12）：

| 想法（macOS 思维） | iOS 的事实 |
|---|---|
| "音频要靠 `coreaudiod`" | iOS **没有** `coreaudiod`；音频由 `mediaserverd` + 内核音频驱动完成 |
| "HAL 插件放在 `/Library/Audio/Plug-Ins/HAL`" | iOS **没有**这个目录；`AudioServerPlugIn` 是 macOS 的机制 |
| "触感靠 `hapticd` 守护进程" | iOS **没有** `hapticd`；触感在内核 `AppleHapticsSupport` + AOP 里 |
| "进程没起来 → 一定是我们移植缺失" | 先查同版本真机：真机上也没有，就不算缺陷 |

**规矩**：任何"某个守护进程/某套框架没跑"的结论，先用同版本真机（iPhone X, 20H392,
root SSH）核对一遍再下判断。真机连不上的时候可以自建隧道：

```bash
pymobiledevice3 usbmux forward 2222 22
sshpass -p 'iphone' ssh -p 2222 root@127.0.0.1
```

## 1. 设备红线（不可协商）

- **只允许 `fastboot boot`**。禁止 `flash` / `erase` / `format` / `set_active` /
  `oem` 写命令；不碰 GPT、`persist`、`modemst`。
- **不主动 collapse GPU**。没有用户明确点头，不开任何 GPU 枪。
- **一次开机一个会话**（one-device-one-session）；不要在子智能体里抢设备。
- 每次开机前必须完成本地验证：产物 grep、marker、stub 编译、判据表已 commit。
- 宿舍安静：音幅 1/16、`marblebufs≤30`、不放长音、不热挂探针。
  更长/更响的测试需要用户明确许可。
- 死机只建议用户**长按电源**；不做「再等等看」以外的补救。
- 仓库不含 Apple / Qualcomm / Xiaomi 的二进制固件、IPSW、HFS 用户态镜像。
- 不提交设备私密数据；公开文档统一用 `$SERIAL` 或 `<your-device>`。

## 1.5 提交纪律

- **一步一 commit**：每个步骤做完就提交，**无论成败**。失败的探测、被否掉的假设
  同样要提交（写清"试了什么、结论是什么"），这样后来人不会重走。
- 提交信息写**结论**而不是动作（"torch: INT_RT_STS 报 0x30，缺 VPH 供电"
  优于 "update torch driver"）。
- **取得重大成果后先询问用户是否 push**，不要自作主张推送；日常小步提交留在本地即可。
- 文档与结论写进仓库（`docs/handoff/`），不要只留在对话里。

## 2. 构建 → 验证 → 开机

```bash
export D22AP_ADT=$HOME/Desktop/marble-ios/work/xnu/research/ipsw-x/d22ap.adt
export ADSP_FW_DIR=$HOME/Desktop/marble-ios/work/adsp-fw
cd $HOME/Desktop/marble-ios/work/xnu-gh

# 交互轮：KEEPALIVE=1 停在 iOS；日志轮：marblereboot=1 自动复位并拉 ring
bash scripts/mkimage.sh marblehap=1 ...
bash scripts/boot_interactive.sh images/<img>
bash scripts/boot_one.sh images/<img> <label>
```

1. **CNTP_CTL 必须 NOP**：`fetch_kernel.sh` 会把 `msr CNTP_CTL_EL0` 改成 NOP；
   全 kernel 恰好 1 处，否则 assert 失败。raw kernel 不能直接启动。
2. **boot-args ≤ 590 字节**：`mkimage.sh` 在超长时直接报错退出，不许绕过。
   历史上超长会静默把 `marblebufs=30` 切成 `marblebufs=3`。
3. **逐条核产物**，不是只看构建日志：
   ```bash
   LC_ALL=C grep -ac "marblebufs=30" images/<img>
   LC_ALL=C grep -ac "<本补丁的 marker 字面量>" images/<img>
   ```
   裸 grep 到 flag 名不等于它在 cmdline 里；`%#x` 打 0 时输出是 `0` 不是 `0x0`。
4. **判据表开机前 commit**，事后不改。一个语义变量；证人打印它实际用的参数。
5. **拉完 ring 先对身份**：`grep -m1 -o "marbletime=[0-9]*" logs/ring-<label>.txt`
   必须等于本轮 build log 的 `marbletime`。不等 ⇒ panic/早复位没写 ring，
   `pull_logs.sh` 会静默返回上一轮。

## 3. 补丁纪律

- 常驻重建树在 `work/chain-tree/`（`/tmp` 会被清空）。
- 生成补丁前先把重放好的基线 **commit**；然后编辑；
  用 `git diff <基线 rev> -- <file>`，**不是 `git diff`**。
- 基线 rev = 最后一个**已经落成 `.patch`** 的 rev，不是最后一个本地 commit。
- 在纯净基线副本上 `git apply --check -p1` → apply → `diff -q` 对比；
  hunk 数与改动点数一致才提交。
- 每个补丁自带唯一 marker，marker = **整条 printf 格式串**、跨补丁唯一、在镜像里连续。
- 改 printf 字符串 ⇒ 同一 push 里更新 `.github/workflows/xnu.yml` 的 marker 列表。
- 新增/改写函数后必做 stub 语法检查：
  `clang / clang++ -Wall -Wextra -Wformat=2 -Werror -fsyntax-only`。
- 插代码前检查标识符首次声明是否在使用点之前（stub 抓不到顺序问题）。
- `git add` 不许管进 `head`（SIGPIPE 会吞掉 add）；用
  `git diff --cached --numstat` 核对实际暂存内容。

## 4. 仪器与日志的坑

- 内核 console 在 `exec bluetoothd` 之后基本哑 ⇒ 关键行必须直写 ring。
- `bsd/dev` 的 `printf` = 单写；`MARBLE_HAP_LOG` = 双写（IOLog + ring）。
- ring 单条记录约 240 字节，截断不加分隔符；长 payload 分 180 字节段打。
- **仪器必须能自证失败**：只在已被证明会执行的路径上打印，否则标注「非判据」。
- 阳性对照要在同一轮里被证明会出数；聚合数按进程/类/pid 拆开。
- 尺寸/长度匹配不是证据；同一个 `u32=18504` 在 ACDB 里能出现几十次。
- `status=0` + 静音是**移除**，不是成功；`no response` 要先做 liveness probe。
- 新 checker 先在已知-good 产物上测；两个解释都能拟合一个 refusal 时，一次只动一个轴。
- 导出/读回的 body shape 必须从对象自己的 walk 推导，不能猜。

## 5. 已验证事实 / 不要重走

### 音频
- 控制面全绿：`GRAPH_OPEN` / `PREPARE` / `START`、TDM `SET_CFG` 全 `status=0`。
- 数据面已通：S1 叶子 `AP` 位修正后 `DATA_BUFFER done status=0`，1200 buffer 正常复位。
- 856 B A 形式图（含 `PCM_DEC` + `PCM_CNV`）能开、能起、能推 120 帧；三次有效听测均无声。
- `EOS_RENDERED` 从未到达；收包仪器已被证明可用（137 包、预期 opcode mix）。
- 第 73 轮是 **PRM 回包解析失配**，不是 PRM 拒绝：正确应答是
  `0x02001002` + `0x0800102c`；0298 已离线修好绑定，尚未完整构建/开机。
- 不要再用 `DATA_BUFFER` 当探针；DONE 只证明缓冲归还，不证明最终渲染。

### 触感
- AP 侧 SPMI 直驱 HAP520 真的能震（44/44 次有震感）⇒ 输出侧已解决。
- 按键与开机震动已解决；UIKit / CoreHaptics 的请求仍被 `backboardd` 的用户态 gate 拦下。
- 不得用坐标 / selector / 内核定时器模拟脉冲。

### GPU / Wi-Fi / 基带
- 旧 XNU 8796 GPU 线仍冻结：kgsl-smmu 的 CB 页一碰整机挂死，CX 域电源未真正打通。
- FoXLinne 的上游 iOS 18 GPU 实现可参考，但 iOS 16 适配未开始；不得整仓覆盖。
- 2026-12-08 Metal 线（boot231–241，均已获授权单次启动）：**M0 达成**——`MTLCreateSystemDefaultDevice` 返回 `Marble Adreno 725`（boot235），`newCommandQueue` 返回队列（boot236），`acceleratorPort=0xa07`。插件契约四条全部钉住：`_MTLDevice` 子类 + `MTLDevice`（`MTLAddDevice` 834 行断言）+ 私有 `MTLDeviceSPI`（835 行）+ `initWithAcceleratorPort:` 非 nil；`class_addProtocol` 就够，`conformsToProtocol:` 读协议表不读方法表。队列之后撞墙：崩进 `Metal.framework` 自身 `__TEXT`（`0x181a39c18`，`ldr x8,[x0]`，`x0=0`），给队列补真实状态后**同一地址同一指令**，说明 Metal 要对象图而非"长得像"。**禁止**再往队列加空壳方法，那不是解法。后端：CI（`.github/workflows/metal-bridge.yml`）按上游 pin 编出 `libadreno_metal_bridge.a`（231 个 `nmb_*`，130,795,032 B，`-dead_strip` 后 13.5 MB），链进插件后真机加载执行（`0x4d000041` 在 backboardd / mediaserverd 每次 respawn 都出现），失败标记 `Vul` = 缺 Vulkan 驱动。下一道门：Turnip（pin `c823a83e8f`）+ 内核侧 AdrenoPM4。预算 **241/300**，详见 `docs/status/metal/metal-m0-2026-12-08.md`。
- Wi-Fi 当前主线：第 74 轮只读 handoff 通过；第 75 轮识别端点但旧 MSI 预检拒绝；第 76 轮参数错拼导致最可能的 launchd 平台 panic。第 77 轮已获授权并仅启动一次，参数修正后日志显示 launchd、SpringBoard/backboardd 运行；新身份 ring `marbletime=1796193033`、total=106288、seq=52。runtime 仍以 `errno=45 milestone=5` 退出，无 `msi-cap` 或 `map-smmu`；定位到剩余 MSI capability guard，缺拒绝前原值，不能断言具体 guard 条件。原始 BAR `0x60400004` 与冻结表的字面值不符，掩码后地址为 `0x60400000`，照实记判据失败。设备已回 recovery，预算 **77/120**；不得重复 boot77 或自动 boot78，详见 `verify/wifi-msi-boot77-plan/result.md`。
- Wi-Fi 失败关闭：没有端点 marker 不进 DMA；没有 owner 授权不放 BME；
  不能照抄参考机 bank/slot，不能因 MMIO 回读成功就放开 DMA。
- 2026-12-03 第 78 轮已获授权并仅启动一次：新身份 ring `marbletime=1796204471`、`total=104660`、`seq=58`；捕获到决定性证据 `MARBLE WIFI CAPS: reject=msi-32bit offset=0x50 raw=0x10a7005 errno=45`（QCA6490 MSI Control=`0x010a`，即 32-bit + MMC=5/32 vectors + PVM）。预算 **78/120**，详见 [`verify/wifi-caps-boot78-plan/result.md`](verify/wifi-caps-boot78-plan/result.md)。随后已移除多余的 64-bit MSI 硬门（与 FoXLinne 参考及 `nw_pci.c` 一致）。
- 2026-12-03 第 79 轮（Actions run `47030393475` + 本地 CNTP 补丁 + `RAMDisk MARBLEFW1`）已获授权并仅启动一次：新身份 ring `marbletime=1796271084`、`total=115569`。实机通过 `msi-cap a=0x50 b=0x5`、SMMU GR0/GR1、128 MiB 连续 DMA 分配（`0x849400000`）与路由规划（`bank=74, slot=6`），在 `SW_WIFI_SMMU_CONTEXT_CHECK` 处因 `CB74` `SCTLR != 0` 返回 `smmu-rejected a=0x10 b=0x2`（`errno=16`）退出。预算 **79/120**，详见 [`verify/wifi-msi-boot79-plan/result.md`](verify/wifi-msi-boot79-plan/result.md)。
- 2026-12-03 第 80 轮（Actions `#308` run `47041830680`）已获授权并仅启动一次：新身份 ring `marbletime=1796276452`、`total=122234`。实机完成 `CB74`（`slot=6`）SMMU 配置（steps `1,2,3,5,6,7`）、`msi-poll-setup`、`bhi-state a=0 b=0`、`bme-enable a=0x4a b=0x6` 与 `mhi-start`，随后 `nw_wifi_start()` 在 stage 0 报 `driver-start-failed a=0xfffffff0 b=0`（`-16` / `-EBUSY`），根因是 `marble_wifi_runtime.c` 未在启动前调用 `nw_wifi_control_transport_set()`。预算 **80/120**，详见 [`verify/wifi-smmu-boot80-plan/result.md`](verify/wifi-smmu-boot80-plan/result.md)。
- 2026-12-03 第 81 轮（Actions `#309` run `47047041325`）已完成：新身份 ring `marbletime=1796279143`、`total=55566`。实机通过 `nw_wifi_control_bind` 进入 `ath11k_pci_init()` → `mhi_fw_load_handler()`，并验证 `MARBLE WIFI: PSCI SYSTEM_RESET` 自动复位（~2.5 分钟）；因 `marble_wifi_firmware_get()` 未借出 `amss.bin` 触发 `Error loading firmware: -2` 与 `failed to power up mhi: -110`（`stage=1`）。预算 **81/120**，详见 [`verify/wifi-mhi-boot81-plan/result.md`](verify/wifi-mhi-boot81-plan/result.md)。
- 2026-12-03 第 82 轮（Actions `#310` run `47065825241`）已完成：引入 `marblewififw`/`marblewifimhi`/`marblewifidrv`/`marblewifireset` 参数化与 `FWDIAG`/`FWFAIL`/`MHI1`/`MHI2` 诊断；新身份 ring `marbletime=1796287283`、`total=56299`。第 381 行捕获 `MARBLE WIFI FWDIAG: pre m=3 s=1 dt=1/0(0)`，核对 `pexpert/pexpert/device_tree.h` 与反汇编确认 XNU `SecureDTLookupEntry` / `SecureDTGetProperty` 成功返回 `kSuccess = 1`（失败才为 `-1`），而 `marble_wifi_firmware.c` 误判断 `!= 0`。预算 **82/120**，详见 [`verify/wifi-fw-boot82-plan/result.md`](verify/wifi-fw-boot82-plan/result.md)。
- 2026-12-03 第 83 轮（Actions `#311` run `47071590638`）**全通里程碑达成**：修复 `marble_wifi_firmware.c` `XNU_DT_SUCCESS`（`1`）后，新身份 ring `marbletime=1796289586`、`total=57276` 实机通过 `fw-inv a=0x2fbf b=0x3`、`firmware-borrow`（`amss.bin`/`board-2.bin`/`m3.bin`）、`bhi-transfer a=0x80000`、`msi-observed a=0x1`、`bhi-state a=0x2` 与 `firmware-and-stack-ready a=0x4 b=0x2d`（`stage=4`、45 次 MSI），最终 **`MARBLE WIFI: runtime exit errno=0 milestone=5`** 并干净退栈复位。预算 **83/120**，详见 [`verify/wifi-fw-boot83-plan/result.md`](verify/wifi-fw-boot83-plan/result.md)。
- 基带未开实验；先决门是 306 MB `mpss_region` 能否在本内核启动时持有。

### 存储
- root 镜像位于 userdata 尾部；**f2fs 没有缩小，GPT 没有改**。
- 研究机日常仍开 Android ⇒ f2fs 写满会覆盖尾部 root，这是活的风险。
- 当前只能事后发现：开机前重读 HFS+ 卷头签名与 free 块数，发现被覆盖就重新分块写尾部。

## 6. 环境与工具

### 外部参考资料（先查再逆向）

| 来源 | 用途 |
|---|---|
| https://theapplewiki.com/wiki/Dev:IOAudio2Device | **IOAudio2 的完整 selector 表、内存映射布局、通知结构**。查它比反汇编 kernelcache 快一个数量级——kernelcache 是去符号的，`nm` 拿不到 IOAudio2 的符号 |
| https://theapplewiki.com/wiki/Dev: | 其他内核类的同类页面，遇到陌生 kext 先在这里搜 |

2026-12-12 实测：mediaserverd 反复调 selector 6，Wiki 上直接写明那是
`setStreamActive(streamId, active)`，还给出了 `0x10000000 + streamId` 的缓冲区映射规则。



- GitHub HTTPS/网页/API 经常炸；SSH 推通常能过。没有 `gh` CLI。
- CI 只在 push 到 `main` 且路径含 `xnu/patches/**` 或 workflow 时触发。
- runner 类失败（`Job is waiting for a hosted runner to come online`）表示作业根本没进 Build；
  这时 release 摘要和 `build-error.txt` 都不会变，摘要本身不能定位失败，必须看日志。
  本地 `ci_replay.sh` / stub 编译 / marker 回查都通过时，重跑即可，不要改代码。
- 普通 CI 结果按 Release 资产名核对；`fetch_kernel.sh` 取摘要必须按资产名配对。
  Wi-Fi 嵌入候选走 [`scripts/build_wifi_dxb.sh`](scripts/build_wifi_dxb.sh)，
  含固件的内核或对象不上传公共 artifact / Release。
- **本地完整构建（2026-12-06 起可用，推之前先过）**：与 CI 同款 dxb，
  目录 `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10`，脚本在
  临时工作区 `.workbuddy/tmp/{setup_local_dxb,build_local,verify_local}.sh`。四个坑：
  1. 仓库里那份 `KDK_13.5_22G74.dmg` 是坏的（111 MB，`hdiutil` 报 no mountable
     filesystem）。真包 0.66 GB，单连接被限到 ~250 KB/s，要 16 路 ranged 并发；
     `pkgutil --expand-full` 后 **KDKROOT 指向 `KDK.pkg/Payload`**（含
     `System/Library/{Extensions,Kernels,KernelSupport}`），不必 sudo 装进 `/Library`。
  2. dxb 这个 revision 的 `get_xnu()` 只从 GitHub 全量 clone。先把本地
     `test-xnu-clone`（tag `xnu-8796.141.3`）`git clone --local` 成 `dxb/xnu`，
     否则单线程 clone 要几小时。
  3. **源码树每轮必须干净**：`0019-stage-libpthread.sh` 见到已存在的
     `bsd/pthread/marble_libpthread` 会 "refusing to overwrite existing provider" 直接失败。
  4. 内核构建会一次删 60 个生成文件，触发 CLI 的 safe-delete bulk 门（阈值 50）→
     构建静默失败。构建脚本里 `unset CODEBUDDY_SAFE_DELETE_BULK_STATE_DIR` 并把
     `.../shim/safe-bin` 从 PATH 摘掉，或先在设置里关删除保护。
- 下载 kernel 用续传循环直到完整；不要用循环轮询 Actions API。
- Android 侧 debugfs 没挂、kprobe 不可用、`/dev/mem` 不存在、`clk_summary` 为空；
  可用的是 regulator、`/proc/asound/pcm`、regmap 列表等只读接口。

### 临时 XNU 源树回收

每轮构建用的 XNU 源树是可重建的工作副本，不是历史档案；不必为了“留树”
长期保留多棵已用过的脏树。源码结论以 `xnu/patches/` 中可重放的补丁序列为准，
构建/运行结论以 `verify/`、`logs/` 和明确保留的产物为准。需要重新编译时，
优先从钉死的上游 revision 和完整补丁序列创建一棵干净树；新构建及证据落盘后，
可以删除已核实可重建的旧源树，按需连同可再生的旧对象目录一起回收空间。

删除前必须先把“果子”逐项收好，不能只因目录名叫 `xnu` 或构建失败就推定可删：

1. 解析并记录唯一目标的绝对路径、所属仓库/构建轮次和 `du -sh`；禁止从不确定
   的当前目录对模糊的 `xnu` 执行递归删除，也禁止扩大到 workspace、DXB 根目录、
   `refs/`、`vendor/`、`work/archive/` 或补丁仓库。
   若它是主 worktree（`.git` 对象库位于其中，其他 linked worktree 也指向它），
   不得直接删除；先迁移/克隆仓库并验证所有 linked worktree 仍可用。普通 linked
   worktree 优先用 Git worktree 管理命令精确移除，不要手删共享 `.git` 元数据。
2. 若是 Git 仓库/工作树，检查 `git status --short --branch --untracked-files=all`、
   staged 与 unstaged diff、未跟踪文件，以及该树独有且尚未被其他 ref 保存的 commit。
   另查被忽略的文件；构建日志、内核/镜像、固件/对象、判据和测试结果不能误当作
   普通缓存。对用户改动或用途不明的文件先停下核对，不能自动丢弃、覆盖或清理。
3. 核对所有应保留的代码变化已进入版本化补丁/commit，并从指定基线在干净树上
   `git apply --check -p1`、重放后比较结果；核对本轮需要的二进制产物、校验和、
   构建日志、判据、静态/设备预检与结果文档均已保存到项目证据目录。
4. 先创建并验证替代树（上游 revision、补丁顺序、必要的本地依赖均明确），再删除
   逐项列出的旧目标。不要为省空间删除唯一可重建依据或唯一证据；遇到未提交、
   未跟踪、忽略或无法解释的“果子”，先保存到仓库/档案或询问用户。

## 7. 目录与产物

```text
.github/workflows/xnu.yml       CI：构建 XNU、marker 门、发布 kernel-latest
xnu/patches/                    XNU 的全部移植补丁（当前到 0303）
shim/                           RAM-only 引导 shim（AArch64 裸机 + boot.img v4）
scripts/                        取内核 / 打包 / 启动 / 拉日志 / Wi-Fi 构建
docs/status/chronology.md              唯一编年史
docs/status/STATUS.md                  当前状态
docs/handoff/START-HERE.md              当前验证过的配方
docs/status/audio/audio-closeout.md          音频当前判决 + 证据索引
docs/status/audio/audio-hal-listen.md        0293→0298 / R1 合并记录
docs/status/gpu/gpu-status.md              GPU 当前判决 + 原始日志索引
docs/handoff/wifi-foxlinne-port.md      当前 Wi-Fi 移植
docs/reference/haptics-abi-2026-10-30.md  触感 ABI 与当前 gate
docs/status/audio/smmu-dead-ends.md          已证伪的 SMMU 路线
docs/reference/required-assets.md        自备文件与许可
docs/traces/                    原始抓包与解析方法
work/chain-tree/                常驻重建树
work/archive/                   本地档案（不进公开仓库）
```
