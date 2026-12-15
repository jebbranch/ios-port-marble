# USB 设备模式 bring-up 笔记（2026-12-11）

目标：在 iOS 里让手机作为 USB 设备被 Mac 看见，从而不再依赖"必须回 TWRP 才能取日志"。
本文记录**已经踩过的坑**和**容易犯的错误**，避免下次重复。

## 现状

| 项 | 状态 |
|---|---|
| 自写 DWC3 探测（`bsd/dev/marble_usb.c`） | ✅ 只用 `marbleusb=1` 读状态，不改寄存器 |
| 自写设备模式 step 2（EP0，`marbleusb=2`） | ⚠️ 代码在，但与 Apple 驱动**互斥**，见坑 6 |
| 内核里的 Apple USB 设备栈 | ❌ 没有。我们用的是 macOS xnu 源码，`AppleUSBDevice`/`IOUSBDeviceFamily` 都不在 |
| iPhone X 原版 kernelcache 里的 USB kext | ✅ 有 `AppleT8011USB`、`IOUSBDeviceFamily`、`AppleUSBDeviceMux`、`AppleEmbeddedUSB` |
| prelink 是否带 USB | ❌ 默认只带 `IOGPUFamily` 闭包（20 kext）。已支持多闭包，见下 |

## 真机匹配链（来自 Trogdor-ipadOS 的逆向笔记，与本机同一颗 T8011）

```
AppleT8011USBArbitrator   usb-complex,t8011        → AppleT8011USB
AppleT8011USBPhy          otgphyctrl,t8011         → AppleT8011USB
AppleEmbeddedUSBNub       由仲裁器发布             → AppleEmbeddedUSB
AppleNubT8011USBXHCI      usb-xhci,t8011,score 10000
```

我们的 ADT 就是 iPhone X 的，这几个 compatible 字符串都在，所以理论上仲裁器和 PHY 驱动能自己匹配上。

## 踩过的坑

### 1. `_tty_trylock` 缺失，prelink 直接拒绝生成

USB 设备闭包里有一个指针指向 `_tty_trylock`，而 macOS xnu 的 tty 层没有这个函数（iOS 专有）。
`prelink_build.py` 的规则是"每个指针都必须能解析"，于是整个 prelink 构建失败：

```
missing symbol: '_tty_trylock' at 0xfffffff006d084f8
refusing: not every pointer could be resolved
```

解决：在 `bsd/kern/tty.c` 里补一个非阻塞版本，并在 `bsd/sys/tty.h` 声明。

```c
int tty_trylock(struct tty *tp, int madef)
{
	(void)madef;
	if (tp == NULL) return EINVAL;
	return lck_mtx_try_lock(&tp->t_lock) ? 0 : EBUSY;
}
```

### 2. `--closure-of` 默认只带 GPU 闭包

`tools/prelink_build.py` 的默认根是 `com.apple.iokit.IOGPUFamily`，
所以 plist 里只有 20 个 kext，USB 一个没有。已改成支持逗号分隔的多个根：

```
--closure-of com.apple.iokit.IOGPUFamily,com.apple.driver.AppleT8011USB,com.apple.driver.AppleUSBDeviceMux
```

结果：plist 30+ kext，USB 那套进去了。

### 3. prelink 的 blob 大小不变，变的是 plist

工具是**整段搬运 prelink 区**，所以 `prelink.bin` 始终约 48 MB，不管闭包含多少 kext。
真正决定"哪些 kext 被注册"的是 `prelink.plist`。判断有没有带上某个驱动，**查 plist，不要查 bin**。

### 4a. 全量闭包会撞 `IOHIDEventService`（已实测 panic）

第一次把 `AppleT8011USB` 整条链加进 prelink，开机直接 panic：

```
OSMetaClass: Kext com.apple.iokit.IOHIDFamily class IOHIDEventService
is a duplicate; kext __kernel__ already has a class by that name.
```

我们内核里 `iokit/Kernel/arm/hid/` 手写了 `IOHIDEventService`（触摸靠它），
Apple 的 `IOHIDFamily` 被 `IOAccessoryManager → AppleOnboardSerial` 链条拖进来后同名冲突。

处理：把 `IOHIDFamily` / `IONetworkingFamily` / `IOSkywalkFamily` 加进 `DROP_BUILTIN`，
让指针解析回内核自带的实现。**注意**：这样能过启动，但会顺带把 Apple 的音频/HID
personality 挂到我们的类上，用户态音频服务会受影响——所以最终没有采用全量闭包。

### 4b. 类名冲突：`IONetworkingFamily` 会撞我们自己的 Wi-Fi 类

`iokit/Kernel/arm/MarbleWifiNet.cpp` 自己定义了 `IONetworkInterface`、`IO80211Interface`、
`IONetworkStackUserClient`，与 Apple `IONetworkingFamily` 里的同名类冲突，两边同时注册会 panic。

