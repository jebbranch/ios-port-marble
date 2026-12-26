# 2026-12-09 13:10 — 参考前端第一次真正提交到 GPU（boot288）

接着 WorkBuddy 在 429 前的最后一步（"在 `darwin_queue_submit` 入口加 fprintf"）。

## 1. 断点定位：方法号/标志位撞车

- boot286：`turnip darwin submit: waits=0 signals=1 cmds=1` → 进了 KNL；
  但内核 `MARBLE ABI: method=5` 一次都没有 → 死在 KMD 之前。
- boot287：`kr=0xe00002c2 method=19 in=4080 tunnel=1 manifest=1 flags=0xb`
  （`kIOReturnBadArgument`）。

内核 ABI 与 Turnip 编进去的 ABI 不一致：

| 项 | 本内核 `NativeAdrenoABI.h` | Turnip 头文件 |
|---|---|---|
| 方法 19 | `BoCpuMapTask` | `SubmitManifest` |
| flags bit 3 (0x8) | `TaskCpuMap`（内核给 tunnel 客户端置这一位） | `SubmitManifest` |

于是 Turnip 把 4080 B 的 manifest 发到方法 19，内核按 `BoCpuMapTask` 尺寸拒绝，
前端只看到 `vkQueueSubmit2 → DeviceLost`。

**修复**：`patches/mesa/0003-turnip-darwin-kernel-abi-no-manifest.patch`
（manifest 改由 `TU_DARWIN_SUBMIT_MANIFEST` 显式开启，默认走方法 5）。

## 2. 结果（boot288）

```
turnip darwin submit: waits=0 signals=1 cmds=1
MARBLE ABI: method=5 in=3104/3104 out=8/8
MARBLE SUBMIT: #1 buffers=1 queue=0 wait=0 bytes=1148
marblemetalprobe: r0 completed status=4 err=- first=ab
```

`status=4` = Completed，读回 `ab` 与 fill 值一致：**参考前端的整套 Metal 对象图
（NBDevice/NBQueue/NBBuffer/NBEncoder）第一次把工作交到内核 CP 并正确完成。**

同一轮里 backboardd（渲染服务）也 `ref open -> device`，并有 #3–#5 三次真实提交
（buffers=2，1252/7612/1128 B），各自 method=6 等 fence 返回。

## 3. 新断点：CA 的 layered-pass 管线要渲染到 XR10 两平面面

backboardd 随后崩在 `Metal failed to build render pipeline`。诊断（boot289/290）：

```
NBPD v=downsample_blur_vert_lph f=downsample_4_frag_lph
NBPD c0 fmt=550 blend=1 write=15     ← MTLPixelFormatRGB10A8_2P_XR10
NBPD c1 fmt=550 blend=0 write=0
NBERR0 render pipeline: Translation { error: Unsupported(Unsupported { feature: Format,
       needs: NotImplemented, ... at Color(0) ...
```

- 550 = `MTLPixelFormatRGB10A8_2P_XR10`（扩展范围、两平面）。
- Turnip 侧拒绝点已定位：`metal2vulkan/src/pipeline/link/graphics.rs`
  的 `textured_fetches()` —— 片段函数通过 framebuffer fetch 读扩展范围附件，
  `ExtendedRange::of(pf).is_some()` 直接 `Unsupported::not_implemented(Feature::Format)`。
  （`needs: NotImplemented` 这一形式排除了"设备不支持某 VkFormat"的另一条路径。）

## 4. 试过并且**排除**的假设

| 假设 | 实验 | 结果 |
|---|---|---|
| 设备能力位 `supportsExtendedXR10Formats` 没被关掉，CA 因此选 XR10 | boot291/292/294 显式覆盖该 selector 为 NO | CA **从未查询**这个 selector；管线格式仍是 550。原 `installAnswers` 里"Poster 之外一律 0"的代码因 selector 不在 bridge 列表、且 `class_addMethod` 对继承方法被跳过而一直没生效——已修，但与本问题无关 |
| 我们误读了对齐/默认值 | boot290 打印所有 ≥500 的纹理创建与 pass 附件 | backboardd 崩溃前**没有创建过任何 ≥500 的纹理**，也没有开始过这样的 pass |
| XR10 来自某个表面导入 | 调用栈（boot293） | `QuartzCore+1039264` / `+1065808`（dispatch 队列）→ 是 QuartzCore 自己烘焙的管线，不是我们的纹理 |

