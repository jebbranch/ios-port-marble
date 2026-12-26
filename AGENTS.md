# marble / XNU 工作守则

> **新会话第一入口**：[`docs/status/STATUS.md`](docs/status/STATUS.md)（现在在哪、下一步是什么）。
> 按时间的编年史只有一份：[`docs/status/chronology.md`](docs/status/chronology.md)（要改日期就改那里）。
> 本文件只留操作守则、踩坑清单与已验证事实，不再堆历史结论。

## 0. 这是什么

把 Apple 开源的 **XNU 8796.141.3**（iOS 16 同期内核）和 iPhone X 的
iOS 16.7.16 用户态跑到 **Redmi Note 12 Turbo（marble / SM7475 / Snapdragon 7+ Gen 2）**上。
启动链路是 ABL → 自写裸机 shim → XNU → iPhone X userland，**纯 RAM 运行**：
不刷 boot、不写 Android 分区表，只用 `fastboot boot`。

当前主线、预算与设备状态以 [`docs/status/STATUS.md`](docs/status/STATUS.md) 为准；逐轮证据与历史在 [`docs/status/chronology.md`](docs/status/chronology.md)，本文件不复述。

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
  `oem` 写命令；允许对 `persist`、`modemst` 做只读盘点和复制分析，但禁止任何
  写入、擦除、格式化、重建、回刷或改变其分区/文件内容。读取出的设备私有数据
  不得提交到仓库或公开 artifact。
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
6. **自动复位接受回到 Android 或 Recovery**。如需验证自动复位，核对内核复位
   见证、实际返回状态、人工干预记录和 HFSX/ring 后检。Recovery 是取日志的便利
   入口，不是额外成功条件，不得因为设备自行回到 Android 就判失败或要求重跑。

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

> 逐轮设备情况、证据链与预算只在 [`docs/status/chronology.md`](docs/status/chronology.md) 维护，本文件只留操作结论和不能再踩的约束。
> 专项索引：[`docs/archive/README.md`](docs/archive/README.md)（已归档的历史判决/过程文档）；当前状态 [`docs/status/STATUS.md`](docs/status/STATUS.md)；唯一编年史 [`docs/status/chronology.md`](docs/status/chronology.md)。

- **音频**：参考 MarbleAudio 栈已出声（boot345–357，见编年史 12-09 晚）；不得乱调增益，扬声器与听筒必须各自 topology/profile/安全门。当前待办：双扬声器分别处理。旧 HAL/IOAudio2 的 `DATA_BUFFER`/`EOS_RENDERED`/SMMU 判决已归档（`docs/archive/audio/`），不要再当现行探针。
- **触感**：输出侧与按键/开机震动已解决；UIKit / CoreHaptics 仍被 `backboardd` 的用户态 gate 拦下。不得用坐标 / selector / 内核定时器模拟脉冲。
- **GPU / Metal**：NativeMetal v2 ABI 已真机跑通（12-21）并固化为补丁 `0402`（未推、未跑 CI）；周期性 SMMU context fault 未修。旧 XNU 8796 GPU 线仍冻结（不碰 `kgsl-smmu` 的 CB 页）；不整仓覆盖 FoXLinne；旧 M0/M1 结论/预算见归档 `docs/archive/metal/metal-m0-2026-12-08.md`。
- **Wi-Fi**：底层 0389 已通（扫描→WPA2→DHCP→ARP）；UI 契约未补（`en0 caps=0`、type-0 selector 未实现），见 `docs/handoff/wifi-ui-contract-0389.md`。没有端点 marker 不进 DMA；没有 owner 授权不放 BME；不照抄参考机 bank/slot；MMIO 回读成功不等于可以放开 DMA。
- **基带**：0415–0416 已实测 PAS4 30 段加载/AUTH、SMP2P phase 3 `slave-kernel=0x6`、GLINK/QRTR HELLO、两条 SERVREG 目录应答，以及 0416 `MP_ASSIGN`（动态 `0xa8e20000 + 0x280000` 授权 HLOS 3 + MSS_MSA 15 RW，`x0=x1=x2=0`，预算 16/500）。RMTFS/QMI、DMS/UIM/NAS、SIM、射频、注册与数据面未开始；GLINK 曾见 1 个未知 OPEN（名未打印）。`0xf5000000` 仅是旧轮静态地址，现行走动态低地址 handoff。
- **存储**：root 镜像在 userdata 尾部；`f2fs` 没有缩小，GPT 没有改。研究机日常仍开 Android，写满会覆盖尾部 root；开机前重读 HFS+ 卷头签名与 free 块数，被覆盖就重新分块写尾部。

## 6. 环境与工具

### 外部参考资料（先查再逆向）