好消息：设备模式的闭包**不拉** `IONetworkingFamily`（实测 `AppleT8011USB`、`AppleUSBDeviceMux`、
`IOUSBDeviceFamily` 的闭包里都没有）。**只要不去碰主机栈**（`AppleUSBXHCI`、hub、`IOUSBMassStorageDriver`、
USB 网卡那几条），就不会撞。若将来要接主机栈，必须先把 Wi-Fi 那三个类改建在 Apple 原版类上。

### 5. 换 USB prelink 时忘记同步换目录

`scripts/mkimage.sh` 只认 `out/prelink/`。测 USB 版 prelink 时要：

```bash
mv out/prelink out/prelink-gpuonly      # 留底
cp -R out/prelink-usb out/prelink       # 换成带 USB 的
```

忘了这一步，打出来的镜像还是旧 prelink —— 现象是"改了 prelink 但开机日志一模一样"。

### 6. `marbleusb=2` 会和 Apple 驱动抢控制器

我们自己的 step 2 会做 soft reset、重建 EP0、重启控制器；Apple 的 `AppleT8011USB` 也要初始化同一个控制器。
两边同时动，结果是控制器状态被对方破坏，表现是"谁都没起来"。

**规则**：测 Apple 栈时，启动参数用 `marbleusb=1`（只读探测）或 `marbleusb=0`。
想测我们自己的 EP0 实现，就必须确保 Apple 的 USB kext 不在 prelink 里。

### 7. 默认 cmdline 里 `marbleusb` 出现了两次

基础 cmdline 是 `... marbleusb=2 marbleusb=1 ...`。`PE_parse_boot_argn` 取**第一个**，
所以默认值实际是 2（设备模式）。打包时传 `marbleusb=1` 会把两处一起改掉（脚本用 `re.sub` 全替换）。

### 8. 编译树被移动后 make 直接报错

`build/` 里的依赖路径是**绝对路径**。把 `dxb-build-10` 改名为 `trees/dev` 之后：

```
No rule to make target '.../dxb-build-10/dxb/xnu/bsd/kern/tty.c'
```

解决：留一个指向新位置的符号链接（`dxb-build-10 → trees/dev`），不要为此重编整棵树。

### 9. `make install` 结尾的 `config_all` 报错是噪音

链接其实已经完成，`config_all` 在符号通配符（`wild:` 行）上报错。
用 `make -k` 越过即可，内核文件在 `build/xnu.obj/DEVELOPMENT_ARM64_MARBLE/kernel.development.marble`。

### 10. 忘了 `MARBLE_WIFI_EMBEDDED=1` 会静默丢 Wi-Fi

`makedefs/MakeInc.def` 靠这个变量决定是否链接 `marble_wifi_bundle.o`。
不给的话内核照样编出来，只是 `_marble_wifi_runtime_start` 没了 —— 表现为"Wi-Fi 突然不工作"。

## 容易犯的错误（尚未踩，但一定会踩）

1. **拿别的内核的 prelink 配新内核**：内核一变（哪怕只加一个符号），指针表就变了。必须重算。
2. **以为 USB 起来后 `adb` 就能用**：`adb` 走的是 Android 的 adbd 协议，iOS 上没有。USB 通了之后应该是
   Mac 侧看到设备（`system_profiler SPUSBDataType`）或走 `usbmuxd`；验证要用 Mac 侧，不是 `adb devices`。
3. **忘了 VBUS/ID 条件**：DWC3 只有在看到有效 VBUS session 时才连 D+ 上拉。ABL 留下的状态不一定够，
   必要时要在 QSCRATCH 里强制（`dwc3_qcom_vbus_override_enable` 的做法）。
4. **boot-args 607 字节上限**：加参数前先量长度，超了会被静默截断，症状是"某个参数没生效"。
5. **闭包里拉进 `AppleMobileFileIntegrity`**：它和我们这套 AMFI 策略冲突。若闭包里有，需要加进跳过列表。

## 验证清单（每次开机后）

1. Mac 上 `system_profiler SPUSBDataType` 是否出现新设备（厂商/产品 ID）。
2. `ioreg -p IOUSB -l -w0` 是否有 `AppleT8011USB` / `AppleUSBDevice` 节点。
3. 设备侧 ring 日志里是否有 `MARBLE USB:` 与 USB kext 的启动记录。
4. 失败时对照坑 5（prelink 目录）和坑 6（控制器抢占）。

## 实验记录

### 2026-12-11 08:41 最小闭包（成功）

- prelink 根：`IOGPUFamily` + `AppleUSBDeviceMux`
- 结果：plist 20 个 kext，其中 USB 只有 `IOUSBDeviceFamily`、`AppleUSBCommon`、`AppleUSBDeviceMux`
- 实机：**开机到 SpringBoard，无 panic**；Mac 侧未看到新设备（预期，控制器还没有 nub）
- 结论：最小闭包可以安全带上，不会像全量闭包那样拖进 HID/网络/音频