## 5. 下一步的三个选项

1. **让 CA 不要选 XR10**：CA 的 layered pass 目标格式来自显示链（我们通过 GOP/DSI
   发布的显示配置）。内核侧把面板/显示能力报成 8-bit（BGRX）是"诚实"的解法，需要
   一次内核编译 + 1 次开机验证。
2. **Turnip 侧支持扩展范围附件的 framebuffer fetch**：`textured_fetches()` 放行
   XR 附件，让 AIR 自带的解码/写回路径生效。需要 metal-bridge CI 重编 + 实验。
3. **前端临时改写**：把管线描述符里的 XR 附件格式替换为普通格式（BGRA8/RGB10A2）
   再交给桥，用于判定"除此之外整条链是否已经能跑"。1 次开机即可判定，但不解决像素语义。

## 6. 预算

boot286–294 共 9 次，累计 **294/300**，剩 6 次。

## 7. 判决性实验（boot295/296）：管线墙塌了

前端把 ≥500 的附件格式换成 `MTLPixelFormatRGB10A2Unorm`（90）再交给桥：

- boot295 用了 52（不是合法 Metal 值）→ `color format 52 is not a Metal value`；
- boot296 用 90 → **`render pipeline refused` 0 次**，`Metal failed to build render
  pipeline` 中止消失。backboardd 开始成批渲染：

```
|backboardd| turnip darwin submit: waits=0 signals=1 cmds=4
MARBLE ABI: method=5 in=3104/3104 out=8/8
MARBLE ABI: method=6 ... ×9        ← 每帧提交后等 fence
```

累计提交从 5 次涨到 8 次（`MARBLE SUBMIT` 计数），说明**渲染服务真的在出帧**。

新的断点在渲染尾段：

```
MARBLE ABI FAIL: method=4 status=0xe00002ca     ← BoFree → kIOReturnIOError
CRASH backboardd sig 11 far=0x1b20  code 0xb
```

即 BO 释放失败后 backboardd 段错误（`far=0x1b20` 像"空指针 + 0x1b20 偏移"）。

**结论**：除"扩展范围附件的 framebuffer fetch"这一格式语义外，Metal → Turnip →
NativeAdreno → CP 的整条渲染链在渲染服务里是通的。剩下的两条修法：

1. **Turnip 侧**（推荐）：`textured_fetches()` 放行扩展范围附件，让 AIR 自带的
   解码/写回生效；用 metal-bridge CI 迭代，不占开机次数。
2. **显示侧**：让 CA 一开始就不选 XR10（来源未定位；内核/显示配置改动，占开机次数）。

预算：**296/300**，剩 4 次。

## 8. boot297：放行到下一层拒绝

金属侧的 XR 放行（bridge 补丁 0098）编译并上机后，拒绝原因从 `feature: Format`
变为 `feature: FramebufferFetch`——读已经放行，卡在"读 + 混合写"：
Vulkan 的整数格式不支持混合，要在着色器里做"取码→解码→混合→编码→写回"。

## 9. boot298：冻结的因果链（内核打点）

```
MARBLE FREE UNMAP FAIL: handle=79 bytes=65536 imported=1 status=0xe00002ca  (IOError)
MARBLE FREE UNMAP FAIL: handle=1  bytes=32768 imported=0 status=0xe00002d8  (NotReady, VM 已 poison)
MARBLE OPEN REFUSED: backboardd type=0x4147 capped=0 mount=1 opens=2
```

- `unmap` 的 IOError 来自 `NativeAdrenoVm::unmap` 的 `fail(status)`：**SMMU/上下文已 poison**；
  NotReady 则直接来自 `!attached_ || poisoned_`。
