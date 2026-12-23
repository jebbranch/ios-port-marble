# 0406 · Reset worker built and checked offline

[CI #542](https://github.com/jebbranch/ios-port-marble/actions/runs/51269565167)
succeeded on `interrupt` at `f0cabea8990bcb9301cf6c217309f38621ba6319`, attempt 1.
The release identity and the run-specific `xnu-kernel` manifest matched.
[Manifest](../ci-0542/BUILD-IDENTITY.txt) · [Kernel digest](../ci-0542/SHA256SUMS)
· [Frozen criteria](criteria.md) · [Static report](static-preflight.json)
· [Memory audit](memory-gate.txt)

The offline build described here preceded the completed single device run.
See the [passing device result](result.md), with modem budget now 6/500.
The operator accepts an automatic return to Android or Recovery. Low metadata
ownership is still unproven, so the offline memory audit continues to report
`boot_approval=false`.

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
return to Android or Recovery establishes the device outcome. MPSS ready
and cellular service remain separate questions.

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

The replay compares its output to the committed report. The boot image and
raw ring stay local.

## Scoring a future device run

The original scorer could accept a synthetic 0406 log with just the ADB
state `recovery`. The local update after #542 checks the [device
criteria](criteria.md#device-verdict) separately from the log sequence.
It does not change the kernel, image or 0405 verdict.

Use the actual ADB state for `OBSERVED_STATE`. Record `RETURN_MODE` as
`unaided` only when the device returned on its own, `manual` after a power-key
restart, or `unknown` if uncertain. This observation must come from the
operator. ADB and the PSCI marker alone cannot establish it.
Both Android (`device`) and Recovery (`recovery`) are accepted return targets.
The postcheck must match that observed state.

Use the matching text and raw captures from `scripts/pull_logs.sh` for
`RING` and `RAW_RING`. Set `POSTCHECK` to the read-only JSON produced by
`tools/audio_hang_preflight.py` **after** return. Its `pre_ring_total` and
`pre_ring_sequence` fields describe the header at the time of that read.

```sh
python3 -I tools/check_modem_lifecycle_ring.py "$RING" \
    verify/sensor-modem-0406/static-preflight.json \
    --marbletime 1798008600 --return-state "$OBSERVED_STATE" \
    --return-mode "$RETURN_MODE" --postcheck "$POSTCHECK" --raw-ring "$RAW_RING"
```

`reset_requested` records the ordered ARM and RESET markers. The overall
`passed` verdict also requires a successful lifecycle, an unaided return to
Android or Recovery, valid HFSX geometry and free space, a matching raw ring header and a
byte-for-byte match between the ring window and the log. Missing evidence
leaves the partial results available and fails the overall verdict.

All 12 local tests passed, including the private 0405 capture and its
postcheck. The saved 0405 verdict reproduced byte for byte. Synthetic 0406
CLI controls rejected a manual or unknown restart, missing evidence and
an edited log of the same length. These original offline controls used no
0406 device data. The accepted return targets and the completed run are
documented in the current criteria and device result.
The corrected scorer passes 13 local tests and scores the completed Android
return successfully. The saved 0405 verdict still reproduces byte for byte.
