# Handoff — Metal / AGX accelerator（2026-12-08 早）

写完这一刻的状态、怎么继续、以及哪些结论是**实机验证过**的。

---

## 0. 一句话现状

- **阶段① 完成**：Metal/渲染进程能发现并打开我们的 accelerator（实机证据见 §3）。
- **阶段② 卡在语义**：调用序列与尺寸拿到了，但 Apple AGX ABI 的字段含义/selector 语义
  没有可用的信息源，暂时无法继续实现（详见 `questions-2026-12-08.md`）。
- **boot230 已打好镜像、等上机**（`images/diag-metal230.img`，含 0361–0363 + 新探针）。
  这一轮要回答三件事：`task_get_bootstrap_port` 是否正常（Metal 在 `IOMasterPort` 就退的假设）、
  有没有 `type 0x8000001` 的 open、selector 6/13 的标量实参。

预算：**229/300** 次开机（boot230 未计入）。

---

## 1. 环境（这些不变，别重新摸索）

| 项 | 值 |
|---|---|
| 代码仓 | `/Users/huxiaoshi/Desktop/marble-ios/work/xnu-gh` |
| 构建树 | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10/dxb` |
| 构建 | `cd /Users/huxiaoshi/WorkBuddy/2026-12-06-21-48-18/.workbuddy/tmp && TMPDIR=$PWD bash build_local.sh`（约 4 分钟） |
| 打镜像 | `KERNEL=out/kernel.local CPUS=8 bash scripts/mkimage.sh marbleprelink=1 marblegpu=2 marblegpudelay=2000` |
| 开机 | `bash scripts/boot_one.sh images/diag-metalNNN.img metal-bootNNN`（约 3 分钟回日志） |
| 设备 | **Android 手机**（Snapdragon，Adreno 725）通过 `fastboot boot` 跑 XNU；SERIAL `2aa26095` |
| 日志 | 内核把 ring 写在 userdata 尾部 4 MiB，`scripts/pull_logs.sh` 取；需 TWRP/root adb |
| 镜像 | 103 MB、以 `ANDR` 开头的 Android boot image（kernel + 我们的 fwblob） |

**必备的两步手工操作**（每次构建后）：

1. `cp fakeroot/System/Library/Kernels/kernel.development.marble out/kernel.local`
2. NOP 掉 CNTP 的 `28e21bd5` → `1f2003d5`（`python3` 一行，见 §6）

否则 `mkimage.sh` 会 `refusing: kernel still has 1 unpatched MSR CNTP_CTL`。

还有两个**构建树的坑**（与内核改动无关，重跑构建时才需要）：

1. `0019/0020` 暂存脚本见到已存在目录就 `refusing to overwrite`，先删
   `xnu/bsd/pthread/marble_libpthread`、`xnu/libkern/crypto/marble_bearssl`；
2. `0026-stage-hfs.sh` 同样会拒，但 `bsd/marble_hfs` **不能删**（`0026-*.patch` 的
   `config/MASTER` hunk 已应用过会整条跳过，删了就把兼容头文件一起丢了）——
   把脚本里那句 `raise SystemExit(...)` 就地改成 `raise SystemExit(0)`。
3. 强制重链要删 `build/xnu.obj/DEVELOPMENT_ARM64_MARBLE/kernel.development.marble`
   和同目录 `bsd/DEVELOPMENT/marble_prelink.o`，否则 "already built" 直接跳过。

`mkimage.sh` 还需要 `D22AP_ADT`：本机在
`/Users/huxiaoshi/Desktop/marble-ios/work/xnu/research/ipsw-x/d22ap.adt`
（仓库里 `research/` 不存在，必须用环境变量指过去）。

---

## 2. 本轮补丁（0340–0360，全部本地提交、**未 push**）

| 补丁 | 作用 |
|---|---|
| 0340 | 从 fwblob 把插件 bundle 落到 `/System/Library/Extensions/NativeAdrenoMetal.bundle` |
| 0341 | boot200 的两个 prelink 钩子（复原） |
| 0342/0343 | trace 软偏移、alias 映射后再探针（复原） |
| 0344 | PRNG 只注册一次（复原，#207 起 parity 靠它） |
| 0345 | accelerator 记录谁读 `MetalPluginName`、谁 open |
| 0346 | 服务可按 boot-arg 选择 `IOAcceleratorES` / `IOAccelerator` |
| 0347 | 安装探针 `/usr/libexec/marblemetalprobe` + 把 shim 一起下发 |
| 0350 | accelerator 用 `matchPropertyTable` 认领类名（**无效**，见 §4） |
| 0351 | `copyExistingServices` 类名枚举零结果时，退化为按 `IOClass` 属性匹配（**关键**） |
| 0352 | 打印每条匹配请求（`MARBLE MATCH:`） |
| 0353 | 一次发布四个名字的服务（ES/IOAccelerator/AGXAccelerator/IOGPU） |
| 0354 | 真正的 user client，`externalMethod` 记录 selector/尺寸；修 proc name |
| 0355–0357 | 逐个放行 sel 2 / 0 / 4 / 33 / 34 |
| 0358 | 全部 selector 一律成功（探测"全 yes 会怎样"） |
| 0359 | dump struct 输入前 64 字节（**结果为空**） |
| 0360 | 同一插件再装一份为 `AGXMetalA11.bundle` |
| 0361 | 0351 的 `IOClass` 属性退化收紧为只对四个 GPU 名字生效（**未上机**） |
| 0362 | 只发布一个 accelerator，名字用静态分析钉死的 `IOAcceleratorES`（**未上机**） |
| 0363 | 打印全部标量（含 selector 6/13）+ 完整 32 位 open type（**未上机**） |

`0319` 里新增了 fwblob 槽位：`metalprobe.bin`、`shim.bin`。

---

## 3. 实机验证过的事实（可直接引用，不用重跑）

```
# boot221
accelerator published as IOAcceleratorES / IOAccelerator / AGXAccelerator / IOGPU
MarbleGPU: NativeAdrenoAccelerator user client requested by ? (type 1)   ×2

