# GPU 诊断快照（2026-12-10）

本目录保存 12 月 10 日 dxb 构建树的诊断快照。下表列出其中四个文件的主要改动。

| 文件 | 新增内容 |
|---|---|
| `NativeAdrenoSubmit.cpp` | 按 opcode 分解析 IB（INDIRECT / DRAWSTATE / BIN）；命中分类 exact64 / lowdword / partial20 |
| `NativeAdrenoVm.cpp` | fault 点扫 CBFRSYNRA(bank 0–63)；`last_fault_` 每次刷新；调 ring 表 dump |
| `NativeAdrenoPublish.cpp` | `native_adreno_dump_ring_tables()`：每 ring 的 `executedTable()` 与 `last_submitted` |
| `NativeAdrenoSubmit.h` | `ringForReport()` 访问器，供诊断读取 ring |

## 0372 起的重放顺序

标准补丁树本来就没有递归故障扫描，只需按序应用 `xnu/patches/`。本地实机树包含本目录的
历史快照和其他本地改动。在已有的 0371 实机树上先应用 `xnu/patches/0372-marble-gpu-ib-diagnostics.patch`，
随后仅在有 `NativeAdrenoScanIb` 的树上应用本目录的 `0372-overlay-ib-diagnostics.patch`。
不能在应用 0372 之后直接用旧快照覆盖新源码。`tools/test_gpu_ib_diagnostics.py` 分别验证两种基线。

缺省关闭提交时的命令内容读取。显式 `marbleibdiag=1` 才采集旧快照和递归扫描。
故障处理与提交校验始终保持开启。实机版 `IB1` 和 `LOCK1` 均须显示 `scan=0` 才可计入性能对照。
