# check2：完整 bounded 数字流（开机前冻结）

操作者授权必要实机验证，要求 cmdline 自动重启；recovery 或正常 Android 均可返回。
本任务 check1 已通过且结果已提交 `0aca3d3`，累计启动 1 次；本轮仅再启动一次。
仅 `fastboot boot`，不开 GPU、不启功放，不追加响度/长音测试。

## 身份与唯一语义变化

- source commit：`5a1a6f8e88eecb6374b1c938ce003043ba4e05be`，与 check1 相同。
- raw kernel、CNTP NOP kernel、prelink.bin/rel/plist 均与 check1 SHA256 相同。
- 唯一语义变量：`marblehalcheck=1` → `marblehalcheck=0`；另更新身份时间。
- image：`images/audio-hang-check2-20261212.img`。
- SHA256：`92a992d705a04e26a0588210087bd791337a7f5b592e6f8887599e9815bbbec9`。
- marbletime：`1797084930`，cmdline 489 bytes，唯一键、8 核。
- 保持 `marblebringup=2 marblebatt=0 marblegpu=0 marblelisten=0`
  `marblereboot=1 marblebufs=30`，无 `marble-audio` 第二协议 owner。
- 同一源码的 26 配置场景、62 adapter 检查、136656 核心断言及完整构建已通过。
- image 10 个内核段逐字节匹配、6 markers 唯一；cmdline 与 CNTP 门通过。
- Android root 只读预检：HFSX、free=430119；pre-ring total=156870、seq=232。
- 新 scorer 在 check1 阳性对照通过；损坏状态、缺复位、坏 summary、旧身份均拒绝。

## 必须通过

1. raw 当前有效窗口与 text 逐字节一致，身份恰为本轮；不能认领旧 ring。
2. guard pass=1，halcfg profile=2 / IOVA=0x1ffe8000 / hi=1 / tdm=7 / rb=1 / check=0。
3. AP=3 / leaf=0x7c1，S1 CB5 真正配置；SHM_PA=0xa2fe8000、high=1。
4. 856 B / offset=0x4000 图；OPEN/PREPARE/START/STOP/CLOSE/UNMAP 六条匹配应答均 0。
5. stream 模式 divisor=32、ceiling=1024、cap=30、listen=0。
6. `end result=0 attempted=30 sent=30 done=30 reject=0 fault=0`。
   source>0，source+silence=30720；peak-in>0，0<peak-out≤1024。
   允许既有 profile 的有限内核正弦作为数字输入，不声称这证明用户态 HAL PCM。
7. `teardown v2 open=1 stop=0 close=0 tdmrel=-1 unmap=0`，之后 done、PSCI SYSTEM_RESET。
8. 早期 amp-bypass 与 awcfg-bypass；无 ampwrite/ampguard/旧 pcm tone/旧 data_buffer
   发送路径、kernel panic、control timeout/发送失败、缺 S1、错误配置或 control-only summary。
9. 成功返回 recovery/正常 Android 并只读取得新 ring。仅观察到复位不算通过。

## 失败处理

有限超时或拒绝也保存结果并提交；未达以上任一门就不声称已恢复完整流。
不回 adb/fastboot 时只等当前有限窗口，不自动重复 boot，不做设备写入补救。
结果保存到独立 check2-result；本 criteria 提交后不修改。
