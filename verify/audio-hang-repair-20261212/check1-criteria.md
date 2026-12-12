# check1：修复 profile 后的 OOB OPEN 控制轮（开机前冻结）

授权来自本会话操作者：必要时可直接上机，cmdline 启用自动重启。
仅对 `$SERIAL` 对应的 marble 使用一次 `fastboot boot`。不刷任何分区，不开 GPU。

## 产物

- source commit：`5a1a6f8`（完整值见 manifest）
- image：`images/audio-hang-check1-20261212.img`
- image SHA256：`0794e2304e6654b05c3e0668bfed7f0f6bb9a755180a49ae56a200adebad51f4`
- marbletime：`1797082397`
- cmdline：489 bytes，唯一键，8 核；`marblebringup=2 marblebatt=0 marblegpu=0`
  `marblelisten=0 marblereboot=1 marblebufs=30 marblehalcheck=1`
- 仅测试 OPEN/CLOSE/UNMAP；不 PREPARE/START、不提交 PCM、不开功放。
- 本地配置 26 场景、实际 adapter 62 检查及 136656 核心断言通过；
  严格 stub + ASan/UBSan 通过。新 overlay 从固定基线重放后逐字节一致。
- 完整 XNU compile/link/install 成功；raw 唯一 CNTP_CTL NOP；
  新 prelink 所有指针可解析，10 个封装内核段逐字节匹配，6 个关键 marker 唯一。
- recovery 身份及 HFSX 卷头预检通过；pre-ring total=160114、seq=241。

## 必须通过

1. raw 有效窗口与 text 逐字节一致，marbletime 恰为本轮身份，不接受旧 ring。
2. `halstream guard v2 pass=1 s1ap=3`，`halcfg v1 profile=2 pass=1`
   且 iova=0x1ffe8000 / hi=1 / tdm=7 / rb=1 / check=1。
3. `s1ap leaf=0x7c1 req=3`、S1 bank 配置实际执行，SHM 高字=1，
   SHM_PA=0xa2fe8000；不能出现 stage-2-skipped 取代 S1 配置。
4. `halstream graph v1 bytes=856 off=0x4000`；
   `halstream ctrl v1 open`、`close`、`unmap` 均有匹配应答 status=0。
5. `halcheck v1 open=1 close=0 unmap=0`。
6. 到达 `MARBLE GLINK: ===== done =====` 和 `MARBLE GLINK: PSCI SYSTEM_RESET`，
   回 recovery/Android 后成功拉取新日志。重启本身不算通过，必须有主动复位 marker。
7. 无 kernel panic / 非预期 reset；ampwrite / 旧 pcm tone / HAL periods 提交为 0。

## 失败处理

- OPEN 无回复但正常 timeout、系统能主动复位：记录拒绝，转本地查地址/回包，不当成功。
- 不回 adb 或 fastboot：只等本轮有限窗口，不能自动再 boot；挂死需要操作者长按电源。
- 无论通过/失败都先写 result 并提交，再决定下一轮；不修改本 criteria。
