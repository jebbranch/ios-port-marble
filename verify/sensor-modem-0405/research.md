# 0405 protocol and memory research

The source of the SMC tuple and lifecycle order is the Qualcomm Linux PAS
implementation. The saved generic Linux v6.1 source is not proven to be the
exact private vendor source installed on this device, though its CAPE
compatible matches the live DT.

- [`q6pas.c`](/Users/huxiaoshi/Desktop/marble-ios/work/adsp/refs/q6pas.c:1235) maps
  `qcom,cape-modem-pas` to PAS 4 and configures 32-bit DMA for metadata.
- [`q6pas.c`](/Users/huxiaoshi/Desktop/marble-ios/work/adsp/refs/q6pas.c:698) initializes reserved-memory index 1 for
  coherent metadata allocation when that 32-bit DMA flag is set.
- [`mdt.c`](/Users/huxiaoshi/Desktop/marble-ios/work/adsp/refs/mdt.c:248) calls INIT, computes the valid PT_LOAD span,
  then calls MEM_SETUP for relocatable MDT.
- [`mdt.c`](/Users/huxiaoshi/Desktop/marble-ios/work/adsp/refs/mdt.c:310) copies each split segment to its
  `p_paddr`-relative destination and zero-fills BSS. Errors after INIT call
  shutdown at lines 366-368.
- [`q6pas.c`](/Users/huxiaoshi/Desktop/marble-ios/work/adsp/refs/q6pas.c:356) calls AUTH_AND_RESET after segment load and
  resource startup. Its normal stop path later shuts the remote down at
  [`q6pas.c`](/Users/huxiaoshi/Desktop/marble-ios/work/adsp/refs/q6pas.c:448).
- The saved SCM reference wrapper [`qcom_scm.c.x`](/Users/huxiaoshi/Desktop/marble-ios/work/adsp/refs/qcom_scm.c.x:598)
  defines MEM_SETUP as service 2/cmd 2/arginfo 3 with PAS, base and size.
  Lines 638-659 define AUTH_AND_RESET as service 2/cmd 5/arginfo 1 with PAS.
  The copy is a local Qualcomm Linux reference and is not confirmed as the
  exact source revision used by the installed private device kernel.

The live FDT [dump](/Users/huxiaoshi/Desktop/marble-ios/logs/fdt/marble-live.dts:144)
reserves `mpss_region@8bc00000` as no-map, size `0x13200000`.
The MPSS MDT has 30 valid load segments and its parser-derived, page-rounded
span is `0x13200000`, ending at `0x9ee00000`. That end begins
`cvp_region@9ee00000`, which the same DT gives to `qcom,cvp@ab00000`. The
reference comment describing this CVP area as scratch therefore does not
establish local metadata ownership.

The `0xf5000000` metadata address is also not a proven ABL-to-XNU ownership
handoff. The two PAS4 INIT/SHUTDOWN runs only establish that the metadata was
accepted for those transactions. They do not prove ongoing ownership while
MEM_SETUP and AUTH run. This remains an explicit risk for the one authorized
0405 diagnostic.

The extracted MDT has unaligned BSS boundaries in load segments 19 and 25.
Both `(p_paddr + p_filesz) % 4 == 3` and each BSS length is 1 modulo 4. The old
`sa_zero_phys()` cast the mapped BSS start to `uint32_t *`, which could issue
unaligned Device-memory stores for those segments. 0405 now clears a byte
prefix to word alignment, uses word stores for the body, and clears any byte
suffix. The lifecycle host harness extracts and tests that exact production
helper on unaligned start/end cases under ASan/UBSan.

The extracted MDT has unaligned BSS boundaries in load segments 19 and 25:
both `(p_paddr + p_filesz) % 4 == 3`, and each BSS length is 1 modulo 4. The
previous `sa_zero_phys()` used 32-bit Device-memory stores directly from the
BSS start, which could alignment-fault on those two segments. 0405 now clears
a byte prefix to word alignment before using 32-bit stores, then clears any
byte suffix. The lifecycle host test extracts and exercises the exact
production helper for unaligned start and end addresses under ASan/UBSan.
