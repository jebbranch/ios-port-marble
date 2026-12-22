# UniXNU cellular port-gap matrix — 0401

Date: 2026-12-21 (+08:00)

This matrix separates reusable wire code from target-specific bring-up. The
reference values are observations from the pinned UniXNU source; they are not
permissions to use the same physical addresses or to bypass TrustZone.

| Layer | Reference branch | Current marble/XNU 8796 state | Gate |
|---|---|---|---|
| MPSS input | `/private/var/marble/modem/modem.mbn` plus `.bNN` pieces | Device-side read-only extraction found `modem.mdt` + all required `.bNN` pieces; packed MDT codec parse passed | input gate closed for offline analysis; runtime still needs PAS/ownership |
| MDT/MBN | PAS metadata/header and relocatable placement | 0399 pure codec, strict host/replay pass | offline layer ready; no PAS call |
| PAS | ID 4, standard PAS init/mem-setup/auth/reset | 0396 matched unit: INFO available; PAS 4 and 12 `x0=0,x1=0` | blocked: normal vendor-supported support must be present; no bypass |
| Metadata/RMTFS memory | reference uses `0x9ee00000` scratch and `0x9ee10000` RMTFS | local FDT marks `cvp_region@9ee00000` no-map; no XNU ownership proof for another low-PA pool | blocked: explicit disjoint ownership handoff |
| SMEM | `0x80900000`, 2 MiB; APPS↔MPSS partition | 0400 bounded TOC/partition codec only | blocked: physical mapping and owner |
| SMP2P | remote PID 1; items 435/428; crash item 421 | 0400 named-entry/SSR-ack codec only | blocked: SMEM item mapping and IPCC signal |
| GLINK | descriptor 478, queues 479/480, IPCRTR channel | 0401 FIFO/channel codec and host endpoint pass | blocked: queue mapping, doorbell and remote lifecycle |
| QRTR/QMI | QRTR over `IPCRTR`; DMS/NAS/WDS service traffic | 0401 framing/TLV/service-locator codec only | blocked: live QRTR service discovery and QMI clients |
| RMTFS | modemst1/2, fsg, fsc preloaded by reference | project safety rules forbid reading/writing modemst/persist; no validated inputs | blocked by policy and missing ownership/input |
| IPA/GSI | reference programs IPA 5.1 data path before MPSS | no target-specific IPA/GSI ownership, register or SMMU contract | blocked: separate hardware/resource audit |
| iOS bridge | QcomBaseband/Xigua/CommCenter glue in reference | no 20H392-compatible runtime bridge has been validated | blocked: userland ABI and live modem prerequisites |

## Decision

0399–0401 are safe offline foundations and are now replayable, strict-compiled,
host-tested and documented. They do not make the modem startable. The next
hardware action is not another codec or a blind image boot; it is to resolve the
three independent gates above:

1. a legitimate MPSS input set;
2. an XNU-owned, disjoint below-4-GiB metadata/RMTFS handoff;
3. a normal PAS-supported result on this physical unit.

Until those are resolved, generating a modem-enabled image or calling PAS
init/mem-setup/auth would be an unsupported experiment, not a repair.
