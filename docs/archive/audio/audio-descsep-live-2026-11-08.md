# 0289 描述符隔离：构建与真机对照记录（2026-11-08）

## 授权与目标

用户要求：“请你直接展开工作，推送触发构建，然后继续测试”。
本轮提交/推送 0289，验证完整构建产物，再做 **marbledescsep=0 / 1** 两次音频 RAM-only 对照。
事前判据已经写入 `audio-closeout.md` 的“2026-11-08：0289 描述符隔离对照，第 65/66 枪事前判据”。
不启动 B1 去 AW、EOS 新实验、格式配置、GPU 或其他子系统；不增大既有音幅/长度。

预算起点 64/120，**两次开机均已完成，当前 66/120**。本轮两枪止损已到，没有再开 B1/EOS/格式第三枪。

**执行结果：第65/66两轮全部事前日志门通过，隔离组实际 off=0x4000；原两轮未留意的听感仍为未知。随后免费重放 R1 也通过全部门，用户明确报告“没听到”，成为隔离生效后仍无声的有效负读数。**

## 1. 构建状态

- 补丁：`xnu/patches/0289-marble-separate-graph-descriptor.patch`，1 hunk / +22 行。
- 基线：chain-tree `ccb174f075f3cc328473136ee69f31bcb9a40df4`（已落 0288）。
- 新 marker：`MARBLE MARK: descsep v1 on=%d off=%#x len=%u`。
- 本轮重跑：12 项 host 回归通过；`-Wall -Wextra -Wformat=2 -Werror -fsyntax-only` 通过；补丁等于 0288 完整基线 diff。
- 链树已提交为 `7d24fbc`（`audio/0289-descsep`）；本轮 `ci_replay.sh`：**applied=230 / skip=49，post-image==链树 HEAD**。证据：`verify/ci-replay-0289-2026-11-08.log`。
- 先前 ASan/UBSan 与逐字节隔离对照记录保留在 `verify/audio-descsep-2026-11-07/`，未冒充为本轮重跑。
- `fetch_kernel.sh` 的下载数据解析使用 `python3 -I`；下载目录与自写脚本隔离。
- **已推送**：`6f72bdcab4313aaf5d744b4a49bcefc0d45f1a0b` → `origin/main`；推送后左右计数 `0 0`，仅指定文件入库，没有加入历史未跟踪日志或二进制。
- **新构建产物已取回并过门**：raw SHA256 `ce969727ba39e6acb2710d124e1a1ed2cf1c8355014123ca4d22bddfa812d329` 与 release 对应资产摘要相等；17,548,216 B。
- CNTP raw 恰 1 处 `0x4aa348`，已改 NOP；修后 SHA256 `bdb90910f206c9b12c3b2bc5021825a8cc8310c93967ce234d40e7f9bb4a0fe8`，未修指令计数 0。
- `descsep v1` 完整格式串、`dcnv v2`、`rxall v1`、`noaw v1` 各 1；保存于 `out/fetch-0289-6f72bdc/`，不会误用旧的默认 out/kernel.adsp。
- 实测目标设备电量 97%，设备名 marble，sys.boot_completed=1；没有其他可达会话抢设备。
- 新增 image/ring 打分器的 **10 项合成正/负对照通过**，能拒绝缺失 marker、旧 marbletime、回落图、EOS 混入和缺失 witness。
- 下载日志：`logs/fetch-0289-6f72bdc.log`。两张镜像事前门通过后，**第 65/66 枪均已完成并正常复位**。
- 控制镜像：`images/d0-descsep-control-0289.img`，SHA256 `669bacf29732772846d4ab5591b8e6e342f035b419c0ae25ef71b80b202ca9b0`，marbletime=1794069367。
- 隔离镜像：`images/d1-descsep-isolated-0289-paired.img`，SHA256 `1cfad91ff6e01e56badceee8ed9e6b28d34d294aae9fc4136fade4e638295d5b`，marbletime=1794069467。
- 两张真实内嵌 cmdline 均 **582 B**、唯一 marbletime、所有参数值完整；忽略 marbletime/descsep 后参数逐字相同。
- 原始两次打包只有 ADT 的 64 B random-seed 在参数外不同（63 字节实际不同），不是“全包一致”。在开机前发现并排除这项混淆：隔离镜像从已验证控制镜像派生，仅替换原有 608 B cmdline 字段，复用同一 ADT seed/kernel/firmware/boot header。**最终整张镜像在 cmdline 字段以外逐字节相等。** 原始带不同 seed 的隔离镜像保留，未使用、未计入开机。
- 事前镜像验证与配对证据：`verify/d0-descsep-control-0289-image.json`、`verify/d1-descsep-isolated-0289-image.json`、`verify/descsep-pair-0289-before-boot.json`。

## 2. 已执行的对照

两张镜像均为单核，采用同一 0289 内核与相同参数，只改变 descsep 值和独立身份 marbletime。
两轮均不发 EOS；真实 cmdline 均实测 582 B。

| 项 | 第 65 枪：d0-descsep-control-0289 | 第 66 枪：d1-descsep-isolated-0289 |
|---|---|---|
| marbledescsep | 0 | 1 |
| 图描述符 offset | 0 | 0x4000 |
| 图正文 | 856 B DEC/CNV | 相同 |
| 音幅/提交数 | marblevol=16 / marblebufs=120 | 相同 |
| 当前状态 | **已开，全部日志门通过** | **已开，全部日志门通过** |
| 听感 | 未取得，不判 | 未取得，不判 |

判读使用每张镜像自己的 cmdline/marbletime 与 ring raw total，排除回落图、旧日志及未执行分支。

## 3. 配对结果（真实 ring，不是 mock）