### 2026-12-11 08:54 USB 设备模式枚举成功

- 根因 1：默认 cmdline 里 `marbleusb=2 marbleusb=1` 重复，`PE_parse_boot_argn` **后者覆盖前者**
  （不是取第一个），实际值是 1 → 设备模式从未启动。已从 `scripts/mkimage.sh` 的基础 cmdline 删掉重复项。
- 根因 2：`gadget_start()` 里 `pmap_find_phys()` 失败是**静默 return**，看起来像"从未启动"。已加打印。
- 结果：Mac 侧 `system_profiler` 看到 `VID 0x1209 / PID 0x0001`、Manufacturer `ios-marble`、
  Serial `0001`、Up to 480 Mb/s。**iOS 侧 USB 设备模式枚举通了。**

### 2026-12-11 08:56 macOS 建起 USB 网卡

- 描述符做的是 **CDC-ECM**：通信接口 0（中断 IN 0x82）+ 数据接口 1 alt1（批量 IN 0x81 / OUT 0x01，512 字节）
- 设备 MAC `02:00:5e:77:ee:02`，主机 MAC 由 iMACAddress 字符串给出 `02:00:5e:77:ee:01`
- macOS 结果：`networksetup` 出现 `Hardware Port: Marble iOS (USB Ethernet) / Device: en14`
- 但 `ifconfig en14` 是 `status: inactive`：ECM 的链路状态要靠设备侧发
  CDC "connection speed change" 通知 + 回应 `SET_ETHERNET_PACKET_FILTER` 等类请求，
  目前 `ud_setup()` 还没处理这些。

下一步（按顺序）：
1. 处理 CDC 类请求（0xA1/0x21 的 SET/GET，尤其 0x43 packet filter、0x44 statistics）并向 0x82 发连接通知；
2. 链路起来后，设备侧给 ifnet 配静态地址（或在 `ud_if_create` 里直接 SIOCAIFADDR）；
3. 打通后用 raw frame 或 UDP 把 ring 日志推到主机，摆脱 TWRP 取日志。

### 2026-12-11 09:12 零手工：DHCP + ping 通

- `bsd/dev/marble_usb.c` 新增最小 DHCP 服务器（`ud_dhcp_thread`，端口 67）：
  DISCOVER→OFFER、REQUEST→ACK，发 `192.168.7.1/24`、网关/服务器 `192.168.7.2`、租期 3600。
- 回复socket 绑定 `192.168.7.2:67`，否则回包会走 Wi-Fi 的默认路由。
- 实测：Mac `en14` 自动拿到 `inet 192.168.7.1 netmask 0xffffff00`，`status: active`；
  `ping 192.168.7.2` 3/3 通，1.09 ms。
- 关闭开关：`marbleusbdhcp=0`。

### 2026-12-11 09:47 实时日志流：暂停（根因已定位）

现象：`ping 192.168.7.2` 通、DHCP 时好时坏，但 UDP 日志一包都收不到。日志里两条明确错误：

```
MARBLE USB: livelog send err 13          # EACCES
MARBLE USB: dhcp bind failed tx=49 rx=0  # EADDRNOTAVAIL
```

- `err 13`：内核 socket 对**广播目的地址**的发送限制，`SO_BROADCAST` 在 `sock_setsockopt` 上似乎未生效；
  带 `msg_name` 的 `sock_send` 也验证过不通，改成 `sock_connect` + 无 `msg_name` 后仍是 13。
- `tx=49`：绑定 `192.168.7.2:67` 时该地址还没落到接口上（线程启动早于地址生效）。
- 单播路径更早就失败过（设备侧 ARP 解析不到 192.168.7.1）。

**下次的正确做法**（不走 socket 栈）：
用 `ifnet_output()` 直接发原始以太网帧，自定义 EtherType（如 0x88B5），
Mac 侧 `tcpdump -i en14 -e -X` 直接看。这条路不经过 IPv4/UDP/路由，确定性强得多。

### 2026-12-11 09:53 被 macOS 识别为 iPhone

把描述符换成 Apple 身份后，`system_profiler SPUSBDataType` 直接显示：

```
iPhone:
  Product ID: 0x12a8
  Vendor ID: 0x05ac (Apple Inc.)
  Manufacturer: Apple Inc.
  Serial Number: 00008030000A1B2C3D4E5F60718293A4B5C6D7E
  Speed: Up to 480 Mb/s
```

改的三处（都在 `bsd/dev/marble_usb.c`）：

1. 设备描述符：`05ac:12a8`（iPhone X 的 VID/PID），bcdDevice 0x0100；
2. 配置描述符：单接口，class `0xff/0xfe/0x02`（Apple Mobile Device），批量 OUT `0x01` / IN `0x82` 各 512；
3. 字符串：`Apple Inc.` / `iPhone` / 40 位 UDID 形态的序列号。

