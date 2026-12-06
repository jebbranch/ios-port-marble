# Wi-Fi 站点守护进程：接手指南（2026-12-05 19:45）

> 目的：换一个会话也能从这一页继续。历史推理在 `verify/*/result.md` 与 git 提交里，
> 这里只留**当前事实**、**已验证的结论**、**下一步**。

## 2026-12-06 00:10 最新状态（先读这一段）

预算上限已由操作者提到 **300**（Wi-Fi + GPU 共用），已用 **111/300**，下一次是 **#112**。

- **链路层已经通了**：boot109（`#342`，`marbletime=1796484129`）WPA2 `join result=0`，
  DHCP ACK `192.168.179.247` + `dns=192.168.179.230`，`configd en0 add address`、默认路由、
  双向 ARP 都成功。canary `previous=1 next=2` 证明 HFS 写入跨开机持久化。
- **卡在 SystemConfiguration 绑定**：设置 → Wi-Fi → (i) 的 IPv4/DNS/路由器全空。
  boot109 的 `launchd.log` 里 `configd[37]`、`apsd[101]`、`mDNSResponder[135]`、
  `UserEventAgent[25]` 全部 `failed lookup: name = com.apple.wifi.manager, error = 3`。
  wifid 的 entitlement 允许 `mach-register.global-name = com.apple.wifi.manager`，
  所以优先怀疑 **wifid 注册/发现时序**，不是 DHCP/DNS。
- **keychain 仍为空**：`/private/var/Keychains/keychain-2.db` checkpoint 后 `genp=0/inet=0`；
  密码保存问题暂时挂起。
- **探针输出已修**：boot109 ring 没有 `MARBLE NETPROBE`，因为长驻 `sweetwpa` 的 stdout 全缓冲。
  `#343` 已加 `setvbuf` + `/usr/libexec/.marblenetprobe` 文件落盘；`#343` 已取消，
  `#344`（`a1ae30f`，run `47537125024`）已成功，并加了 `getifaddrs()` 与
  `bootstrap_look_up("com.apple.wifi.manager"/"com.apple.wifi-xpc")`。
  #110 镜像 `images/shim-iosroot-adsp-344.img`（SHA-256 `e37ebc4a…`，
  `marbletime=1796486202`）已备好，下一次开机读 `/usr/libexec/.marblenetprobe`，
  不再依赖 ring。
- **boot110 结果**：`/usr/libexec/.marblenetprobe` 里 8 轮 `getifaddrs` 只见 `lo0`/`ue0`，
  **没有 en0**；`bootstrap_look_up` 对 `com.apple.wifi.manager` 与 `com.apple.wifi-xpc`
  都返回 `0x10000003`。截图显示 **IPv6 有 2 地址 + 路由器 `fe80::2cbb…`**，
  IPv4/DNS/路由器仍空 ⇒ 探针在 system namespace，en0 在用户/501；当前缺口是
  **IPv4 DHCP lease 没进用户侧 SC**，不是链路/DHCP。
- **boot111 决定性的用户测试**：在 设置 → Wi-Fi → CMCC-EDU → 配置 DNS 手动加两个 IPv4 DNS 后，
  **Safari 打开百度并显示“百度一下，你就知道”，HTTPS/SSL 通过**。说明扫描/关联/WPA2/DHCP/IPv4
  路由/ARP 都正常，唯一实际缺口是 DNS 下发；设置页 IPv4/网关空白是 SystemConfiguration 显示问题。
- 手动 DNS **没有**写进 `preferences.plist`（Wi-Fi 服务仍 `DNS: {}`），下次开机大概率要重填。
  下一步收尾：自动下发/持久化 DNS（或修 `com.apple.wifi.manager` 让 configd 正常绑定），
  以及设置页显示；功能上 Wi-Fi 已可用，主线转 GPU。
