# 0367 旧镜像的实际结果

原判据见 [criteria.md](criteria.md)。已执行过一次，不重复启动旧镜像。
`marbletime=1797098781`，原始 SWEETLOG v1 的有效窗口 173697 B，seq 281，
与 `logs/ring-audio2-probe-20261213.txt` 逐字节相同，SHA-256
`0683346d044ed146f5a0cb19a9a1c416a58277e376ddc6b1fa69c04986871e01`。
原始日志只留本机。seq 为单次启动内计数，不要求大于上一轮。

`mediaserverd[30]` 打开四个 IOAudio2 客户端。Speaker、Hawking、Codec 各有 9 次
type 0 描述符请求和 9 次通知注册尝试，Actuator 各 12 次。Speaker 的 3 对 selector 6
都以 `nonzero=0 peak=0 hash=0xd2063dc5` 结束。没有非零映射类型，也没有引擎 start。
这轮未通过流映射判据。2274 行有 GLINK 的 `PSCI SYSTEM_RESET`。

隔离判据也未通过。原判据按参数缺席推断未访问功放，实际 `marble_i2c_probe_amps`
的 `on` 和 `amp_on` 缺省均为 1。日志 2140–2234 行显示默认 GLINK 诊断路径打开并启动
旧图，PCM 探针禁用。2253–2259 行两颗功放均有 `profile 44/44` 和 `init=1 profiles=2`。
这说明有配置写入，不能推断已解除静音或有声。337–342 行显示打包器还捎带了缓存的
Metal 和音乐文件，HAL payload 缺席。后续映射实验须由实际日志核对隔离。

补丁重放也有缺口。只重放影响 `MarbleAudioProbe.cpp` 的 0244、0250 时，0367 报
`patch failed ...:239`。0366b 补入本地 dxb `61fd57a` 已有的四段变更，随后原 0367
通过 `git apply --check -p1`，重放结果与 `44dae34` 的文件逐字节相同
（Git blob `7b32cf97efedc9017839debace8204e93f797367`）。仅核对此文件。