因此 ECM 的 DHCP 与 livelog 线程默认关闭（`marbleusbdhcp=0`、`marbleusblog=0`），需要时可用启动参数打开。

下一步：usbmux 帧协议（16 字节头 `{version=1, type, tag, len}`），把 CONNECT(62078) 桥到本机
lockdownd（日志里已确认 `exec lockdownd` 在跑）。

### 2026-12-11 10:45 `marblereset` 会让内核 panic（不要用）

想法：加 `marblereset=<秒>` 让设备进入用户态后自己重启回 recovery，这样主机侧可以脚本轮询取日志。
实测两次都 panic：

- `reboot_kernel(RB_AUTOBOOT)`：先走 `if_down_all()`，我们自己 shim 的 ifnet（Wi-Fi / USB）
  经不起完整拆除，lr 落在 ifnet 的冷路径（`ifnet_attach.cold` 一带）。
- 改成 `reboot_kernel(RB_QUICK)` 跳过 `if_down_all()`，仍然 panic（pc `0xfffffe0007d7e274`，
  lr `0xfffffe00075e6314`；ring 只剩早期 233 行，说明崩在很早的路径上）。

结论：**这个移植里不要用内核主动重启**。需要回 recovery 时人工长按。
代码保留（默认不触发），但文档标注为不可用。

### 2026-12-11 10:56 usbmux：抓到的真实帧 + 一个 memcpy 越界

抓到的帧（20 字节）：

```
00 00 00 00 | 00 00 00 14 | 00 00 00 02 | 00 00 00 09 | 00 00 00 00
version=0   length=20      type=2(CONNECT) tag=9        port/pad
```

**字段是大端的**（`htonl` 过的结构）。一开始按小端解析，得到 `len 335544320`（=0x14000000），
这才露出真相。

紧接着的 panic（pc `0xfffffe0007d7e274` = `_memcpy+0x64`，lr = `_ud_usbmux_kick+0x90`）是我自己的 bug：
回包时把 `htonl` 后的长度存进了 `umxq_len`，`memcpy` 拿它当字节数 → 从 24 字节缓冲读 335 MB → 数据异常。
修法：长度用主机序保存，只把写入帧的字段 `htonl`。

修好后 90 秒设备稳定，不再 panic。

## usbmux 的 mux 层（权威格式，来自 libimobiledevice/usbmuxd 的 device.c）

那 20 字节不是 usbmuxd 协议，而是 **Apple 的 mux 层**（macOS 侧由 `AppleMobileDevice.kext`
实现，真机侧由 `AppleUSBDeviceMux.kext` 实现）。`usbmuxd` 二进制的版本串是
`AppleUSBDeviceMux-560`，可以佐证。

| 层 | 结构 | 说明 |
|---|---|---|
| mux 头 | `{protocol:u32, length:u32}`，大端 | v1 只有 8 字节；v2+ 再加 `magic=0xfeedface, tx_seq:u16, rx_seq:u16` |
| VERSION(0) | `{major, minor, padding}` | 主机发 `2.0`；设备回 1 或 2。**回 1 就不用处理 magic/序号/SETUP** |
| SETUP(2) | 单字节 `\x07` | 仅 v2+，主机在版本确认后发 |
| TCP(6) | 标准 `struct tcphdr`（20 字节） | `sport/dport/seq/ack/flags(13)/win(14)`，后面跟载荷 |
| 建链 | 主机 SYN(dport=62078) → 设备 SYN\|ACK → 主机 ACK | 设备侧要把该端口桥到本机 TCP |

常量：`SYN=0x02, ACK=0x10, RST=0x04`；初始窗口 131072（发送时 `>>8`）。

我们的实现（`bsd/dev/marble_usb.c`）：
- 回 VERSION 1.0 → 走 8 字节头
- `ud_mux_tcp()` 组帧；收到 SYN 就 `sock_connect(127.0.0.1:dport)`，回 SYN|ACK
- 每个连接一个线程 `ud_mux_pump_thread`，把本机服务的数据回传给主机
- 收到带载荷的 ACK 时写进本机 socket

### 2026-12-11 15:50 VERSION 应答必须用协商前的帧格式

现象：回了 2.0，主机仍然沉默。日志里我们的应答是 **28 字节**（带了 v2 的 magic+序号），
而主机发来的是 **20 字节**（8 字节头）。

规则：**VERSION 应答本身仍用 v1 帧（8 字节头 + 12 字节 version 头 = 20 字节）**，
协商成功之后才切到 v2（16 字节头 + magic 0xfeedface + tx/rx 序号）。

修法：先 `ud_usbmux_queue(...)` 回包，**再**置 `umx_v2 = true`。

## 当前状态（2026-12-11 16:20）

