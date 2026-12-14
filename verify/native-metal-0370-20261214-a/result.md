# NativeMetal on A725 completed two blits before the compositor rejected format 551

2026-12-14. This single authorized RAM boot used the frozen image and criteria.
The raw ring is `logs/raw/ring-native-metal-0370-20261214-a.bin`. The entire valid window of
428743 B, sequence 49, matches `logs/ring-native-metal-0370-20261214-a.txt` byte for byte.
Both are local evidence and are not committed.

The ring's boot arguments contain `marbletime=1797241381`, matching the image. WPA recovery
returned `restore=0`. The GPU hook ran (`marblegpu=2`, 2 s), native Metal initialization returned
0, and all four staging calls reported success at the frozen input sizes. The probe then matched
`NativeAdrenoAccelerator` and `IOAcceleratorES` with `MetalPluginName=NativeAdrenoMetal`, created
the `A725-8796-v1` `NMV2MetalDevice`, reported chip `0x07030002`, accelerator port `0x1d03`,
and an `NMV2CommandQueue`.

The two and only two probe blit submissions each used method 5 with a 3104 B input, returned
`kIOReturnSuccess`, an 8 B reply, and nonzero fences 7 and 8. Each command reached completed
status 4 with no command error. On one 4096 B shared buffer, the 3968 B interior changed from
`0xab` to `0x54`; each full readback reported `bad=0 guard=0`. Probe result was 0. This establishes
real A725 submission, completion, and CPU-visible output for the driver's blit path (lines 784–859).

Nine `backboardd` processes opened the GPU. Each exited with SIGABRT and the same recorded reason,
`Metal failed to build render pipeline`. The first failure is at lines 1007–1012 and 1257.
The two attempts immediately before the abort reject pixel format 551 with vertex `std_vert1_lph`
and fragment `display_overdrive_lut_gen_lph`. The earlier QuartzCore `default.pipelinelib` refusal
was followed by runtime pipeline creation. It has not been demonstrated to be fatal.
`mediaserverd` opened once. The seven later method 5 records use its VM and queue generation (3),
and cannot be credited to backboardd. No SpringBoard open was observed. No `MARBLE SNAP` or
`OWNER` fault dump appeared. The twelve `SMMU CLEAR` lines occur at VM creation. There was no
sustained compositor workload to judge periodic faults or flicker.

Read-only HFSX inspection after reset found the 88320 B probe followed by 368 zero bytes and
the 69184 B loader followed by 3152 zero bytes. Their complete payload prefixes match, as does
the plist. The first eight catalog extents match the new binary in both bundle locations (294912
and 983040 B respectively). The full binaries extend into the overflow tree. The basic HFS reader
repeats earlier extents when asked for more, so those reads do not establish a full binary hash.

At lines 4170–4171 the older kernel-side `g_gpu_probe` found no legacy shim result, as expected
with `GPU_PROBE_LEVEL=0`. With `marbleglink=0 marblereboot=1`, the GPU reset tail ran after the
ADSP delay. The phone returned to Recovery. There was no kernel panic marker. A is retired.

20H392 Metal.framework in subcache .01 places code `0x227` at both `0x181b4d618` and
`0x181b57a10`, with name `RGB10A8_2P_XR10_sRGB` 16 B later. The adjacent linear record is
`0x226` (`RGB10A8_2P_XR10`). Test this single format first. Preserve the existing kernel, loader
and workload for comparison. The packed color plane alone cannot establish sRGB or alpha fidelity.