# boot222（proc name 修好后）
MarbleGPU: AGXAccelerator open by backboardd (type 1)
MARBLE ABI: sel=2 scalarIn=0 scalarOut=0 structIn=0 structOut=536
MarbleGPU: IOGPU open by runningboardd (type 1)

# boot223/224
sel=2 (536) → sel=0 (64) → sel=4 (32) → sel=33 (2 scalars) ×5
sel=33 a=0x4724e400 b=0x4e200   （用户地址样式 + 长度）
sel=34 a=0xd8 b=0x2

# boot226（0358 全接受）
一轮 120 次调用：34×84、33×30、4×2、2×2、0×2 —— 客户端在持续提交

# boot227/229
MARBLE IN: 一条都没有 → 客户端不使用结构体输入
MTLCreateSystemDefaultDevice -> nil（即使 bundle present、0/20/40s 三次尝试）

# boot230（0361–0363 + 新探针；只发布 IOAcceleratorES）
MarbleGPU: accelerator published as IOAcceleratorES (registry says IOAcceleratorES)
marblemetalprobe: task_get_bootstrap_port -> 0 bootstrap=0 mainPortDefault=0
marblemetalprobe: match IOAcceleratorES    -> 0xa0f  (MetalPluginName = NativeAdrenoMetal)
MARBLE MATCH: asked <IOProviderClass=IOAcceleratorES>   ← 这一条是 Metal 自己发的
marblemetalprobe: MTLCreateSystemDefaultDevice -> nil name=-
MarbleGPU: <无任何 open>
```

**boot230 推翻与确立的东西**：

1. **`IOMasterPort` 不是瓶颈**。探针进程的 `bootstrap=0`（shim 拉起的任务没有 bootstrap
   端口），但 `MTLCreateSystemDefaultDevice` **确实发出了**
   `IOServiceMatching("IOAcceleratorES")`（日志里多出来的那条 match），说明 Metal 已经走过
   `IOMasterPort`。静态分析里"在 IOMasterPort 就退出"的推断在实机上不成立，
   之前"Metal 不查 IORegistry"和"bootstrap 坏了"两种解释都可以划掉。
2. **匹配链是通的**：服务能按 `IOAcceleratorES` 被匹配到，属性 `MetalPluginName` 读得到
   （0361 的收窄 fallback 仍然有效）。
3. **拒绝发生在 Metal 内部、open 之前**：整轮开机没有任何 accelerator 的 user client
   open。Metal 拿到服务后要么没加载 bundle，要么加载了但
   `isSubclassOfClass:_MTLDevice` 不通过——我们的主类现在是
   `NativeAdrenoMetalDevice : NSObject`（`userland/metal/MarbleMetalPlugin.m:37`），
   按静态结论这条检查必挂。
4. **CA 那条路消失了**：0362 不再发布 `AGXAccelerator` 之后，这一轮 backboardd 没有 open
   任何东西——证实之前那次 `AGXAccelerator open` 只是撞上了我们伪造的名字，不是真实 GPU 路径。

# boot231（同一内核，探针自己走插件那两步）
marblemetalprobe: plugin bundle found principal=NativeAdrenoMetalDevice
marblemetalprobe: [bundle load] -> ok
marblemetalprobe: dlopen -> ok
marblemetalprobe: class NativeAdrenoMetalDevice=0x1003c40c0 _MTLDevice=0x210d74a68 subclass=0 super=NSObject
```

