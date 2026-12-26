# 0416 offline XNU build

Command:

```bash
bash verify/sensor-modem-0407/build_local.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/modem-0407-local
```

The local XNU `DEVELOPMENT ARM64 MARBLE` build completed with exit status 0.
`marble_modem_mp_assign.o` compiled and the linked `kernel.development.marble`
was copied to the prepared build directory. The source tree was based on
`65be9da` plus the numbered 0408–0416 modem patch series. No CI run or device
access was involved.

- Raw kernel size: `17,700,040` bytes
- SHA-256: `c69080c98a905f7bc412edbca3147596305b1d64402c60581f891cc95eafdfa9`
- The XNU build uses `BUILD_WERROR=0` per the existing local build recipe.
  Compiler emitted warnings in the integrated modem/ADSP sources. The new
  MP_ASSIGN glue's declaration-order warnings were removed, and strict
  standalone host compilation passes.
- Build log: `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/modem-0407-local/build.log`
