# Latest FoXLinne cellular reference review — 2026-12-22

This is a read-only refresh of the external references. No source was merged,
no firmware was copied, no image was built and no device was accessed.

## Fetched revisions

Repository: `https://github.com/FoXLinne/UniXNU_marble`

```text
origin/main                  7a0d68f  (historical source pin)
origin/port/ios18.7.11-marble 29784c9
origin/port/ios27.2-marble   afd843a  feat(cellular): integrate SM7475 baseband and IMS calling on marble
```

The relevant cellular history on `port/ios27.2-marble` is:

```text
bca14a2  feat(marble): port SM7475 MPSS transport and IPA resources to 24B119
1be2d21  feat(telephony): integrate native IMS calls, handset audio and local ringback
15ab0d6  test(marble): exercise SIM transitions, IMS teardown, call audio and boot policy
afd843a  feat(cellular): integrate SM7475 baseband and IMS calling on marble
```

I also fetched the two source dependencies referenced by that branch:

```text
UniXNU/QcomBaseband     HEAD 22109ca
  pinned by the branch: dd0199c
breezeczz/unixnu-xigua  HEAD 4f4f083
  pinned by the branch: cba129f
```

Neither dependency repository contains the target device's `modem.mbn`,
`ipa_fws.mbn`, `.bNN` pieces or RMTFS partition images.

## What the latest branch adds

`bca14a2` and its follow-up commits add a real lifecycle implementation:

- `package/MarbleModem.cpp` with MPSS MDT loading, PAS calls, SMEM/SMP2P,
  GLINK/QRTR, in-memory RMTFS and QcomBaseband bridge;
- SM7475 IPA/GSI/SMMU resources and firmware handling;
- DMS/NAS/WDS/SIM/IMS/CommCenter bridge code;
- host-side cellular tests and policy checks.

This is materially more complete than the current XNU 8796 offline codecs, but
it is still not a drop-in proof for this project.

## The hard gates are still present in the reference

The branch's own [`docs/CELLULAR.md`](../../work/refs/FoXLinne-UniXNU_marble/docs/CELLULAR.md)
says the 24B119 cellular implementation is optional host-validation code and
that device acceptance is still pending. Its
`records/ios27-24B119/cellular-host.json` explicitly says:

```text
Host only. No boot image deployed. No on-device result for this branch.
runtime_qualified: false
loadable: false
```

The branch requires private, device-specific inputs that are not in the
repository:

```text
/private/var/marble/modem/modem.mbn
/private/var/marble/modem/ipa_fws.mbn
/private/var/marble/modem/modemst1.bin
/private/var/marble/modem/modemst2.bin
/private/var/marble/modem/fsg.bin
/private/var/marble/modem/fsc.bin
/private/preboot/<KEY>/usr/local/standalone/firmware/Baseband/Mav23/...
```

The latest `MarbleModem.cpp` uses the same target-specific addresses already
identified in our gap matrix:

```text
MPSS:       0x8bc00000, size 0x13200000, PAS ID 4
SMEM:       0x80900000, size 0x200000
RMTFS:      0x9ee10000, size 0x280000
metadata:   0x9ee00000 scratch in stage-730/740/1/8/999 paths
```

That RMTFS/metadata scratch lies inside the local live-FDT
`cvp_region@9ee00000` no-map carveout. It therefore does not resolve the local
XNU ownership gate; it repeats the same address alias that is explicitly
rejected by `port-gap-matrix-0401.md`.

The branch contains a stage-731 read-only PAS probe for IDs 1/4/9, but the
repository's cellular record is host-only and does not provide a new,
identity-matched PAS-4 supported result for our physical unit. It cannot
override the current 0396 result (`PAS 4: x0=0, x1=0`).

## Decision for the current project

The latest FoXLinne fetch gives us reusable lifecycle source and a precise
private-input checklist. It does **not** supply a legal MPSS input set, a
disjoint XNU-owned low-PA metadata handoff, or a PAS-4 support result. The
current device hard gates remain closed. We may use the source for further
offline codec/host work, but must not copy its PAS/RMTFS addresses into a
modem-enabled XNU 8796 image or treat its host tests as a baseband signal result.
