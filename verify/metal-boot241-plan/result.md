# boot241 结果：Rust 后端在 iOS 16.7 的 Metal 进程里跑起来了

- 镜像：`images/diag-metal241.img`（121,626,624 B，比上轮多 13.4 MB）
- ring：`logs/ring-metal-boot241.txt`
- 预算：**241/300**

## 证据

```
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d000041, pid 24)   ← 后端已链接
MarbleGPU: IOAcceleratorES open by marblemetalprobe (type 0x4d57756c, pid 24)   ← 失败标记（见下）
marblemetalprobe: MTLCreateSystemDefaultDevice -> device name=Marble Adreno 725
marblemetalprobe:   acceleratorPort=0xa07
marblemetalprobe: newCommandQueue -> queue (MarbleCommandQueue)
```

`0x4d000041` 不只出现在探针进程，backboardd、mediaserverd 以及后续每个 respawn 的实例都有
（pid 24/31/60/218/226/239/246/249/260/265…）。**13.5 MB 的 Rust 静态库在这台 iOS 16.7
上加载、被 Metal 的进程调用，没有崩、没有卡。**

## 失败标记的读法（这一轮踩的坑）

`0x4d57756c` 不是我想要的 `0x4d030000 | tag`：base `0x030000` 会和 tag 的字节重叠，
`0x56('V') | 0x03 = 0x57('W')`，于是 "Vul" 被读成 "Wul"。实际内容是 `56 75 6c` = **"Vul"**，
也就是 `nmb_last_error()` 的句子以 **"Vulkan"** 开头。

结论：**后端已经走到 Vulkan 这一层，卡在"没有 Vulkan 驱动"**——不是插件的问题，
也不是静态库的问题。这与预期一致：系统里没有 `libvulkan_freedreno.dylib`。

已修：base 改成 `0x4e000000`（不与 tag 重叠），并把错误全文写到
`/private/var/tmp/marble-bridge.txt`，可以用离线 HFS 读取工具直接看句子。

## 没有退化的部分

- 设备仍然被创建（`MTLCreateSystemDefaultDevice -> device`）；
- 队列仍然被创建（`0x4d000022/23`）；
- backboardd 仍崩在 Metal 内部那个已知位置（`0x186cc9c18`，和 boot239/240 同一处），
  与后端无关——它发生在 `newCommandQueue` 之后、任何 `nmb_*` 调用之前。

## 下一步

缺的是 **Turnip**（`libvulkan_freedreno.dylib`）：mesa 的 freedreno Vulkan 驱动 +
UniXNU 的 Darwin 后端补丁，pin 在 `gpu-metal-vulkan-inputs.json` 的 `mesa` 段
（`c823a83e8f…`）。这和 bridge 一样可以在 CI 里编，但 mesa 的构建比 Rust 那座山还大
（meson + 交叉编译 + 它们的 Darwin knl/WSI 补丁）。

在此之前，`nmb_device_open` 会一直返回 `Vulkan…` 的错误，属预期。