- 之后 `mount()` 失败 → 新连接拿不到 GPU → backboardd 重启后无法重新登录 GPU，画面冻结。
- `mount` 的三个失败点（createVm / core->open / setScope）都用 `native_adreno_mount_fail[]`
  记录，但这一轮只打印了 `mount=1`，下一轮再打印具体码即可区分。

结论：**先是一次 GPU 侧故障把 VM/ring poison，随后所有新连接被拒**。
最可疑的是格式替换造成的"管线说 RGB10A2、附件实为 XR10 两平面"的写入。

## 10. boot312–313：把参考项目的恢复链接到故障点上（不再冻结）

boot312 加了恢复计数打印，结论很硬：

```
MARBLE VM POISON: vm=… status=0xb stage=30 high=107 hangs=0 restarts=0 failed=0
```

`hangs=0` —— 参考项目的 `nativeAdrenoHangcheck`（500 ms 轮询）**一次都没触发**，
因为 SMMU 故障在下一次表操作（`observeCheap`）就被看到并毒化，远早于轮询周期。

boot313 把同一套恢复（`endFault` + `NativeAdrenoSubmit::recover`，即 msm 的
"context fault → GPU restart → replay"）**直接接到 `NativeAdrenoVm::fail()` 的 Fault 分支**：
恢复成功就不毒化该地址空间，调用方拿到 `kIOReturnBusy`（可重试），VM 继续可用。

```
MARBLE RECOVER NOW: status=0 result=0 fence=75  replayed=0 guilty=0 fsr=0x80000002 far=0xc002c000
MARBLE VM FAULT RECOVER: vm=… recovered=0
```

整轮统计（boot313）：

| 指标 | boot306/311（毒化） | boot313（就地恢复） |
|---|---|---|
| VM POISON | 16 | **0** |
| backboardd 崩溃 | 20+ | **0** |
| OPEN REFUSED | 14 | **0** |
| GPU 重启成功 | 0 | 13 次（`status=0`） |

另一个重要线索：故障地址的低 20 位**恒为 `0x002c000`**，高位各不相同
（`0xc002c000` / `0x6002c000` / `0xa002c000`）——说明越界访问落在
"某个基址 + 0x2c000"，基址随客户端/提交变化，而不是固定常量。
这为后续定位那个野地址提供了明确形状。

## 11. 用户实机确认（2026-12-09 16:13）

> "没有任何问题，不会冻结了（除了闪屏）"

即：渲染服务不再因为一次 GPU 故障而永久失去 GPU；每次故障由一次 GPU 复位恢复，
表现为闪一下。**待办**（GPU 完全修好再做）：

1. 消掉周期性的 GPU 复位：故障地址恒为 `基址 + 0x2c000`，需定位哪条命令写坏了基址；
2. XR10 附件的 framebuffer fetch + blend（目前用"管线格式替换"绕过，颜色不保证正确）；
3. 内核侧改动目前**只存在于本地构建树**（`dxb-build-10`），尚未回灌到仓库的
   `xnu/patches/0312-*.patch`。回灌时要带上的改动清单：
   - `NativeAdrenoVm::fail()`：Fault 分支改为先调用 `native_adreno_recover_now()`，
     成功返回 `kIOReturnBusy`（不毒化）；
   - `NativeAdrenoPublish.cpp`：新增 `native_adreno_recover_now()`（endFault + recover），
     以及 hangcheck/恢复的日志；
   - `NativeAdrenoGpuContext::createVm()`：attach 前清共享 bank 的 sticky FSR；
   - `Abandon` 路径（`NativeAdrenoVm::abandon`、`NativeAdrenoTablePages::abandon`、
     `NativeAdrenoMemory::abandon`、`destroyVm`/`clientClose` 的强制放弃）——
     boot313 之后不再是必需，但可作为"客户端已死"时的兜底；
   - 诊断打印：`MARBLE VM MAP/FAULT`、`MARBLE IB SCAN`、`MARBLE FAULT IB`、
     `MARBLE SUBMIT VM`、`MARBLE HANGCHECK/RECOVER`、`MARBLE SMMU OBSERVE/CLEAR`、
     `MARBLE OPEN REFUSED`。
