# boot244 判据：隔离实验——同一内核，blob 里没有 Turnip

- 内核：**boot243 的同一个**（CI `48089885710`，sha `179b6749`，含 0364）
- 镜像：`images/diag-metal244.img`（116 MB——比 243 少了 17.9 MB 的 `libvulkan.bin`）
- 预算：**244/300**

## 为什么开这一轮

boot242 与 boot243 都 panic 在同一处：

```
pc  NativeAdrenoRing::submit + 0x8     (this = 0x6)
lr  NativeAdrenoCpInit::run + 0x23c
esr 0x96000005, far 0x86 —— 解引用了一个垃圾指针
```

而 boot241（没有 0364、blob 里没有 libvulkan.bin）同一位置不炸。243 与 241 的 GPU ring 段
**逐行一致**（bring-up 全过、`native Metal initialization result=0`），panic 发生在
用户态 respawn 循环之后、且**只上屏不进 ring**。

两次 panic 的共同差异只有一个：**fwblob 里多了 17.9 MB 的 `libvulkan.bin`**。

## 判据

| 结果 | 结论 |
|---|---|
| 244 正常（回到 boot241 的形态，backboardd 照常崩在 Metal 内部） | blob 布局是凶手——0364 的代码没事，问题出在 RAMDisk 里条目的位置/顺序。修 mkfwblob 的打包位置或内核的表解析 |
| 244 仍然 panic 在 Ring::submit | 0364 的代码路径有问题（`marble_kernel_firmware_get("libvulkan.bin")` 失败后做了什么坏事）——把它改成显式"缺了就完全跳过"再验 |

只看屏幕：**panic 屏 = 失败；无 panic（哪怕还是黑屏进不了 SpringBoard）= 隔离成功**。ring 会照常显示 GPU checkpoint 与 `0x4d000041`。