已验证可用：
- USB 设备模式枚举，480 Mb/s，`system_profiler` 显示 `iPhone` / `Apple Inc.` / `05ac:12a8`
- mux VERSION 收发（主机 20 字节 2.8；我们回 20 字节 v1 帧）

未打通：主机收到 VERSION 应答后不再发 SETUP/TCP。已排除的假设：
- 帧字节序（大端，已确认）
- 应答长度（28 → 20，已修）
- 应答版本号（1.0 → 2.0 → 2.8，均无后续帧）

下一步候选（按可能性）：
1. **描述符结构**：真机是复合设备（接口 0 = PTP class 6，接口 1 = Apple Mobile Device），
   我们只有单接口在 index 0。Apple 的 `AppleMobileDevice.kext` 可能按 `bInterfaceNumber=1`
   或按"存在 PTP 接口"匹配。需要给 DWC3 再配一对端点（EP3/EP4）做 PTP 接口。
2. **序列号格式**：真机 UDID 是 40 位小写 hex（`835a7fd8...`），我们是 `00008030...` 大写。
   usbmuxd 可能用 UDID 做键并要求格式。
3. **借 Apple 的实现**：prelink `AppleUSBDeviceMux` + `IOUSBDeviceFamily`，让 Apple 的设备侧
   mux 接管（需要给 `AppleUSBDevice` 提供控制器 nub）。

调试工具（真机参照）：iPhone X（T8015）已开 SSH，`mobile` / `iphone`，端口 2222。
注意：SSH 通道（爱思助手）只接受**单个**命令参数，带 `;` 的命令要用整体引号。

### 2026-12-11 16:26 决定性结论：usbmuxd 不认这台设备

新增工具 `tools/usbmux_list.py`：直接向 `/var/run/usbmuxd` 发 `ListDevices`（用户态协议，不需要 root），
**设备运行期间**就能判断主机有没有收下它，不用重启取日志。

实测（设备枚举为 `05ac:12a8 iPhone` 的同时）：

```
$ python3 tools/usbmux_list.py
devices: 0
```

也就是说：`system_profiler` 认，但 **usbmuxd 的列表里没有它**——VERSION 之后设备就被丢弃了。

已排除：字节序、应答长度（20）、版本号（1.0/2.0/2.8 都试过）、应答内容（与主机请求逐字节一致）。

因此下一步不是继续调版本号，而是要查"我们的 IN 应答有没有真的被主机读到"：
- 可能 IN 端点配置与描述符不一致（EP2 0x82，声明 512）；
- 可能缺少 ZLP（长度是 512 整数倍才需要，20 不需要）；
- 也可能 `AppleMobileDevice.kext` 对 `bcdDevice`（我们是 0x0100，真机 0x1006）或
  复合接口布局（真机有 PTP 接口在 index 0）有要求。

**下一步最有价值的一步**：用真机 + `tcpdump -i XHC20` 抓一次完整握手（需要 sudo），
对照我们的 IN 包在时序/长度上差在哪。用户真机已断开（MacBook 只有两个 Type-C，要给电脑充电）。

### 2026-12-11 21:17 排除的另外三项 + 一条重要线索

三项都改了、都用 `tools/usbmux_list.py` 验证，**结果仍是 `devices: 0`**：

| 改动 | 结果 |
|---|---|
| `bcdDevice` 0x0100 → **0x1006**（对齐真机 `Version 10.06`） | 枚举显示正确，usbmuxd 仍 0 |
| 序列号改小写 40 位 hex | 枚举正确，usbmuxd 仍 0 |
| `bDeviceClass` 0x02(CDC) → **0x00(复合)** | 主机 `ioreg` 确认 `bDeviceClass = 0`，usbmuxd 仍 0 |
| 加空 PTP 接口在 index 0，厂商接口挪到 1 | 枚举正常，usbmuxd 仍 0 |

**关键线索**：`/System/Library/Extensions/AppleUSBDeviceMux.kext` 的匹配条件是

```
IOProviderClass = IOUSBDeviceInterface
IOPropertyMatch  = { USBDeviceFunction = AppleUSBMux }
```

也就是说，必须先由**主机侧的复合驱动**给接口打上 `USBDeviceFunction=AppleUSBMux`，
mux 驱动才会挂上；否则 usbmuxd 看不到设备（这与观察完全一致）。

所以真正要查的是：**`USBDeviceFunction` 这个属性由谁、按什么规则设置**。
它不在 `AppleUSBHostCompositeDevice` 的字符串里，可能在 `IOUSBHostFamily` 的
`AppleUSBHostDevice`/`IOUSBDeviceInterface` 创建逻辑里，按接口的
(class, subclass, protocol) 或接口字符串（iInterface）映射。

下一步建议：反汇编 `IOUSBHostFamily` 找 `USBDeviceFunction` 的赋值点，
或抓一次真机握手看它的接口字符串/描述符到底长什么样。

### 2026-12-11 21:47 【突破】usbmuxd 已经能列出移植设备（走 Network）

