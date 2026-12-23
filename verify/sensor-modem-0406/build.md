# 0406 · Reset worker built and checked offline

[CI #542](https://github.com/jebbranch/ios-port-marble/actions/runs/51269565167)
succeeded on `interrupt` at `f0cabea8990bcb9301cf6c217309f38621ba6319`, attempt 1.
The release identity and the run-specific `xnu-kernel` manifest matched.
[Manifest](../ci-0542/BUILD-IDENTITY.txt) · [Kernel digest](../ci-0542/SHA256SUMS)
· [Frozen criteria](criteria.md) · [Static report](static-preflight.json)
· [Memory audit](memory-gate.txt)

**No device boot.** The last observed state after 0405 was Recovery. Modem
budget remains 5/500. Check the live device again before a future authorized
run. Low metadata ownership is still unproven, so the offline memory audit
continues to report `boot_approval=false`.

## Candidate

- Local image `out/pas-0406-ci542/shim-build/shim-xnu.img`, 160,501,760 bytes
- SHA-256 `3332da6cb598c6217288f128fe3b17d3c83811a2fc4fdffc1b3fb40d1d872cf9`
- Unique CNTP_CTL NOP at `0x490388`, 283-byte boot line, `marbletime=1798008600`
- The original 0405 payload and boot image were reproduced byte for byte.
  The ADT, private firmware blob, 30 MDT load entries and the complete shim
  prefix matched 0405. The only boot argument change was the time stamp.
- The 0406 build was replayed twice with identical results. Both worker
  format strings occur exactly once in the kernel and in the final image.

## Source and binary evidence

The 0406 patch passed clean apply with strict whitespace checks on the
applied source. Its post-image matched the authoring tree and the clean
patch-series replay. The 7,119-byte `marble_modem_pas_probe` block was
unchanged (SHA-256 `50c4e314ebedafc6e130ee957c0884a4fb56b30de02db862f473ac6212605867`).

Strict Clang and ASan/UBSan exercised the PAS success and cleanup paths,
unaligned BSS, and 36 combinations of the worker's actual early returns.
Inverting the disabled-ADSP condition in a temporary copy failed the reset
count assertion. Eight local ring tests passed, including the real 0405
negative control. The 0405 kernel failed the new static worker marker gate.

The final CI kernel was checked with
`xcrun llvm-objdump --disassemble-symbols=_marble_adsp_thread`.
Offsets below are relative to that symbol.

| Check | #541 | #542 |
| --- | --- | --- |
| Disabled ADSP | +0x220 branches to +0x568, exits the thread | +0x224 branches to +0x5c0, checks PAS 4 and reboot 1 |
| Modem worker | Absent | ARM append +0x684, 15,000 ms wait argument +0x690, RESET append +0x6ec, log sync +0x6f0 |
| PSCI | Only the separate query and ADSP paths were available | 100 ms yield argument +0x6fc, SYSTEM_RESET SMC +0x738 |

The worker starts after the synchronous PAS probe. It provides no protection
against an earlier stall. The RESET log records intent. Only an unaided
return to Recovery establishes the device outcome. MPSS ready and cellular
service remain separate questions.

## Offline replay

From the repository root with the private 0405 inputs present, use the
run-specific zip in the local build directory. To retrieve it again use
`bash scripts/fetch_github_artifact.sh 51269565167 xnu-kernel out/modem-0406-ci/ci.zip`.

```sh
bash verify/sensor-modem-0406/rebuild.sh out/modem-0406-ci/ci.zip
python3 -I tools/check_modem_memory_gate.py --live-dts ../../logs/fdt/marble-live.dts \
    --boot-adt out/pas-init-0405-ci539/marble.adt --payload out/pas-0406-ci542/modem.payload
python3 -B tools/test_modem_lifecycle_ring.py
```

The replay compares its output to the committed report. Neither the private
boot image nor the raw ring is tracked. Use the actual ADB return state to
score a future log and record any manual intervention separately.

```sh
python3 -I tools/check_modem_lifecycle_ring.py "$RING" \
    verify/sensor-modem-0406/static-preflight.json \
    --marbletime 1798008600 --return-state "$OBSERVED_STATE"
```
