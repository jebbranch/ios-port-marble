# HakiOS 手电筒实现（cotunjr/hakios-xnu-kernel, mayfly-port）

来源：`drivers/camera/hakios.torch.c`（POCO X5 Pro / redwood）

## 硬件
- **PM8350C 闪光灯 LED**，SPMI slave 2，外设 ID `0x2ee`，寄存器基址 `0xee00`，四通道，本机用通道 0
- 关键寄存器：`FLASH_TYPE(0x04)=0x18`、`SUBTYPE(0x05)=0x07`、
  `ITARGET0(0x42)` 目标电流、`MODULE_EN(0x46)` 模块使能、`IRESOLUTION(0x49)` 分辨率、
  `EN_LED_CTRL(0x4e)` 通道使能、`SAFETY_TIMER0(0x3e)`
- 仲裁器 v5 物理地址：`0x0c440000`(core) / `0x0c40a000`(cnfg) / `0x0e600000`(observer) / `0x0c600000`(channels)

## 点亮顺序（对齐 Android）
```
IRESOLUTION 通道0 → 12.5mA 步进
ITARGET0 = code (上限 9，即 125mA)
MODULE_EN = 0x80
EN_LED_CTRL 通道0 = 1
```
熄灭按逆序：关通道 → 关模块 → 电流归零 → 清安全定时器位。

## 用户态怎么接（关键）
- 设备节点 `/dev/hakios-torch`，**没有 ioctl**，只 read/write 一个 `uint32`（0..1000 千分比，1000=125mA）
- 由 `libhakios.media.dylib` 注入 **mediaserverd**，把 `FigFlashlight` 绑到这个设备上
- 所以系统控制中心的闪光灯按钮 → 媒体框架 → 我们的字符设备

## 安全约束（值得照抄）
- 写入白名单只有 6 个寄存器；每次写都回读校验，不符即永久停写（但"关灯"始终允许）
- 单次点亮上限默认 30s（硬上限 120s），超时强制熄灭并要求用户显式写 0 才能再点
- 点亮期间 10Hz 轮询：模块故障、过温、PMIC 告警、电池温度（≥45°C 即故障）

## 对我们（marble）的意义
1. 我们有 `bsd/dev/marble_spmi.c`，SPMI 通道已经通了 → 硬件写入部分可直接移植
2. 需要先确认 marble 的闪光灯挂在哪个 PMIC 外设（PM8350C? PM8550?）——查 stock DT 的
   `qcom,pm8350c-flash-led` 或 `leds` 节点
3. 用户态那一跳是**必须做**的：不注入 mediaserverd，系统按钮不会亮；
   或者先做个 `/dev/marble-torch` + 自己写个小工具验证硬件

## 2026-12-11 23:33 确认：marble 是同一颗芯片

`logs/fdt/marble-live.dtb` 里有：

```
qcom,pm8350c-flash-led        ← 与 HakiOS 实现完全相同的 compatible
flash-source / led-sources
flash0_trigger .. flash3_trigger   ← 四通道，和参考实现一致
pm8350_cam_flash_therm        ← 过温传感器也在
qcom,camera-flash
```

结论：**硬件完全对得上**，寄存器表、电流参数（125mA / 12.5mA 步进）、
通道 0 用法都可以直接照搬。移植工作量主要在：
1. 把 HakiOS 的 SPMI 访问换成我们的 `marble_spmi.c` 通道
2. 建 `/dev/marble-torch`（read/write uint32 0..1000）
3. 用户态：注入 mediaserverd 绑 `FigFlashlight`，或先自己写工具验证硬件
