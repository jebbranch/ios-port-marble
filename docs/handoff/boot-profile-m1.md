# 0380 在 marble 上用 `marblecfg=m1` 合并八个启动参数

2026-12-15 离线验证。两份 0380 都未启动。上次实机记录仍为 [0379 M](../../verify/native-metal-0379-20261215-m/result.md)。

| 配方 | `marblesample` | 镜像头实读字节 | 距 590 B 上限 | `marbletime` |
|---|---|---:|---:|---:|
| 0379 M | `-` | 586 | 4 | 1797304270 |
| 0380 m1 对照 | `-` | 486 | 104 | 1797311770 |
| 0380 N 采样候选 | `lockdownd` | 494 | 96 | 1797311828 |

0379 直接打开该采样会达到 594 B，打包器拒绝。0380 把 39 项缩到 32 项。两个新镜像的参数除时间和采样目标外完全相同。

## 默认值与覆盖

[0380 补丁](../../xnu/patches/0380-marble-boot-profile.patch) 只在 `ARM64_BOARD_CONFIG_MARBLE`
下为 PE 查询增加缺省值。显式参数优先，缺失的键在选中 `m1` 时再用原 XNU 解析器查表。
`PE_boot_args()`、`kern.bootargs` 和镜像头保留短字符串，直接搜索它们看不到合并项。`boot_args` 布局和 shim 不变。

| 固化项 | 含义 |
|---|---|
| `marbletouch=0 marble_touch=1` | 关闭旧 I²C 触摸，启用 SPI 触摸 |
| `marblefb_noconsole=1` | GUI 接管后隐藏屏幕控制台 |
| `marblebatt=0 marbleglink=0 marblei2c=0` | 沿用 M 的三项设备开关 |
| `ufslogsecs=1` | 维持 1 秒日志刷新间隔 |
| `sweetwpa=0` | 保留 M 的 Wi-Fi 用户态文件处理模式 |

[打包器](../../scripts/marble_profile.py) 先移除旧脚本的同名基础值，尤其是 `marblebatt=1` 和 `marbleglink=1`，
再保留与默认值不同的显式覆盖。未选择 `m1` 时保留旧配方。USB、采样、复位、音频限制、固件和用户态载荷选择仍显式传入。
默认串、选择键、CFG1 必须在内核中各出现一次。需要新默认值时另分版本，保持 `m1` 的含义稳定。

用下面的例子只预览覆盖结果，`ufslogsecs=3` 会单独出现在参数里。这里没有启用完整 NativeMetal 配方。

```sh
KERNEL=out/native-metal-0380-20261215-n/kernel.adsp bash scripts/mkimage.sh --cmdline-only marblecfg=m1 ufslogsecs=3
```

固定配方的校验器会拒绝额外覆盖。`--sample` 默认关闭，采样版仅接受 `lockdownd`。以下命令只构建镜像，`$RAW0380` 为本地构建的原始内核，标签须未被使用。

```sh
python3 -I tools/build_native_metal_fb.py "$RAW0380" native-metal-0380-control --kernel 0380 --fb-hz 120 --reboot-90m
python3 -I tools/build_native_metal_fb.py "$RAW0380" native-metal-0380-sample --kernel 0380 --fb-hz 120 --reboot-90m --sample lockdownd
```

## 离线复核

`$XNU_SOURCE` 指向重放 0380 后的 XNU 树。下列命令使用本次已生成的镜像。

```sh
python3 -I -B tools/test_marble_profile.py --source "$XNU_SOURCE" \
  --image images/native-metal-0379-20261215-m.img \
  --image images/native-metal-0380-20261215-m1.img --image images/native-metal-0380-20261215-n.img
python3 -I -B tools/test_marble_cmdline.py out/native-metal-0379-20261215-m/kernel.adsp out/native-metal-0380-20261215-n/kernel.adsp
python3 -I tools/verify_native_metal.py images/native-metal-0380-20261215-m1.img 1797311770 \
  --kernel 0380 --base out/native-metal-0380-20261215-m1 --fb-hz 120
python3 -I tools/verify_native_metal.py images/native-metal-0380-20261215-n.img 1797311828 \
  --kernel 0380 --base out/native-metal-0380-20261215-n --fb-hz 120 --sample lockdownd
```

- 从 `4233003` 生成补丁，干净副本 `git apply --check -p1`、重放及两文件逐字节比较通过。标准补丁树从 0028 重放 UFS 到 0380，保留原有 `marble_audio_probe` 与本地 `marble_audio_legacy_probe` 命名差异。
- 两棵树的 PE 和 CFG1 主机测试均通过 `-Wall -Wextra -Wformat=2 -Werror`、ASan、UBSan，覆盖数值、字符串、存在性、非目标平台和逐键覆盖。将三份镜像头交给实际解析代码，八项值与采样目标均符合预期。
- 0377、0378、0379 的完整镜像和参数前缀摘要回归通过。旧内核、不支持的版本、重复键、缺失或重复标记、互换采样目标均被拒绝。590 B 通过，591 B 拒绝，含多字节字符也按字节计。
- 最终内核 `6f0d38a` 编译链接通过。CNTP_CTL 仅一处 `0x57f388`，打包后为 NOP。两份镜像均核对 10 段、37 个 RAMDisk 文件、3 个签名和独立 prelink，391107 个重定位全部解析。USB 主机模拟测试通过。
- 新镜像各 126402560 B。除 cmdline 外两者差异位于 ADT 的 64 B 随机种子和 Android 空 cpio 的封装元数据。与 0379 对比，payload 之前仅两个长度字段增加 112 B。

| 对象 | SHA-256 |
|---|---|
| 0380 raw | `5ffe2ebfb72a0d252e90929000ee953fb46df46cc793315bfae221edef4f47b9` |
| 0380 NOP | `b8a430cb7485b7b1cab92b809e7fbf50b672f8223f7c306d55dfd4cca7fa4af7` |
| 两份 MARBLEFW | `c227a20882808a5d5173431fd1aadaba2cfc83d1886c3767e4f4889d06a0cbed` |
| 对照镜像 | `824cc50ac115f19d1af869ec8a8c609fb694deeb6b3d6a6d8d9d38423f65ffd0` |
| N 采样镜像 | `7a2dddf5c67b904e0ff54c8da7eac680145dbcc2085a927cb35f0e48e0aa1903` |

## 实机待验证

`marble_log_start` 在日志可写时直写一条 CFG1。主机测试得到的 N 预期值如下。回收后先核 `marbletime`，再对照 CFG1。

```text
MARBLE CFG1: marbletime=1797311828 cfg=m1 touch=0/1 noconsole=1 batt=0 glink=0 i2c=0 logsecs=1 wpa=0
```

CFG1 记录 PE 读值，不能证明设备初始化成功。`marble_sample_task` 仍通过 `printf` 输出最长 400 B 的缓冲区内容，
长栈能否完整进入 ring 尚未验证。下一轮实机前需检查采样日志可靠性并单独冻结判据，见 [USB 服务研究记录](usb-lockdown-20H392.md)。