| 观察 | 控制组（65） | 隔离组（66） |
|---|---|---|
| marbletime | 1794069367 | 1794069467 |
| 有效窗口 total / 解码字节 | 99545 / 99545 | 99202 / 99202 |
| graph_open/dec-cnv | 1 次，status=0 | 1 次，status=0 |
| graph_start | status=0 | status=0 |
| 描述符 witness | 门=0，0 行（符合事前定义） | 恰 1 行 on=1 off=0x4000 len=856 |
| tone / DATA_BUFFER_DONE | 120 / 121 | 120 / 121 |
| dblat min/avg/max ms | 5 / 8 / 10 | 5 / 8 / 10 |
| timeout | 0 | 0 |
| rxall op 分布 | 121 DONE + 9 basic + 5 PRM + 1 SPF + 1 MAP | 完全相同 |
| 回落图 / EOS 发送 | 0 / 0 | 0 / 0 |
| 正常收尾 / panic | done + PSCI_RESET / 0 | done + PSCI_RESET / 0 |
| 听感 | 用户未报告，未知 | 用户未报告，未知 |

**判决：隔离在本机实际执行、OOB open 接受新 offset，并没有破坏已知控制面或提交/ACK 路径。**
结合真实函数 host 字节测试，AP 侧“图描述符覆盖 PCM A”的写入路径已得到隔离；没有真机逐 buffer 内存读回或渲染证据，不能将其扩大为“所有样本实际到了功放”。
更不能因为未收到听感就写“仍无声”。

原始文本：`logs/ring-d0-descsep-control-0289.txt`、`logs/ring-d1-descsep-isolated-0289.txt`；raw 保留在本地 `logs/raw/`。
独立打分：`verify/d0-descsep-control-0289-result.json`、`verify/d1-descsep-isolated-0289-result.json`；配对摘要 `verify/descsep-pair-0289-verdict.json`。
发布前另查到全局 Git autocrlf=input 会把两个原始窗口各删去 245 个 CR 字节，导致仓库文本不再等于 raw total。已给这两个文件单独设置 `.gitattributes -text` 保留原字节，重新入库并比较 Git blob 与本地窗口完全相同；没有修剪日志内容或改变判读。

设备两次都自己复位回 Android，最后 sys.boot_completed=1、电量 98%；没有软件救机操作。
默认 `out/kernel.adsp` 已更新为验证过的 0289（bdb90910…）；旧 0288 保留在 `out/kernel.0288-before-descsep.adsp`，没有丢失原对照产物。

## 4. 等待期间的零开机新事实：EOS 厂商包确认 28 B

见 [audio-eos-wire-2026-11-08.md](audio-eos-wire-2026-11-08.md)。本地 `libar-gsl.so` 与设备原位 SHA256 相同，真实 EOS 分配 payload_size=4、OOB=0、force_inband=1，policy 在 GPR payload 首字；日志固定记录 28 B，原 packet 直接 async_send。
这收窄了先前 GSL 28 B / Linux 44 B 的冲突：**本机厂商路径确认是 28 B，旧 XNU EOS 发 44 B 与其不一致**。
未改 EOS 代码、未开第三枪；旧“无 EOS 事件意味着 AP 原因全排除”的解释撤回，原始零事件观测仍保留。

## 5. R1 免费重复听测（2026-11-08，事前记录）

用户说明前轮没有留意，明确要求再听一次且不计预算，然后重试 push。
R1 只重放隔离组，除 marbletime 更新外镜像与第 66 枪完全相同；不改音量、长度、图、EOS 或 GPU。
镜像 `images/r1-descsep-listen-free-0289.img`，SHA256 `2fb4216f0178dc90b9d864c2d5fbc4e5f3a719f314d9136404eeec716f3884c7`，marbletime=1794104883，真实 cmdline=582 B，image gate 通过。
事前判据在 `audio-closeout.md` R1 小节；image manifest 为 `verify/r1-descsep-listen-free-0289-image.json`。
本次预算扣除=0，前后均 **66/120**；仍记录一次真实开机，不能删掉流水或把未留意写成无声。
状态：**已完成一次免费重放，所有日志门通过**。marbletime=1794104883、raw total/解码=100838/100838；descsep on=1 off=0x4000 len=856，唯一 dec-cnv 图、open/start=0、120 tone/121 DONE、dblat 5/8/10 ms timeout=0；无回落/无EOS/无panic，done+PSCI_RESET 正常。
设备回 Android，末次电量98%、boot_completed=1；只执行一次，没有再放第二次。预算扣除=0，仍66/120。
独立结果：`verify/r1-descsep-listen-free-0289-result.json`；原始文本：`logs/ring-r1-descsep-listen-free-0289.txt`，由 -text 保留原字节。
前轮“没有注意到”明确保留为未知；**用户已对本轮 R1 明确反馈“没听到”**。
R1 的身份、路径、120 帧/121 DONE 和安全收尾门都成立，因此这是**隔离生效后仍无声的有效负读数**。结论只收窄为：描述符污染是已修正的 AP 缺陷，但单独隔离仍不足以出声；不能据此推定 DSP 已渲染、功放损坏或图资产一定缺失。
人类观测另存 `verify/r1-descsep-listen-free-0289-hearing.json`，不把旧两轮未知的听感倒填为无声。此次只登记反馈，没有新开机，预算仍66/120。
听测结束后原有 SSH 推送恢复成功，R1 结果提交 **574dc6d6774521db6ab2a6539782470fbd26e4b7** 连同此前全部滞留提交已到 origin/main；`ls-remote` 的 main 与本地 HEAD 相同，左右计数 **0 0**。本次同步没有改 patches/workflow，不触发新的内核构建。
