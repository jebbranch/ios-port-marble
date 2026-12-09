# 内核 GPU 改动快照（2026-12-09）

来源：`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10/dxb/xnu/iokit/Kernel/arm/MarbleGpu`
状态：仅存在于本地构建树，尚未回灌补丁序列（计划 GPU 完全修好后合并进 0312/新增 0366）。

包含本轮关键改动：
- `NativeAdrenoVm.cpp` / `.h`：SMMU 故障就地恢复（endFault + recover，不再毒化）
- `NativeAdrenoSubmit.cpp`：`recover()` 路径与重放
- `NativeAdrenoPublish.cpp`：fail() 的 Fault 分支接入恢复
- `ArmSmmu4K/ArmSmmu4KProgram.c`：故障后状态镜像处理
- `MarbleAcceleratorES.cpp`：加速器用户客户端