`tools/usbmux_list.py` 输出：

```
devices: 2
 - 1271d79bc53063fab1acbcfb1a96144ad063acd2  pid None  id 6852  Network   ← 移植设备
 - 835a7fd8f0b901ea0183f4cae555fc22bd53ad1c  pid 4776  id 6846  USB       ← 真机 iPhone X
```

- 我们的设备被 usbmuxd 认成 iOS 设备，**连接类型是 Network**（不是 USB）
- UDID `1271d79b...` 来自移植系统自己的 KeyStore，**不是** USB 描述符里那个伪造序列号
- 原因：我们跑的是真 iOS 用户态，`_usbmux._tcp` 的 Bonjour 广播是系统自己发的，
  usbmuxd 通过 Wi-Fi 发现并接受了它

**结论：lockdownd 已经可达，不必先啃 USB mux。**

下一步：通过 usbmuxd 的 Connect(DeviceID, 62078) 与 lockdownd 对话。
注意 `Connect` 的应答解析还没对（拿到 `1836597052`，说明我按 `<IHH` 发、按 `I` 读的布局有问题），
需要按 usbmuxd 用户态协议逐字段对齐后再测。

### 2026-12-11 21:55 usbmuxd 侧 Connect 到 62078 被拒

`tools/lockdown_probe.py`（走 `/var/run/usbmuxd`，不需要 root）：

| 步骤 | 结果 |
|---|---|
| ListDevices | 2 台，其中我们的设备 `ConnectionType=Network` |
| Connect(DeviceID=数字, 62078) | `Result Number 2`（RESULT_BADDEV） |
| Connect(DeviceID=UDID 字符串, 62078) | `Result Number 5` |

结论：usbmuxd 认得出设备，但**连不上 62078**。最可能的原因是我们这套移植里
lockdownd 没有在 TCP 62078 上监听——真机的 62078 是由内核 mux 层接管的，
Wi-Fi 路径则由 lockdownd 自己开 TCP；我们两者都还没打通。

下一步：查 Bonjour 广播的 `_usbmux._tcp` 端口（usbmuxd 用它建隧道），
或回到 USB mux 那条路。

### 2026-12-11 21:58 真机对照：lockdownd 在跑，但没有 TCP 监听

真机（iPhone X，T8015，Darwin 22.3.0，root 可用）：

```
$ launchctl list | grep -i lockdown
708  0  com.apple.mobile.lockdown        ← PID 708，正在运行
$ which lsof netstat
（都没有）
```

真机上 `lockdownd` 的传输是**内核 mux 层**（`AppleUSBDeviceMux`）给的，
不是自己开 TCP 62078（Wi-Fi 同步时才另开）。这就解释了我们的移植里为什么
usbmuxd 能发现设备、`Connect(62078)` 却被拒：lockdownd 起了，但没有传输通道。

**结论：绕不开内核 mux 层。** 要么把 USB mux 打通（缺 `USBDeviceFunction=AppleUSBMux`），
要么在移植里做一个虚拟 mux 通道给 lockdownd 用。

### 2026-12-11 21:58 【更正】那台 Network 设备不是我们

前一条"突破"作废。证据：

```
我们的设备：仍在 USB 上枚举（serial 0000803...，无 adb，说明跑着 iOS）
usbmuxd ListDevices：只剩真机 835a...（USB）
```

移植设备还活着，那台 `1271d79b...`（Network）却自己消失了 → 它是局域网里别的 iOS 设备，
不是我们的。**结论：usbmuxd 至今没有接受我们的设备。**

usbmuxd 是用户态程序，从二进制里能读到它的匹配线索：

```
kIOUSBNotEnoughPipesErr: not enough pipes in interface
%s attempting to pre-pair with device on interface %s
IOUSBInterface
```

它用老的 `IOUSBInterface` 枚举接口，并要求接口有足够的 pipe（端点）。
我们的厂商接口只有 2 个（bulk IN/OUT），PTP 接口 **0 个**——
真机 PTP 接口有 3 个（bulk IN/OUT + interrupt）。

**下一个要试的**：把 PTP 接口补成真机的样子（3 个端点），厂商接口保持 2 个。
需要给 DWC3 多配两个端点（EP3/EP4），并把 usbmux 数据通路从 EP1/EP2 挪到 EP3/EP4。

### 2026-12-11 22:08 PTP 补成 3 端点后：仍被 usbmuxd 过滤在枚举阶段

描述符现在是真机结构（`ioreg` 确认）：

| 接口 | bNumEndpoints |
|---|---|
| 0 = PTP (6/1/1) | **3**（0x01 OUT / 0x82 IN / 0x85 INT） |
| 1 = Apple Mobile Device (0xff/0xfe/0x02) | 2（0x03 OUT / 0x84 IN，usbmux 走这两个） |

