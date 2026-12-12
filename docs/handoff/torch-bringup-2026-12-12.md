# 手电筒（PM8350C flash LED）bring-up 记录 — 2026-12-12

## 结论：软件序列全对，卡在供电

驱动 `bsd/dev/marble_torch.c`，boot-arg 分级：
`marbletorch=1` 探测 / `2` 点亮 N 秒 / `3` 保持 / `4` 扫通道 / `5` 寄存器 dump。

已验证（`logs/ring-torch4/5.txt`）：

| 检查 | 结果 |
|---|---|
| SPMI 通道（sid 2, periph 0xee） | ✅ 通的（白名单已放开） |
| `TYPE(0x04)` | `0x18` ✅ 期望值 |
| `SUBTYPE(0x05)` | `0x07` ✅ 四通道 |
| `STATUS1/2(0x06/0x07)` | `00` ✅ 无开路/短路 |
| 通道 0/1/2/3 逐个点亮 | 写入全部成功（读回校验通过），**四个都不亮** |

点亮后寄存器状态：

```
0x42 ITARGET0    = 09    125 mA 目标
0x46 MODULE_EN   = 80    模块使能
0x49 IRESOLUTION = 00    12.5 mA 步进
0x4e EN_LED_CTRL = 01    通道 0 使能
0x10 INT_RT_STS  = 30    ← 点亮前是 00，点亮后报两个告警位
```

## 判断

`INT_RT_STS = 0x30` 在点亮后立刻出现，而 STATUS1/2 无故障、所有使能位都写进去了，
说明**不是配置问题，是 VPH（升压输入/headroom）不够**——LED 驱动升不上去。

marble DT 里有 `pm8350_vph_pwr` / `pm8350b_vph_pwr` 等一组 VPH 轨。Android 侧是
先由 regulator 框架把 VPH 拉起来再写闪光灯寄存器的，我们目前只做了后者。

## 下次继续的三步

1. 从 Android 的 `qcom,pm8350c-flash` 驱动源码确认 `INT_RT_STS` 的位定义
   （0x30 到底是不是 VPH_LOW / ILIM），避免误判
2. 查 DT 里 flash 节点引用的 supply（`vdd`/`vph`），用 SPMI 把这个 regulator 打开
3. 再跑 `marbletorch=2`；若仍不亮，dump 对比 regulator 打开前后的差异

## 附带产出

- `docs/handoff/refs/hakios-torch.md`：HakiOS 的实现分析（含用户态注入 mediaserverd 的做法）
- SPMI 白名单现在允许 `sid 2 / 0xee`（读 + 写）
