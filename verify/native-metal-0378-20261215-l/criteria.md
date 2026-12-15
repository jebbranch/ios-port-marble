# 0378 L · USB 配置偏好与 90 分钟操作窗口

2026-12-15 台北时间。对照为 [0377 K](../native-metal-0377-20261215-k/result.md)。用户授权对指定 marble
执行一次 RAM 启动，要求保留自动复位并留出至少约一小时。守护进程可能发起信任流程，启动交接后停止轮询，
等操作者通知。禁止自动配对、代确认信任、重复启动和刷写分区。

## 本地证据

- `4eea2e8` 含 0378 补丁及测试。标准 `9cd648e..4a9d87e` 和实机 `0f17be1..8c131e8` 仅改同一头文件，
  12 个 hunk，70 行新增、8 行删除。纯净重放、标准和实机逐字节相同。保留 K 的 94 B 配置描述符，
  `c0/45` 从唯一配置派生 `05 00 00 00`，协议 2 的单字节日志等级不再限定为 7。
- 标准和实机 USB 通过 `-Werror` 语法检查、ASan、UBSan。覆盖配置查询、VERSION 2.8、等级 0–7、
  长度错误、非目标端口、连接中重查偏好、重连、跨复位统计和无新增日志时的写入抑制。
  休眠、framebuffer、GPU 诊断回归通过。增量编译、链接和安装完成，保留已有 C99 声明顺序告警。
- `f85eeb7` 固定 0378 计时配置。raw 19798360 B，`fd1549f3e11d1b66e3d8d7354a76b07b5fc72bab45238f969e8dc04d88798ccd`。
  仅 `0x57f388` 的 CNTP_CTL 改为 NOP，`59292a42cc66b190cc0f151f64aff28042fcd8fae9be932d0e8be15132609d19`。
  两套独立预链接一致，391107 条、未解析 0。`prelink.rel` 为 `a9caf554c4a290c0ab5514fa5b2b45c9f64df8a2198058e93432550a06416e79`。
  独立 RAMDisk 与镜像内数据相同，95541484 B，`85bd63634787d488143ff941670a77c37a5fb74195b6ea008be3c272bcc5b2e5`。
- `native-metal-0378-20261215-l.img` 为 126394368 B，SHA-256 `27a842140554d6df2a830d6cfb7eea7d61475e3448446229bbccf49d9212e329`。
  镜像身份 `marbletime=1797298048`。586 B，保留 `marbleusb=3`、120 Hz、八核、原用户态、`marbleamp=0`、
  `marblelisten=0` 和 `marblebufs=30`。省略 `marblebringup=0`，已核其默认值为 0。10 个内核段、37 项文件、
  三份签名和七条 K/L 完整标记均通过。K 正对照通过。错误 USB 模式、时间、内核、重定位表、频率、音幅、
  缺失标记、无复位、90 秒及 15 分钟等待样本都被拒绝。
- `marblereboot=1 marbleadspdelay=5400000`。用目标源码的 `sa_wait`、deadline 和 ARM 时间转换逻辑测试，
  19.2 MHz 下为 103680000000 ticks。计时从内核 ADSP 线程启动算起，等待后 Q6 正常启动才会到达既有
  `g_gpu_maybe_reset()` 路径。系统休眠或挂起会影响实际复位时刻。与 K 相比 Q6 也延后，不凭前 96 秒
  的端口稳定性认定已修复 Q6 前后的重连。Recovery 只读预检 HX 4096 B、空闲 394898 块，旧 ring 334981 B、seq 203。

```sh
python3 -I tools/test_usb_mux.py --source "$XNU_SOURCE"
python3 -I tools/verify_native_metal.py images/native-metal-0378-20261215-l.img 1797298048 \
  --kernel 0378 --base out/native-metal-0378-20261215-l --fb-hz 120
```

## 操作者通知后核验

1. 同端口 iPhone 配置 5、usbmuxd 是否仍出现 `SetConfiguration` 错误、USB 目标能否稳定列出。
   用 `lockdown_probe.py` 的 USB 精确匹配和只读查询，区分 62078 连接、QueryType 和三个版本字段。
   实际信任弹框、助手识别和服务权限按各自证据记录。
2. 回 Recovery 后核有效窗口和 `marbletime=1797298048`。保留完整启动参数时逐字核对。4 MiB 若已环绕，
   检查 RUN1 身份、延时和计数，注明开头丢失。无身份或身份冲突不归因。核对 PREF1 各字段、VERSION、
   setup、loopback-connected、service-reply、refused、reset。回复计数只表示首段数据进入发送队列。
3. 单列手动结束与自动复位。只有对应身份的 `MARBLE GPU: PSCI SYSTEM_RESET` 才判既有自动复位路径到达。
