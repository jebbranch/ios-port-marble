# check2：OOB 图与 30-buffer 数字流通过

冻结判据提交 `8903911`；image SHA256：
`92a992d705a04e26a0588210087bd791337a7f5b592e6f8887599e9815bbbec9`；
本任务第二次且仅第二次新增 `fastboot boot` 已完成。设备经 `marblereboot=1`
主动复位并回到正常 Android，`sys.boot_completed=1`。

## 身份与结果

- `marbletime=1797084930`，raw `total=164093`、`sequence=337`。
- raw SHA256：`380fdb87a79a187b5423c347a2c80dfdc7128a3e7747308a3e2472fc211960fe`
- text SHA256：`eff0675608badb1f0b4d23e4fba349b7a5581f060489f2a81b3b86301dfaf797`
- scorer 的 18 项判据全部通过：raw 有效窗口/text、身份、实际配置、S1、SHM、控制应答、流量、teardown、隔离、自动复位。
- OPEN `0x01001000`、PREPARE `0x01001001`、START `0x01001002`、
  STOP `0x01001003`、CLOSE `0x01001004`、UNMAP `0x0100100d` 全部收到 `status=0`。
- `result=0 attempted=30 sent=30 done=30 reject=0 fault=0`；确认 buffer
  ownership 30/30，无数据面拒绝或 fault。
- 内核测试正弦 1024 帧，后续未提供输入的 period 置零：累计
  `source=4096 silence=26624`（总 30720 帧）。输入峰值 8000，经 1/32 衰减后
  输出峰值 250，低于 1024 ceiling。**这是数字路径证明，不是 HAL 用户态 PCM 或出声证明。**
- STOP/CLOSE/UNMAP 全成功，`teardown v2 open=1 stop=0 close=0 tdmrel=-1 unmap=0`，
  然后 `done`、`PSCI SYSTEM_RESET`；Android 读回 HFSX 和 ring 均成功。
- 0 次 ampwrite/ampguard、旧 PCM tone、旧 data_buffer 路径、panic；功放没有启用。

## 决定性日志

```text
1636 MARBLE MARK: halstream guard v2 pass=1 s1ap=3
1637 MARBLE MARK: halcfg v1 profile=2 pass=1 iova=0x1ffe8000 hi=1 tdm=7 rb=1 check=0
1997 MARBLE MARK: s1ap leaf=0x7c1 req=3
2001 MARBLE SMMU: s1 cb5 ... ttbr0=0xa3000000 tcr=0x3560 mair=0xff leaf=0x7c1 ... s2cr=0x5
2009 MARBLE GLINK: shm mapped pa=0xa2fe8000 mode=offset va=...
2010 MARBLE MARK: halstream graph v1 bytes=856 off=0x4000
2017 MARBLE MARK: halstream ctrl v1 open op=0x1001000 status=0
2052 MARBLE MARK: halstream ctrl v1 prepare op=0x1001001 status=0
2059 MARBLE MARK: halstream ctrl v1 start op=0x1001002 status=0
2061 MARBLE MARK: halstream v2 periods=4 bytes=4096 divisor=32 ceiling=1024 cap=30 listen=0
2063 MARBLE SINE: kernel tone 1024 frames phase=1024
2135 MARBLE HALSTREAM: done=30 token=0x80000079 attempted=30
2136 MARBLE HALSTREAM: end result=0 attempted=30 sent=30 done=30 reject=0 fault=0 source=4096 silence=26624 peak-in=8000 peak-out=250
2143 MARBLE MARK: halstream ctrl v1 stop op=0x1001003 status=0
2150 MARBLE MARK: halstream ctrl v1 close op=0x1001004 status=0
2159 MARBLE MARK: halstream ctrl v1 unmap op=0x100100d status=0
2160 MARBLE MARK: halstream teardown v2 open=1 stop=0 close=0 tdmrel=-1 unmap=0
2161 MARBLE GLINK: ===== done =====
2162 MARBLE GLINK: PSCI SYSTEM_RESET
```

raw/text 与 JSON 评分是当前窗口身份的机器可复核证据，见同目录
`check2-result.json`。完整 ring 存在本机 `logs/raw/`，不复制进公开 git。

## 结论

配置修复后，之前导致 hang 的 OOB OPEN 及完整 bounded 控制/数据生命周期连续两轮
通过，RX_DONE/W=8 后 tail 正常推进；没有修改 RX tail、协议命令编号、intent 池或
锁实现。对源码配置缺陷和这次修复效果，证据很强。老轮发生卡死后由谁触发复位、
底层具体是 DSP fatal 还是 SMMU/总线异常，现有历史 ring/pstore 无法回溯，仍未知。

本次数字流的唯一输入是内核合成测试音；没有 HAL 用户态 PCM，功放始终关闭。因此
本轮结束于“控制与数字 buffer 所有权链路已通过”，不是声学验收。
