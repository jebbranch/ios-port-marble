# 0396 SCM calling-convention correction

The first local PASQ draft used SMC64 fast-call encoding (`0xC2...`) for
`INFO_IS_CALL_AVAILABLE`. Before any device access, comparison with the local
Qualcomm wrapper at `work/adsp/refs/qcom_scm.c.x` showed both
`__qcom_scm_is_call_available()` and `qcom_scm_pas_supported()` go through
the normal SMC path, which encodes SMC64 standard calls (`0x42...`).

The final source uses:

- INFO `IS_CALL_AVAILABLE(2/7)`: `x0=0x42000601`, `x1=1`,
  `x2=0x02000207`.
- `PAS_IS_SUPPORTED(ID)`: `x0=0x42000207`, `x1=1`, `x2=ID`.

Transport `x0` remains separate from the returned support boolean in `x1`.
The mock test for the exact source block now requires these function IDs,
checks interrupted A6 continuation, and classifies all errors or exhausted
continuations as unknown.

The intermediate fast-INFO image was never booted and is superseded. The final
kernel was rebuilt, its prelink relocation table regenerated against that
kernel, and the final image was rebuilt and passed offline static preflight.
The user then requested an auto-reset run; the final image adds
`marblereboot=1`, and the PASQ-only path syncs its result before its own PSCI
reset so it does not rely on disabled audio/Wi-Fi/GPU/GLINK workers. No device
access or SCM invocation occurred.
