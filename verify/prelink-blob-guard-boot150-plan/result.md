# 结果：#150 —— prelink 遍历通了，系统进到 backboardd

判决：**A–D 全过，E 出现已知缺口（`com.apple.kpi.*`）**。
这是 prelink 第 2 段第一次不 panic，环上第一次有本轮证据。

## 证据（`logs/ring-prelink-boot150.txt`，身份 `marbletime=1796575676`）

```
:55  MARBLE PRELINK: blob 0xfffffe0004004000..0xfffffe0006dec039, 27395 pointers rewritten (slide 0)
:57  MARBLE PRELINK: plist 2107269 bytes at 0xfffffe39ef210000 served for __PRELINK_INFO,__info
:60  Kext com.apple.kec.corecrypto - library kext com.apple.kpi.mach not found.
:108 Kext com.apple.iokit.CoreAnalyticsFamily - library kext com.apple.kpi.mach not found.
:186 Kext com.apple.iokit.IOSurface - library kext com.apple.kpi.mach not found.
:248 Darwin Ignition Sequence Version 1.0.0 ... program: launchd
:597 |backboardd| objc[59]: Class _GCHapticEvent is implemented in both ...
```

| 判据 | 结果 |
|---|---|
| A 映射 + 重绑 | **通过**（27395 条，slide 0） |
| B plist 被伺候 | **通过**（2,107,269 B） |
| C `can't perform kext scan` 消失 | **通过**（全文件 0 次） |
| D 无 panic | **通过**；自动复位，ring 身份与本轮匹配 |
| E 依赖反馈 | **`com.apple.kpi.mach` 缺失**，corecrypto / CoreAnalyticsFamily / IOSurface 因此加载失败（`0xdc00800e`） |

也就是说：**OSKext 现在会解析我们喂进去的 prelink 索引、按依赖顺序尝试加载**，
这是 #141 之后一直没到过的位置。剩下的不是地址问题，是**闭包里那 7 个
`com.apple.kpi.*` 伪 kext 的条目被裁掉了**——13 个真 kext 里凡是依赖它们的都会停在
`0xdc00800e`（kOSKextReturnDependency）。

## 这一轮解决的三个真问题（#143→#150）

1. `OSKext::isInFileset()` 解引用 `kmod_info->address`（`0xfffffff004dfc480`）：
   kext 字节里仍有 Apple 地址，而 `kmod_info_t` 是 `pack(4)`，`address` 在偏移 **156**，
   8 字节扫描看不到 → 改为 **4 字节对齐全 blob 扫描**（rel 27,395 条）。
2. `ml_static_mfree` 页对齐断言：**不是** bootstrap 里的释放（那段在
   `CONFIG_KEXT_BASEMENT` 下没编进去），而是 `OSKext.cpp:2048` 给每个 prelink kext
   设了 `deallocFunction = osdata_phys_free`，释放时对 ApplePMGR 的区间
   （`BLOB+0x2de80`，size 99496）调 `ml_static_mfree` → 地址非页对齐且本就不该释放。
3. 修法：`marble_prelink_owns()` 判定保留空洞，`osdata_phys_free()` 命中即返回
   （`0323`）。blob 是 RAMDisk 映射，交还给 VM 会连活页一起回收。

## 遗留

- `marble_prelink_setup()` 仍会跑两次：`0320` 在 `bsd_init` 里调一次，`0321` 的 shim
  再调一次（shim 内的 `static setup_state` 只覆盖自己的路径）。目前两次是幂等的
  （rel 写的是绝对值），ring 里 `:169` 的 `54790` 就是它。应把闩锁移进
  `marble_prelink_setup()` 本体。
- 7 个 `com.apple.kpi.*` 条目：需要决定是补一份最小条目（指到内核自带的伪 kext），
  还是给它们准备实体。这是 IOGPUFamily 能否加载的直接前置。
- `0322` 的 `ml_static_mfree` 探针留着（只在不对齐时打印），对后续有用。
