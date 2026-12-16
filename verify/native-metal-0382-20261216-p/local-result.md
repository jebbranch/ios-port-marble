# 0382 P 本地结果

2026-12-16。本轮没有设备操作，没有新增启动；USB 查询、H2 实际收发与信任提示均未实测。

## 已完成

[审计及实现说明](../../docs/handoff/lockdown-ipc-0382-audit.md) 记录源码边界、失败修正和测试。
构建树 `5c5f3034cb79eb8a5de7af55484edffcfb4c9424`，补丁基线 `45a4752`。
仓库 `122cb66` 已提交诊断补丁、CI 标记、解析器、主机测试及审计说明。
标准 XNU 链和干净构建基线都通过 check/apply/字节比较、实际代码的严格 stub、ASan/UBSan。
LD1 正常链路的 C 输出送入解析器后，五项收发计数全部为 1；该结果是合成输入，不是手机服务结果。
原有 USB standard/unified、SMP2、launchd 生命周期工具、PE/m1 与原 O 镜像 checker 回归通过。

完整 XNU 编译链接成功。最终构建日志为本地 `logs/build-audio-hang/kernel-build.log`，
新增 `marble_lddiag.c` 无警告。既有全树警告未作为本次修复范围。CI marker 列表同步加入全部八条 LD1 格式串。

## 产物身份

| 产物或检查 | 本地结果 |
|---|---|
| 原始内核 | 19837608 B；`5f4decfdad8edf1fb1b59d338bf306a67696b68cbd35c96c7ea71f42a91e26cc` |
| CNTP_CTL | 原始内核恰好一处，偏移 `0x580388`；仅该四字节替换为 NOP。 |
| NOP 后内核 | `fecb03884a74502df281a7b0cf493df2f443558ed25646b62b4dd0000ec869b1` |
| 镜像 | `images/native-metal-0382-20261216-p.img`，126418944 B；`2a1ca6174e9b4a7e3cdc0b2039245e3b0985cf82cc381119716cf4f493e9f4e5` |
| 启动身份与参数 | `1797416673`，509 B，距 590 B 上限剩余 81 B。相对 O 的 cmdline 前缀仅增加 `marblelddiag=1`。 |
| 预链接 | 391107 项，未解析 0；独立重建两次，三文件逐字节相同。 |
| RAMDisk | 37 文件、95541484 B；独立打包与镜像中完整 RAMDisk 逐字节相同。SHA-256 `dcec0edbb0fbf0aab26322fdb257586a1ed8a0b872de626c3af9d2c5f42e642c`。 |
| 镜像核验 | 10 个内核段逐字节匹配、CFG1/11 SMP2/8 LD1 格式串唯一、所有文件匹配、自备固件内容相同、3 个签名通过。 |
| 音频与交互设置 | m1、8 核、USB=3、120 Hz、采样 lockdownd；`marblebufs=30 marbleamp=0 marblelisten=0`；`marblereboot=1 marbleadspdelay=5400000`。 |

预链接 SHA-256：

```text
prelink.bin    0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f
prelink.rel    be0b4da644bdd4a906b25b1aa6ebcacb6e6ade41b49377cf2cf31d19d92b2f98
prelink.plist  aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112
```

构建器首次封装成功，但核验子进程的 Python `-I` 没有工具目录，因导入 LD1 标记模块失败退出，
没有将未核验镜像交付到 images。已显式添加脚本目录；随后独立核验、原 O 回归均通过才将相同 SHA 的候选放入 images。
首次失败记录保留在本地，最终核验为 `out/native-metal-0382-20261216-p/verified-final.json`。
未将系统镜像、Apple/Qualcomm 固件或任何设备私密日志入库。

## 复现与后续

```sh
bash scripts/build_audio_hang_local.sh
python3 -I -B tools/test_lockdown_diag.py --source "$XNU_SOURCE" --replay
python3 -I -B tools/test_lockdown_diag_reader.py
python3 -I -B tools/test_marble_profile.py --source "$XNU_SOURCE" \
  --image images/native-metal-0381-20261215-o.img --image images/native-metal-0382-20261216-p.img
python3 -I -B tools/verify_native_metal.py images/native-metal-0382-20261216-p.img 1797416673 \
  --kernel 0382 --base out/native-metal-0382-20261216-p --fb-hz 120 --sample lockdownd
```

重新构建应先确认源码、固件和预链接与固定哈希一致；打包须选未使用的新 label，既有 P 镜像保留。
本地准备已完成。下一道门是取得设备并按[已提交判据](criteria.md)验证真实 1203/1303 链路；本文件不宣称根因已修复。