**boot231 把 nil 的原因钉死了**：bundle 能加载、`dlopen` 成功、类的名字对得上、
`_MTLDevice` 这个类在 Metal.framework 里**确实存在**，唯一不满足的就是
`[NativeAdrenoMetalDevice isSubclassOfClass:_MTLDevice] == 0`（父类是 `NSObject`）。
Metal 的 `_MTLRegisterDevices` 在这里就 `continue` 掉了，所以既没有 user client open，
也没有任何插件日志——和我们看到的现象完全一致。

**因此阶段②的真正入口不是 ABI，而是"做一个 `_MTLDevice` 子类"**：`_MTLDevice` 没有公开头，
只能用 `objc_allocateClassPair(NSClassFromString(@"_MTLDevice"), "NativeAdrenoMetalDevice", 0)`
在 `+load` 里动态造，然后由 Metal 用 `-initWithAcceleratorPort:` 实例化。

# boot232（同一内核，探针试动态子类 + 真端口）
marblemetalprobe: allocateClassPair(_MTLDevice) -> 0x10de085f0 subclass=1
marblemetalprobe:   instanceSize=528 sizeOf _MTLDevice=528 hasInit=1
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x8000001, pid 24)
marblemetalprobe: IOServiceOpen(type 0x8000001) -> 0 conn=0xa53
marblemetalprobe: -initWithAcceleratorPort: raised NSInvalidArgumentException:
    -[MarbleProbeDevice initWithAcceleratorPort:]: unrecognized selector
```

**boot232 三条结论**（都是这一步需要的）：

1. **动态子类可行**：`objc_allocateClassPair(_MTLDevice, ...)` 成功，`isSubclassOfClass:`
   为真，实例大小 528 B 与 `_MTLDevice` 一致——插件用这个办法就能过 Metal 的检查。
2. **Metal 的 open 类型是 `0x8000001`**，我们内核（0363 放行后）接受，`IOServiceOpen`
   返回 0——插件拿到端口后能真的建立连接。
3. **`_MTLDevice` 自己不实现 `-initWithAcceleratorPort:`**（unrecognized selector）。
   也就是说这个方法本来就该由插件类实现，Metal 只负责 `alloc` + 调它。这反而说明
   路线 B 的门槛比预想低：插件只需"是 `_MTLDevice` 子类 + 实现这个 init"，
   后面的难点才是 `_MTLDevice` 的其余私有方法（命令队列、资源、提交）。

**结论（由 boot230 收口）**：iOS 16.7 的 Metal 确实查 IORegistry，入口是
`IOServiceMatching("IOAcceleratorES")`（静态反汇编 + boot230 实机 match 日志双重确认），
且它在启动时**成功走过了 `IOMasterPort`**。因此 nil 的原因只剩"拿到服务之后的插件环节"，
不再需要怀疑端口。剩下要分的两种可能（bundle 没加载 / 主类不是 `_MTLDevice` 子类）
由 boot231 的探针直接回答。

---

## 4. 走过的死胡同（别重复）

| 尝试 | 结果 |
|---|---|
| 把类改名成 `IOAcceleratorES` | panic（该名字在本内核被占用，boot197/215） |
| 只改 `IOClass` 属性 | 匹配仍 0（matching 比的是 metaClass 名） |
| 重写 `matchPropertyTable` | 无效（匹配不走这条） |
| 发布 `AGXMetalA11.bundle` | Metal 仍 nil |
| 探针延迟重试 | 仍 nil；且 shim 子进程在 early boot 后可能被回收（只看到 attempt 0） |

---

## 5. 参考项目为什么帮不上

`refs/FoXLinne-UniXNU_marble` 的 `NativeAdrenoPublish.cpp` 里那 18 个 selector
（`NativeAdrenoMethod*`）是**它自己插件与内核的私有协议**，不是 Apple AGX ABI。
它走的是"自研 Metal 插件"，而本机 16.7 的 CA 走的是"Apple AGX 内核 ABI"——两码事。

---

## 6. 常用命令片段

```bash
# 每次构建后
cd /Users/huxiaoshi/Desktop/marble-ios/work/xnu-gh
cp /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10/dxb/fakeroot/System/Library/Kernels/kernel.development.marble out/kernel.local
python3 - <<'PY'
p='out/kernel.local'; d=bytearray(open(p,'rb').read())
pat=bytes.fromhex('28e21bd5'); repl=bytes.fromhex('1f2003d5')
offs=[];i=0
while True:
    j=d.find(pat,i)
    if j<0: break
    offs.append(j); i=j+1