- **GPU（2026-12-06 01:35）**：GMU 层已作为 `iokit/Kernel/arm/MarbleGpu/` 接进内核
  （patch `0312`），`marblegpu=2` 才启动；GMU 固件走 MARBLEFW1 RAMDisk。CI #349
  （run `47546496892`）全绿。镜像 `images/shim-iosroot-adsp-349-gpu.img`
  （SHA-256 `3c15d7f9…`）已备好，第 112 次开机只验证 GMU/HFI/GX checkpoint。
  Wi-Fi 配方不变。

## 0. 红线（先读）

`../AGENTS.md`：只允许 `fastboot boot`（纯 RAM 运行），不刷分区/不改 GPT，不开 GPU，
开机前本地门 + 判据先 commit，一次开机一个会话，**开机预算 300 次**。

## 1. 账本

- 预算由操作者上调为 **300**（Wi-Fi + GPU 共用）；已用 **111/300**，下一次是 **#112**。
- **已打通**：第 106 次开机（`#339`）开放与 WPA2-PSK 都在真机连上，`result=0` + DHCP；
  第 109 次（`#342`）确认 DHCP/DNS/默认路由/ARP 都在，卡在 SC 绑定。
- 最近一次：`#342`（`marbletime=1796484129`）——DHCP `192.168.179.247`、DNS
  `192.168.179.230`、地址/路由/ARP 全通，但设置页 IPv4/DNS/路由器为空。
- 正在编：`#344`（run `47537125024`，commit `a1ae30f`）已成功；镜像
  `images/shim-iosroot-adsp-344.img` 已备好。
- 设备 `2aa26095` / `marble`，当前在 TWRP(recovery)。

## 2. 这条线在做什么

iOS 16 用户态里没有进程会连 `org.unixnu.wifi.control`，所以 join（尤其 WPA2 四次握手）
必须由一个用户态守护进程做。守护进程 = `vendor/foxlinne-wifi/Ath12kWifi` 里那套
wpa_supplicant 2.12 + `driver_sheng.c`（已编译并用 ad-hoc 签名，见下）。

已证明可用的部分（不要重做）：

| 结论 | 证据 |
|---|---|
| 内核侧开放网络 join 曾经完全通（assoc → SET_PORT → DHCP → ARP 双向） | boot95/96 result |
| `launchd` **不读** `/System/Library/LaunchDaemons`，任务表来自**签名缓存** `/System/Library/xpc/launchd.plist`，由 `launchd_cache_loader` 在校验后送入 | boot98 ring `exec launchd_cache_loader` / `cdhash … is trusted` |
| 替换 `/usr/libexec/launchd_cache_loader` 会被**按签名身份**校验：用 `-i com.apple.launchd_cache_loader` 重签后**被接受** | boot99 panic（默认身份）vs boot101 `exec launchd_cache_loader` 成功 |
| boot task **不能先 fork** 再 exec loader：会 `abort: launchd port not valid`；改用 `posix_spawn` 后 `Found valid port: 2563 Valid: 1` | boot101 vs boot102 |
| 我们自己的二进制**能 exec**（`cs_enforcement_disable=1` 足够，不需要动 AMFI） | boot101/102 `exec sweetwpa` |
| 守护进程必须给 `-c <配置文件>`，否则打印 usage 退出 | boot101 usage 文本 |
| 守护进程的配置必须是该构建**编译进去**的字段（`update_config` 不存在，未知字段=解析失败） | boot104 `Line 5: unknown global field` |
| 驱动接口名固定 `en0`；`-i wlan0` 会让 `sheng_init` 静默返回 NULL | boot105 result |
| **已解决**：第 106 轮连上真机热点（开放 + WPA2-PSK），见 `verify/wifi-join-boot106-plan/result.md` | boot106 ring |

## 3. 当前机制（已经写进代码）

- `xnu/patches/0308-marble-wpa-service-install.patch`：在 `bsd_init` 里（`marble_patch_ios_cache()`
  开头，root 已挂载、launchd 未起）写四个文件：
  - `/usr/libexec/sweetwpa`（守护进程，0755）
  - `/usr/libexec/sweetwpa.conf`（配置文件，0644）
  - `/System/Library/LaunchDaemons/org.sweet.sweetwpa.plist`（当前机制用不到，保留）
  - `/usr/libexec/launchd_cache_loader`（shim；原文件先备份成 `.real`，0755）
  - `sweetwpa=0` → 只把 `.real` 覆盖回 loader，不做其它事（**唯一的还原手段**，boot100 验证过）