- [TheAppleWiki: IOAudio2Device](https://theapplewiki.com/wiki/Dev:IOAudio2Device)：IOAudio2 的 selector 表、内存布局与通知结构。先查 Wiki 再反汇编 kernelcache（去符号，`nm` 拿不到 IOAudio2 符号）。
- 其他 kext 同类页面先搜 [TheAppleWiki Dev](https://theapplewiki.com/wiki/Dev:)。
- 例（2026-12-12）：mediaserverd 反复调 selector 6 = `setStreamActive(streamId, active)`；缓冲区映射 `0x10000000 + streamId`。

### CI / GitHub / 网络

- GitHub HTTPS/网页/API 经常故障；SSH 推送通常可用；无 `gh` CLI。
- CI 仅在 push 到 `main` 且改动含 `xnu/patches/**` 或 workflow 时触发。
- `Job is waiting for a hosted runner to come online` = 作业未进入 Build；此时 Release 摘要和 `build-error.txt` 都不变，必须看日志。本地 `ci_replay.sh` / stub 编译 / marker 回查都通过时重跑即可，不要改代码。
- 结果按 Release 资产名核对；`fetch_kernel.sh` 摘要按资产名配对。Wi-Fi 候选用 [`scripts/build_wifi_dxb.sh`](scripts/build_wifi_dxb.sh)；含固件的内核/对象不上传公共 artifact / Release。
- 下载 kernel 用断点续传循环到完整；不要循环轮询 Actions API。
- Android 侧可用：regulator、`/proc/asound/pcm`、regmap 列表等只读接口；debugfs 未挂、kprobe 不可用、无 `/dev/mem`、`clk_summary` 为空。

### 本地完整构建（推之前先过；与 CI 同款 dxb）

目录 `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10`，脚本 `.workbuddy/tmp/{setup_local_dxb,build_local,verify_local}.sh`。四个坑：

1. 仓库 `KDK_13.5_22G74.dmg` 是坏的（111 MB，`hdiutil` 报 no mountable filesystem）。真包 0.66 GB、单连接 ~250 KB/s，需 16 路 ranged 并发；`pkgutil --expand-full` 后 **KDKROOT 指向 `KDK.pkg/Payload`**（含 `System/Library/{Extensions,Kernels,KernelSupport}`），不必 sudo 装 `/Library`。
2. dxb 的 `get_xnu()` 只从 GitHub 全量 clone：先用本地 `test-xnu-clone`（tag `xnu-8796.141.3`）`git clone --local` 成 `dxb/xnu`，否则单线程要几小时。
3. 源码树每轮必须干净：已有 `bsd/pthread/marble_libpthread` 会让 `0019-stage-libpthread.sh` 以 “refusing to overwrite existing provider” 失败。
4. 构建会一次删 60 个生成文件，触发 CLI safe-delete bulk 门（阈值 50）而静默失败：脚本里 `unset CODEBUDDY_SAFE_DELETE_BULK_STATE_DIR` 并把 `.../shim/safe-bin` 移出 PATH，或先关删除保护。

### 临时 XNU 源树回收

- 源树是可重建工作副本，不是档案。结论以 `xnu/patches/` 可重放补丁、`verify/`、`logs/` 和保留产物为准；新构建落盘后可删已核实可重建的旧树/对象目录。
- 删前逐项收证据，不能只看目录名或构建失败就推定可删：
  1. 记录唯一目标的绝对路径、轮次、`du -sh`；禁止从不确定目录递归删模糊 `xnu`，不得扩大到 workspace、DXB 根、`refs/`、`vendor/`、`work/archive/`、补丁仓库。主 worktree（`.git` 在其中）不得直接删：先迁移/克隆并验证 linked worktree 可用；普通 linked worktree 用 `git worktree` 命令移除，不手删共享 `.git`。
  2. 检查 `git status --short --branch --untracked-files=all`、staged/unstaged diff、未跟踪与忽略文件、树独有且未存到其他 ref 的 commit。日志/内核/镜像/固件/对象/判据/测试结果不是普通缓存；用户改动或用途不明先停下核对。
  3. 确认代码变化已进版本化补丁/commit；在干净树从基线 `git apply --check -p1` 重放比对；确认二进制产物、校验和、日志、判据、静态/设备预检、结果文档已存证。
  4. 先建并验证替代树（上游 revision、补丁顺序、本地依赖明确），再删逐项列出的旧目标；不删唯一可重建依据或唯一证据；未提交/未跟踪/忽略/无法解释的先保存或问用户。

## 7. 目录与产物

```text
.github/workflows/xnu.yml       CI：构建 XNU、marker 门、发布 kernel-latest
xnu/patches/                    XNU 的全部移植补丁（按编号排序）
shim/                           RAM-only 引导 shim（AArch64 裸机 + boot.img v4）
scripts/                        取内核 / 打包 / 启动 / 拉日志 / Wi-Fi 构建
docs/status/chronology.md              唯一编年史
docs/status/STATUS.md                  当前状态
docs/handoff/START-HERE.md              当前验证过的配方
docs/archive/README.md                  已归档历史文档索引（旧音频/GPU/Wi-Fi/状态快照）
docs/handoff/wifi-ui-contract-0389.md   Wi-Fi UI 契约当前交接
docs/reference/haptics-abi-2026-10-30.md  触感 ABI 与当前 gate
docs/reference/required-assets.md        自备文件与许可
docs/traces/                    原始抓包与解析方法
work/chain-tree/                常驻重建树
work/archive/                   本地档案（不进公开仓库）
```
