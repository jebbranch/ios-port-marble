# boot243 判据：Turnip 上设备，看 GPU 是否被用户态驱动起来

- 内核：CI run `48089885710` 的产物（sha `179b6749`，0361–0363 已回到被跳过状态），`strings` 里能看到
  `MARBLE METAL: turnip staged error=%d bytes=%u`
- 载荷：`metal.bin` 13 MB（带 metal2vulkan 桥）+ `libvulkan.bin` 17.9 MB（Turnip）
- 预算：**243/300**（boot242 用掉一次，prelink panic）

## 判据（按顺序）

| 标记 / 行 | 含义 |
|---|---|
| `MARBLE METAL: turnip staged error=0 bytes=17932592` | Turnip 已铺进 bundle |
| `0x4d000041` | 桥已链接（上一轮已有） |
| **`0x4d000042`** | **`nmb_device_open` 成功——Vulkan 设备打开** |
| `0x4e...` / `0x4f...` | 仍失败；两个标记拼起来是原因前 6 个 ASCII |
| `MarbleGPU: checkpoint=...` | 内核 GPU 栈仍正常 |

PASS：出现 `0x4d000042`。
PARTIAL：出现 `turnip staged error=0`，但 `nmb_device_open` 仍失败——说明库加载了，
卡在 Turnip 与内核 ABI 之间（下一步看 `0x4e/0x4f` 拼出的原因，以及
`/private/var/tmp/marble-bridge.txt` 的全文）。

## 与 boot242 的差别

boot242 panic 的原因：0361–0363 三张补丁原本是 corrupt、一直被 dxb 跳过，
boot241 及之前的内核里**根本没有它们**；boot242 里我"修好了"它们的 hunk 头，
于是第一次真的被应用——0361 重写 `iokit/Kernel/IOService.cpp` 的属性回退路径，
正好在 kext 加载路上，prelink 阶段 data abort。这次它们回到被跳过状态，
内核 = boot241 的行为 + 0364（Turnip staging）一个变量。

## 风险

- 镜像从 116 MB 涨到约 134 MB；
- 17.9 MB 的 dylib 若 dlopen 失败（签名/架构/依赖），会在标记里体现为 `lib`/`ope` 之类；
- Turnip 首次打开设备可能触发内核侧 SMMU/ring 的真实路径，**这是第一次真正用到它们**，
  有 panic 的可能——若 panic，ring 里最后一条 checkpoint 就是断点。