- `vendor/foxlinne-wifi/Ath12kWifi/userspace/nw_station_shim.c`：shim 本体。带 `--supervise`
  时是 supervisor（`setsid` + 每 3 秒 `exec sweetwpa`）；不带时先 `posix_spawn` 自己
  （stdio 接 `/dev/console`），再 `exec` `.real` 把启动流程交回去。
- 负载二进制（提交进仓库，按 `blob:` 清单行嵌入内核）：
  - `src/nw_supplicant_ios.bin` 778,528 B（arm64/minos16.0/仅 libSystem/ad-hoc）
  - `src/nw_station_shim_ios.bin` 68,960 B（**必须** `codesign -i com.apple.launchd_cache_loader`）
- 让位逻辑：`nw_wpa_is_staged()` 为真时内核不再接 JOIN_REQUEST、不发 deauth、
  `net-if-up` 不占控制端口（打 `self-scan-yield`）。端口**只能挂一个客户端**。

## 4. 下一步（#110）

启动 `images/shim-iosroot-adsp-344.img`，连 CMCC-EDU 等 30–60 秒，回 TWRP，读
`/usr/libexec/.marblenetprobe`。它会给 `getifaddrs` 的 en0 地址，以及
`bootstrap_look_up` 对 `com.apple.wifi.manager` / `com.apple.wifi-xpc` 的返回。
如果地址在、`wifi.manager` 查不到，就在 join/DHCP 后重启 configd，或修 wifid 的注册时序。

## 5. 命令速查

```bash
# 取产物（自动把 CNTP_CTL_EL0 打成 NOP）
bash scripts/fetch_wifi_kernel.sh <run_id>
# 打包（KEEPALIVE 交互轮）
D22AP_ADT=.../d22ap.adt ADSP_FW_DIR=.../adsp-fw \
  KERNEL=out/kernel.wifi.adsp KEEPALIVE=1 CPUS=8 bash scripts/mkimage.sh \
  marblewifi=3 marblewifitouch=1 marblewifinet=1 marblewifireside=0 \
  marblewifimhi=30 marblewifidrv=6 marblehap=0 marblegpu=0 marbleadsp=0 \
  marblebatt=0 marbleglink=0 marble_touch=1 marbletouch=0
# 还原用：同样的命令末尾加 sweetwpa=0
bash scripts/boot_interactive.sh images/shim-iosroot-adsp.img
SERIAL=2aa26095 bash scripts/pull_logs.sh <label>
```

触发 CI（Keychain 里的 token + 本机代理）：

```bash
TOKEN=$(printf 'protocol=https\nhost=github.com\n\n' | git credential fill 2>/dev/null | sed -n 's/^password=//p')
curl -s -o /dev/null -w '%{http_code}\n' -x http://127.0.0.1:7890 -X POST \
  -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/jebbranch/ios-port-marble/actions/workflows/xnu.yml/dispatches \
  -d '{"ref":"audio/0290-ampguard","inputs":{"build_label":"<N>"}}'
```

## 6. 本地门（每次提交前跑）

| 脚本 | 抓什么 |
|---|---|
| `tools/check_xnu_api.py` | 补丁里用到的 `v_*`/`va_*` 成员与 `VATTR_*` 字段是否存在（拉真 XNU 8796 头文件，缓存 `out/xnu-headers/`） |
| `tools/test_wifi_wpa_service_host.py` | 两个负载的字节数/入口/job plist |
| `tools/test_wifi_join_host.py` | 内核 join 状态机 14 场景 |
| `git apply` + 逐字节比对 | `0308` 能干净打进 chain-tree 的 `marble_ufs.c` |

## 7. 提交约定

- 构建计数在 `.github/workflows/xnu.yml` 的 `build_label`（当前 336）。
- commit message 里**不写**那份上游实现的名字；代码里的来源与许可证注释保持原样。