usbmuxd 仍只列真机。**用 root 读它的日志**（`log show --predicate 'process == "usbmuxd"'`）：

```
HandleUSBMuxConnect ... connect to 6509:62078 failed, no such device
HandleUSBMuxConnect ... connect to 6640:62078 failed, no such device
MuxSendToClient ... 6846-835a7fd8...  (真机，正常)
```

**日志里完全没有我们的设备**（没有 "pre-pair with device on interface" 之类），
说明它在**枚举阶段就被过滤**，没进入设备列表。

已排除的假设累计：字节序、应答长度、版本号(1.0/2.0/2.8)、bcdDevice、UDID 格式、
bDeviceClass、PTP 接口布局、接口字符串、端点数量。

下一步唯一有效的办法：**反汇编 usbmuxd 的设备枚举函数**（用户态二进制，符号可能还在），
找出它按什么条件筛设备——PID 列表、配置值、接口号、还是别的。

### 2026-12-11 22:12 两条新证据

1. **usbmuxd 从没打开过我们的接口**：`ioreg` 里 `IOUserClientCreator` / `UsbExclusiveOwner`
   只出现在真机 `835a...` 上（`pid 365, usbmuxd`）。我们的设备它连 open 都没做过，
   确认卡在**枚举匹配**，不是协议层。

2. **真机 iPhone X 有 3 个接口**（开了个人热点时）：

   | 接口号 | 类/子类/协议 | 含义 |
   |---|---|---|
   | 1 | 255/254/2 | Apple Mobile Device（mux 在 **接口 1**） |
   | 2 | 2/13/0 | CDC-ECM（个人热点网卡） |

   我们目前是 2 个接口（PTP 在 0、vendor 在 1），接口号对齐，但没有第三个。

3. `IOUSBDeviceFamily.kext` 的 plist 显示接口功能名（`AppleUSBMux` / `AppleUSBNCMControl` /
   `AppleUSBNCMData`）来自 `DeviceDescription.ConfigurationDescriptors[].Interfaces`，
   匹配 `IOProviderClass = IOUSBDeviceController` + `ConfigurationType`。
   这是**设备侧**（Mac 当设备时）的机制，说明"功能名"是设备端声明的，不是主机猜的。

**下一步（明确）**：写一个几十行的 IOKit 小工具，直接 dump 真机的原始配置描述符
（`IOUSBHostDevice` 的 `IOUSBConfigurationDescriptor` / 逐个 `IOUSBHostInterface`），
拿到真机的完整字节序列后逐字段比对，不再靠 ioreg 的碎片信息推断。

## 真机 iPhone X 的 USB 全量数据（2026-12-11 22:15 抓取）

工具：`tools/usbdump/usbdump.c`（自己写的 IOKit 工具，dump 设备/接口/端点/字符串/驱动树）
完整输出：`docs/handoff/real-iphone-usb-dump.txt`

真机是 **4 个接口、bConfigurationValue = 5**：

| # | 类/子类/协议 | 接口字符串 | 端点 | 驱动 |
|---|---|---|---|---|
| 0 | 6/1/1 | **"PTP"** | 3 | — |
| 1 | 255/254/2 | **"Apple USB Multiplexor"** | 2 | usbmuxd（用户态独占） |
| 2 | 2/13/0 | "NCM Control" | 0 | AppleUSBNCMControl |
| 3 | 10/0/1 | "NCM Data" | 2 | AppleUSBNCMData |

设备级属性：`bDeviceClass=0`、`bcdUSB=0x0200`、`bcdDevice=4102(0x1006)`、
`UsbAppleDeviceECID=2662128523255854`、`UsbAppleDeviceUDID=<serial>`。

复合驱动 `AppleUSBCDCCompositeDevice`（`com.apple.driver.usb.cdc`）的匹配条件
`bDeviceClass=0 / SubClass=0 / Protocol=0` —— 我们符合。

**据此对齐了两处**：接口 1 的字符串改成 `"Apple USB Multiplexor"`，
`bConfigurationValue` 改成 **5**（原来 1）。

### 2026-12-11 22:42 重大进展：usbmuxd 开始和我们握手了

用真机数据（`docs/handoff/real-iphone-usb-dump.txt`）对齐描述符后，三处关键改动：

1. 接口 1 的字符串 → **"Apple USB Multiplexor"**（真机就是这个，不是 "Apple Mobile Device"）
2. `bConfigurationValue` → **5**
3. 补上 **NCM Control(2) / NCM Data(3)** 两个接口 + 端点

结果（`tools/usbdump`）：

```
IOClass = AppleUSBCDCCompositeDevice      ← 和真机一样的复合驱动，之前是 AppleUSBHostCompositeDevice
kUSBString = PTP / Apple USB Multiplexor / NCM Control / NCM Data
IOUserClientCreator = pid 365, usbmuxd    ← usbmuxd 打开了我们的接口
```

usbmuxd 日志：

