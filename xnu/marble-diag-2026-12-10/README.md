# GPU 诊断快照（2026-12-10）

这四个文件是 **dxb 构建树里打完全部 marble 补丁之后**的版本，包含了本轮新增的诊断：

| 文件 | 新增内容 |
|---|---|
| `NativeAdrenoSubmit.cpp` | 按 opcode 分解析 IB（INDIRECT / DRAWSTATE / BIN）；命中分类 exact64 / lowdword / partial20 |
| `NativeAdrenoVm.cpp` | fault 点扫 CBFRSYNRA(bank 0–63)；`last_fault_` 每次刷新；调 ring 表 dump |
| `NativeAdrenoPublish.cpp` | `native_adreno_dump_ring_tables()`：每 ring 的 `executedTable()` 与 `last_submitted` |
| `NativeAdrenoSubmit.h` | `ringForReport()` 访问器，供诊断读取 ring |

**这些源文件由补丁生成、不受 git 跟踪**，所以无法直接产出 `git diff` 形式的增量补丁。
复现办法：先按正常流程应用 `xnu/patches/` 里的补丁，再把本目录的四个文件覆盖到对应路径。
后续应把它们整理成编号补丁（例如 `0366-marble-gpu-fault-instrumentation.patch`）。
