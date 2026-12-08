# boot241 判据：把 metal2vulkan 后端链进插件，看它能不能在 Metal 的进程里跑起来

- 设备：`2aa26095`，镜像待打包（预计 ~117 MB，插件从 108 KB 变成 13.5 MB）
- 后端：`libadreno_metal_bridge.a`（CI run `48057749763`，125 MB，`-dead_strip` 后 13.5 MB）
- 预算：**240/300 已用，这是 #241**

## 这轮改了什么

1. `userland/metal/bridge/NativeMetalObjects.h`：C ABI 头（230 个 `nmb_*`），从参考项目搬入；
2. `userland/metal/bridge/marble_bridge.c`：薄胶水，`nmb_device_open("libvulkan_freedreno.dylib",
   "/private/var/tmp/marble-metal-cache")`，失败时把原因带回；
3. `userland/metal/bridge/marble_bridge_absent.c`：没链后端时的同名实现（`bridge not linked`），
   让同一份源码两种构建都能过；
4. 插件在 `-initWithAcceleratorPort:` 里、open 成功之后调用它，并用 ring 标记报告结果。

## 判据

| 标记 | 含义 |
|---|---|
| `0x4d000041` | 后端**已链接**（`nmb_device_open` 是定义符号，不是弱引用） |
| `0x4d000042` | `nmb_device_open` 成功，Vulkan 设备打开了 |
| `0x4d03xxxx` | 失败，`xxxx` 是原因前 3 个字符的 ASCII |

`0x4d03xxxx` 的读法（把后 6 位十六进制当 ASCII）：

| 标记尾 | 读作 | 含义 |
|---|---|---|
| `627269` | `bri` | bridge not linked（没链进去，构建问题） |
| `6c6962` | `lib` | Vulkan loader 加载失败（**最可能**：系统里没有 libvulkan） |
| `6f7065` | `ope` | 走到 runtime 了，但设备打开被拒 |

PASS 的最低要求：**出现 `0x4d000041`**，说明 Rust 静态库在这台 iOS 16.7 上能加载、
能被 Metal 的进程调用。若同时出现 `0x4d03xxxx` 且读作 `lib`，那就是"缺 Vulkan 驱动"，
下一步是编 Turnip（`libvulkan_freedreno.dylib`），而不是修插件。

同时要确认没有退化：队列标记 `0x4d000022/23` 仍在，`MTLCreateSystemDefaultDevice -> device` 仍是设备。

## 风险

- 插件从 108 KB 变成 13.5 MB，fwblob 与镜像都变大；若 `fastboot boot` 因镜像尺寸出问题，
  退回不带后端的构建即可（`bash build.sh` 不设 `BRIDGE_LIB`）。
- 后端在**每个**用到 Metal 的进程里都会尝试打开设备（backboardd、mediaserverd…）。
  没有 Vulkan 时应当快速失败；若出现卡住/崩溃，ring 的最后一条标记就是断点。
