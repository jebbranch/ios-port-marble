# 判据表：kpi 伪 kext 作为无代码库注册——第 151 次开机

开机前冻结。唯一变量：`prelink.plist` 从 13 条变为 **20 条**
（13 个真 kext + 7 个 `com.apple.kpi.*` 无代码条目）。

## 做法

Apple 的 `com.apple.kpi.*` 是伪 kext：只有标识符/版本/`OSBundleLibraries`，
"可执行体"其实在 Apple 的内核镜像里，不在我们映射的那片区域。XNU 对这种情形有哨兵：

```c
// OSKext.cpp:1973
if (addressNum && addressNum->unsigned64BitValue() != kOSKextCodelessKextLoadAddr) {
```

`kOSKextCodelessKextLoadAddr = 0x7FFFFFFFFFFFFFFF`（`OSKextLibPrivate.h:66`）。
把这 7 条的 `_PrelinkExecutableLoadAddr` 与 `_PrelinkExecutableSourceAddr` 设成该哨兵、
`_PrelinkExecutableSize` 与 `_PrelinkKmodInfo` 设 0，OSKext 就只登记为库、不构造 OSData，
既不读也不释放任何内存。

plist：2,107,269 → **2,116,394 B**；`prelink.bin` / `prelink.rel` 未变（27,395 条）。

## 参数

- 内核：与 #150 同一份（`269d421` + 0322 探针），CNTP NOP `0x48b348`
- 镜像：`marbletime=1796576421`

## 判据

| # | 判据 | 通过条件 |
|---|---|---|
| A | prelink 仍然一遍 | `27395 pointers rewritten (slide 0)`，**没有** 54790 |
| B | plist 大小 | `plist 2116394 bytes ... served` |
| C | **`library kext ... not found` 消失** | 全 ring 0 次 `not found`（这是本轮的主判据） |
| D | kext 不再因依赖失败 | 无 `0xdc00800e`（`kOSKextReturnDependency`） |
| E | 走到哪 | 进用户态到 backboardd / 新错误（记录原文）/ panic |
| F | 不新引入释放问题 | 无 `MARBLE MFREE`、无 `machine_routines.c` 断言 |

## 判定

- **A、B、C 过、D 过** → 13 个 kext 的依赖全部解析，进入真正的 load 阶段；
  接下来看 `IOGPUFamily` 是否 load（`0xdc008011` 应变成别的值或消失）。
- **C 过但出现 `incompatible version`** → 版本不满足：kpi 的
  `OSBundleCompatibleVersion` 需要按依赖方要求补（`com.apple.kpi.bsd` 要求 18.0.0、
  `mach` 要求 11.2/8.0/9.0.0b1 等），下一轮单独处理。
- **C 不过（仍 not found）** → 哨兵没生效（plist 没进镜像或字段名不对），先核对镜像里的
  `0x7fffffffffffffff` 出现次数（应为 7 × 2）。
- **出现新 panic 且 `far` 在 blob 内** → 说明某个"真 kext"的元数据字段指向别处，按地址反查。

## 非判据

- `MARBLE LOG: sync timeout`：bootstrap 阶段 UFS 未起，已知无害。
- `ml_static_mfree` 探针只在不对齐时打印；本轮不应出现。
