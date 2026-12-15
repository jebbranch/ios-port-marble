# 0379 M · 向 iOS 发布 USB 连接状态，区分请求和回复

2026-12-15 台北时间。对照为 [0378 L](../native-metal-0378-20261215-l/result.md)。按操作者“启动即可”
对指定 marble 执行一次 `fastboot boot`。保留原来的 90 分钟等待、静音和 120 Hz 参数。交接后停止轮询，
等操作者反馈。禁止主动配对、代确认信任、刷写分区和重复启动。

## 启动前证据

- `f80bc60`、`f1d2318` 让系统在 USB 协商完成后发现接口和 mux，并在重连时更新 IsActive。
  LINK1 和 FLOW1 只记录状态和计数。标准与实机补丁重放通过，三份实机源码一致。C 和 C++ 的
  `-Wall -Wextra -Wformat=2 -Werror -fsyntax-only`、ASan、UBSan 均通过，覆盖发布失败、重连、
  部分读写、无回复、IN 失败等路径。XNU 编译、链接、安装完成。
- `6669803` 固定构建和校验参数。raw 19803960 B，SHA-256 `7e21cad7762437171475f92cfd243b50c55f90380d6a68e4e20fd591df8bd34e`。
  唯一 CNTP_CTL 在 `0x57f388`，替换为 NOP 后逐字节匹配，SHA-256 `d26d0dca9a83bbd1d700ac4b7fae0e39fed964e18ebd40805d84e9ef3e8c4da2`。
  两份预链接一致，391107 条，未解析 0。独立 RAMDisk 与镜像内 95541484 B 一致。预链接无重复 USB 类。
- `native-metal-0379-20261215-m.img` 为 126402560 B，SHA-256 `610075ce825b2e9ab40630a025434c316c68af08e86cb4816c7d229d174a3686`。
  10 个内核段、37 项文件、三份签名和完整标记均通过。实际参数 586 B，`marbletime=1797304270`、
  `marbleusb=3 marbleamp=0 marblelisten=0 marblebufs=30 marblereboot=1 marbleadspdelay=5400000`。
  Recovery 两次只读预检一致，HX 4096 B，空闲 387099 块，旧 ring 为 1405224 B、seq 1810。电量 100%。

```sh
python3 -I tools/test_usb_mux.py --source "$XNU_SOURCE"
python3 -I tools/verify_native_metal.py images/native-metal-0379-20261215-m.img 1797304270 \
  --kernel 0379 --base out/native-metal-0379-20261215-m --fb-hz 120
```

## 判据

| 观察 | 结论限度 |
|---|---|
| 目标匹配，发送和 Booting 均为 OKAY | RAM 启动交接完成。进入桌面和信任提示由操作者确认。 |
| 反馈后核对同端口配置 5、usbmuxd 的 USB 列表、62078、QueryType 和版本字段 | 分项判定。只有收到有效回复才算对应服务查询成功。 |
| 回收日志先核 `marbletime=1797304270` 及有效窗口，再核 PREF1、MUX1、RUN1 | 缺失或冲突的身份不用于本轮归因。 |
| LINK1 的 active=1、cfg=1、setup=1、edges 增加且 rc=0 | 连接状态发布成功。单独记录重连边沿和错误，未证明服务已消费通知。 |
| FLOW1 的 tosvc、fromsvc、usb_in 依次增长 | 分别证明本地套接字接受字节、回复进入队列、USB IN 完成。计数跨连接累计，不能归属特定请求。 |
| FLOW1 的 window 或 no-reply | 分别记录发送窗口受限和采样时尚无首段回复。缺少采样不作判决。 |
| 同身份 `MARBLE GPU: PSCI SYSTEM_RESET` | 自动复位路径到达。计时从内核 ADSP 线程开始，受休眠和 Q6 启动影响。 |
