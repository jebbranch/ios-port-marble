# metal2vulkan 后端：CI 构建（2026-12-08）

M0 之后卡在 Metal 内部对象图（见 `verify/metal-boot236-plan/result.md`），于是按
"搬参考项目"走。第一块砖是**后端本体**：`metal2vulkan` + AdrenoMetal 的 C 桥，
由 CI 编成静态库。

## 结果

| 项 | 值 |
|---|---|
| 工作流 | `.github/workflows/metal-bridge.yml` |
| 成功运行 | `48057749763`（分支 `ci/metal-bridge`，commit `85d2d97`） |
| 产物 | `libadreno_metal_bridge.a`，**130,795,032 B**，arm64 |
| 导出符号 | **231** 个 `nmb_*` |
| 自检 | `PASS: 51 runtime root imports are exported`<br>`PASS: native Metal bridge static library for ios (130795032 bytes); translator 87a869f7fc4b` |

## 三个源码，都按 UniXNU 钉的版本

| 组件 | 仓库 | 版本 |
|---|---|---|
| 构建脚本 + 驱动补丁 + pin | `UniXNU/UniXNU` | `0ae5817` |
| 前端 + bridge 源码 + 20 个补丁 | `UniXNU/AdrenoMetal` | `bfb49d4`（components.toml 钉的） |
| 翻译器 | `UniXNU/metal2vulkan` | `87a869f7f`（pin 文件钉的） |

补丁列表在产物 `11-patches.txt`（0001–0014 + 0096）。

## 四个踩过的坑（都写进工作流注释了）

1. **`inputs.*` 在 push 事件里是空的** → 部署目标被替换成 `''`，rustc 报
   `cannot parse integer from empty string`。已加 `${DEPLOY:-16.0}`。
2. **target 要装在 1.98.0 上**，不是默认工具链。脚本里写死了 `cargo +1.98.0`，
   装错工具链就报 `can't find crate for core`。现在显式
   `rustup toolchain install 1.98.0` + `rustup target add --toolchain 1.98.0 aarch64-apple-ios`。
3. **日志不能只留在 job 里**。GitHub 的 job log 和 annotation 都是 JS 渲染，没有
   token 读不到。现在每一步把证据写进 `out/`，`if: always()` 上传；同时把纯文本
   日志推到 `ci-logs` 分支（公开可读，不带 125 MB 的库）。
4. **`ci-logs` 分支不能收二进制**。GitHub 拒收 >100 MB 的文件，把 `.a` 一起
   `git add` 会让一次成功的构建变红。现在只推 `*.txt/*.log/*.json`，且该步骤
   `continue-on-error`。

## 怎么用

- 手动跑：Actions → `metal-bridge` → Run workflow（分支 `ci/metal-bridge`），
  可填 `deployment_target`（默认 16.0）、三个 revision。
- 读日志：`https://raw.githubusercontent.com/jebbranch/ios-port-marble/ci-logs/RUN.txt`
  以及同目录的 `01-rust.txt`、`12-translator.txt`、`20-patch.txt`、`30-build.log`。
- 取产物：运行的 Artifacts 区下载 `adreno-metal-bridge-ios`，里面除 `.a` 还有
  `libadreno_metal_bridge.a.json`（identity / runtime id）。

## 下一步

`.a` 有了，但还没接进插件。要做的：

1. 把 `bridge/NativeMetalObjects.h`（230 个 `nmb_*` 声明）放进 `userland/metal/`；
2. 插件链接 `.a` + IOKit/CoreFoundation，把 `MarbleCommandQueue` 等空壳换成
   `nmb_queue_new` / `nmb_command_buffer_*`；
3. 内核侧 `NativeAdrenoAcceleratorClient` 从"一律回 0"换成 FoXLinne 的 AdrenoPM4
   （上下文/ring），否则 `nmb_device_open` 没有可用的 GPU 通道。

注意：库是 `IPHONEOS_DEPLOYMENT_TARGET=16.0` 编的（脚本原本写 17.0），
所以能在 16.7 上加载；这点是工作流里唯一改过的上游代码。