assert len(offs)==1
d[offs[0]:offs[0]+4]=repl; open(p,'wb').write(d)
PY
python3 tools/prelink_build.py /Users/huxiaoshi/Desktop/marble-ios/work/iphone-x-recon/artifacts/kernelcache-20H392.macho out/kernel.local --out-dir out/prelink
```

```bash
# 读设备上的 iOS 根（HFSX），先拉 catalog 做成本地稀疏卷
python3 - <<'PY'   # 在 work/iphone-x-recon/hfs 下
import hfsread as H
head=H.adb_read(H.VOL_OFF, 16384); open('/tmp/iosroot.head','wb').write(head)
with open('/tmp/iosroot.sparse','wb') as f:
    f.truncate(4194304*4096); f.seek(0); f.write(head)
    for i in range(0, 32768, 2048):
        f.seek((183682+i)*4096); f.write(H.adb_read(H.VOL_OFF+(183682+i)*4096, 2048*4096))
PY
LOCAL_END=17179869184 python3 hfsread.py /tmp/iosroot.sparse ls /System/Library/Extensions
```

注意：`adb reboot recovery` 后 adbd 才是 root（Android 正式版没有 root）。

---

## 7. boot233：插件改成真正的 `_MTLDevice` 子类（已备好镜像，未上机）

boot232 之后，"nil 的原因"已经收敛到一件事：**插件主类不是 `_MTLDevice` 子类**。
本轮就做这一步，`images/diag-metal233.img` 已打好：

- 插件 `+load` 用 `objc_allocateClassPair(_MTLDevice, "NativeAdrenoMetalDevice")` 建类，
  实现 `-initWithAcceleratorPort:`（`0x08000001` open 成功后返回 `self`），
  外加 `name/registryID/hasUnifiedMemory/recommendedMaxWorkingSetSize/maxBufferLength/
  supportsFamily:/newCommandQueue`；
- `methodSignatureForSelector:` + `forwardInvocation:` 兜住 `_MTLDevice` 私有面上
  没实现的 selector，避免 `doesNotRecognizeSelector:` 杀掉调用进程；
- 设备被静态强引用持有：本机实测 `_MTLDevice` 的 `-dealloc` 会对零值 ivar 调
  `dispatch_release(NULL)`（`libdispatch dispatch_release +12` 段错误），
  释放设备会崩掉释放它的进程；
- **每个阶段都用 `IOServiceOpen` 的特殊 type 打进内核 ring**（`0x4d0000xx`），
  因为 os_log 取不回来，ring 是我们唯一能读的日志通道。

本机离线验证（macOS 同源编译 + 宿主进程）：`+load` 建类成功、`subclass=1`、
实例大小与基类一致、open 失败时干净返回 nil、未知 selector 被兜住不崩。

判据与每种失败对应的下一步见 `verify/metal-boot233-plan/criteria.md`。

### boot233 结果（已上机）：链子全通，卡在协议

```
0x4d000001  Metal 自己加载了我们的 bundle、+load 跑了
0x4d000002  设备类建成并注册
0x4d000011  Metal 调到了 -initWithAcceleratorPort:（isSubclassOfClass: 已过）
0x8000001   我们用 Metal 自己的类型 open
0x4d000012  open 成功，init 返回非 nil
failed assertion [newDevice conformsToProtocol:@protocol(MTLDevice)] at line 834 in MTLAddDevice
```

所以：**Metal 会加载 bundle、动态 `_MTLDevice` 子类有效、`0x08000001` 的 open 成功**，
唯一缺的是设备对象要声称符合 `MTLDevice` 协议（子类关系不等于协议符合）。
修法是 `class_addProtocol(device, @protocol(MTLDevice))`，本机实测能把
`conformsToProtocol:` 从 0 翻到 1（它读协议表，不读方法表）。

`images/diag-metal234.img` 已备好，判据见 `verify/metal-boot234-plan/criteria.md`，
过程记录见 `verify/metal-boot233-plan/result.md`。

### boot234 结果：协议有两道，第二道是私有 `MTLDeviceSPI`

断言从 834 行挪到 835 行：`MTLDevice` 过了，`MTLAddDevice` 紧接着检查
`@protocol(MTLDeviceSPI)`。所以 0345 那一步不是"某个 ABI 没实现"，而是 Metal 对
设备对象自述的完整要求。

顺带在实机上证实：**backboardd（CoreAnimation）和 mediaserverd 都真的在调
`MTLCreateSystemDefaultDevice`**（各自 6 次 / 12 次走到我们的插件）。
代价是这两轮 SpringBoard 没起来——backboardd 崩在 MTLAddDevice 的 respawn 循环里。
**只要插件返回非 nil 设备，UI 就起不来**，直到两道协议检查都过。

修法：`class_addProtocol(objc_getProtocol("MTLDeviceSPI"))`，再加一层
`-conformsToProtocol:` 兜底（名字以 `MTLDevice` 开头一律 YES），
避免以后为 `MTLDeviceSPI2` 之类再花开机预算。

### boot235 结果：**M0 达成**

```
marblemetalprobe: MTLCreateSystemDefaultDevice -> device name=Marble Adreno 725
marblemetalprobe:   registryID=0x100000150 unified=1 maxBufferLength=268435456 apple7=1
marblemetalprobe: newCommandQueue -> nil
```

探针进程零崩溃，834/835 两道协议断言都没再出现，整轮没有任何 AGX/IOGPU 私有 selector
被调用——**到 M0 为止我们面对的全是 Metal.framework 的公开对象契约，Apple 的 GPU ABI 还没进场**。

M1 的缺口很具体：`newCommandQueue` 返回 nil，backboardd 拿到 nil 就解引用空指针
（`sig 11 far 0x0`），所以 **SpringBoard 仍然起不来**。UI 要活，CA 的整条路径
（queue → command buffer → encoder → drawable）都得有可用对象，也就是要开始接
m2v（metal2vulkan + Turnip）那一层，而不是继续加假对象。

见 `verify/metal-boot235-plan/result.md`。

## 8. 下次开工的顺序建议

0. **先把手机接上、开机**：`images/diag-metal235.img`（17:10），
   `bash scripts/boot_one.sh images/diag-metal235.img metal-boot235`；
   日志里只看两行：还有没有 `conformsToProtocol` 断言、`MTLCreateSystemDefaultDevice ->`。
1. 读 `questions-2026-12-08.md` 与 **`METAL-DISCOVERY-STATIC-2026-12-08.md`**（后者用本地
   共享缓存反汇编，已把 Q1 钉死，并指出 `IOMasterPort` 是 nil 的第一嫌疑）；
2. 若 boot230 的 bootstrap 正常而 Metal 仍 nil：说明 `IOMasterPort` 不是瓶颈，
   回到"服务能被 `IOAcceleratorES` 匹配、属性齐全、插件 `_MTLDevice` 子类"三件事上逐项排除；
3. 若要继续内核 ABI：dyld 缓存已能直接按 VA 反汇编（`dsc/` 工具链），不需要先导出；
4. 路线 B（自研 `_MTLDevice` 插件）是正解，且不依赖"强制加载"hack——见静态结论 §2。

所有改动：`git log --oneline -30`；最新提交在 `abi/README.md` 与本文档。