```
MuxInterfaceVersionSent send failed on 6870-00008030001d...: kIOReturnNoDevice
```

**usbmuxd 已经把我们建成设备对象（DeviceID 6870/6872/6877）并发起 VERSION 握手**，
但写 OUT 端点失败。已经排除：端点配置顺序（改成升序）、厂商控制请求 STALL、
ECM 遗留的中断通知（SET_INTERFACE 里的 ud_link_event 已删）。

**当前唯一卡点**：`kIOReturnNoDevice` —— 接口在 usbmuxd 写入前被上层关掉了。
下一步要查是谁关的：可能是 PTP 驱动初始化失败后释放接口，或某个控制请求没正确应答。
设备侧日志（ring）这一轮没取，下次重启后先看 `MARBLE USB: setup ..` 序列，
确认 macOS 在 open 之后到底发了什么。

### 2026-12-11 22:55 顺着 usbmuxd 的报错一路推进

> 2026-12-15 [0377 K 回收纠正](../../verify/native-metal-0377-20261215-k/result.md) 。下文保留当时的判断供追溯。
> 本机 usbmuxd 将 `c0/45` 的 4 字节响应解释为配置偏好。此前的 ECID 解释已排除。
> K 已完成 SET/GET_CONFIGURATION 和 VERSION，守护进程仍因配置偏好与唯一配置 5 冲突尝试切换。

设备侧 ring 日志揭示了 macOS 在 open 之后的完整动作序列：

```
setup 02 03            CLEAR_FEATURE(ENDPOINT_HALT) ep3
setup 02 01            CLEAR_FEATURE ep1
setup 40 40 0960 00c8  Apple 充电电流协商（index 200..1900mA，递增）
setup c0 45 ... len 4  Apple 读 ECID（重复几十次）
```

逐条修：

| usbmuxd 报错 | 根因 | 修复 |
|---|---|---|
| `MuxInterfaceVersionSent ... kIOReturnNoDevice` | `0xc0/0x45` 读 ECID 无应答，macOS 反复重试后丢弃接口 | 回 4 字节 ECID |
| `SetConfiguration failed: kIOReturnNotFound` | 描述符 `bConfigurationValue` 改成 5，但 SET_CONFIGURATION 只认 1 | 接受任意非零值；GET_CONFIGURATION 也回 5 |
| `GetConfiguration failed: kIOReturnTimeout` | **当前卡点** | 待查 |

**当前卡点**：`GetConfiguration @0x100000 failed: kIOReturnTimeout`。
GET_CONFIGURATION 的应答（1 字节）没能完成控制传输。下一步查 EP0 状态机在这条路径上
（data_in + n=1）为什么没有收尾——其他 GET（GET_STATUS/GET_DESCRIPTOR）是正常的。

## 2026-12-11 23:20 CPU halt/quiesce 实现（不再 panic）

长跑 panic：`MARBLE CPU: CPU halt/suspend is not implemented @MarbleCPU.cpp:263`。
`haltCPU()` / `quiesceCPU()` 一直是 **panic 占位实现**，系统跑久了（空闲/休眠尝试）
走到这里就崩。

参考实现来自同 SoC 家族的 **FoXLinne-UniXNU_marble**（`ios18/sources/ArmCpu/ArmCpu.cpp`）：

```cpp
void quiesceCPU(void) { enableCPUTimeBase(false); msr icc_igrpen1_el1, 0 }
void haltCPU(void)    { quiesceCPU(); setCPUState(Stopped); msr daifset,#15; for(;;) wfi; }
```

已移植到 `MarbleCPU.cpp`：关虚拟定时器 → 关 Group-1 中断 → 标记 Stopped → 屏蔽中断 → WFI 停放。
停放的核心不再空转，热和耗电都有改善；**但整机 suspend 仍未实现**（屏幕灭了还是进不了睡眠）。

### 整机 suspend 的现成框架（GitHub）

`https://github.com/UniXNU/ArmCpu/` 已经做了 platform sleep：

- `platform-sleep=1` 启用 suspend，前提是板级内核提供 `arm64_platform_sleep_hook`、
  固件提供 PSCI conduit
- 板子用 `armcpu_sleep_register` 注册唤醒源 + prepare/restore/periodic tick 回调
  （布局见 `ArmCpuSleep.h`）
- **从核走 PSCI CPU_OFF**；主核只开着已注册的唤醒源等待，对被拒绝的中断做确认，
  反复触发的中断会被屏蔽
- `platform-sleep-wake-after=N` 用虚拟定时器绝对时间做唤醒

顺带一条 marble 相关情报：官方设备页记录过一个坑——Gunyah 会把 EL1 的
`CNTP_CTL_EL0` 写操作当作 UNDEF（`instr d51be228`），修法是
`marble-virtual-timer-only.patch`（只用虚拟定时器）。我们如果也碰到 timer 相关的
panic，先查这个。
