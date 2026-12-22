# 0404c — PAS ID 99 rejected; PAS 4 INIT replay succeeded

Both candidates used CI #537 kernel from commit `5c8b0282023c6f7e17bea7bb7a13e4a104ccfedb`.
The static images differ only in `marblemodempas` and `marbletime`. They use the same ADT,
firmware blob and CI kernel. Both were booted once with RAM-only `fastboot boot`.

## Candidate A — PAS 99 negative control

- Image SHA-256 `2b58bf1991b22047515d7fe205fb5589e1020e06d5582e8bc79a6b2cd3f708be`
- `marbletime=1797978000`
- Ring [`logs/ring-modem-pas-0404c-a99.txt`](../../logs/ring-modem-pas-0404c-a99.txt)
- One begin marker for `pas=99`
- `init ret=0xffcfffe5 r1=0 r2=0`
- No shutdown marker
- Ring ended at `MARBLE GLINK: PSCI SYSTEM_RESET` and the device returned to Recovery

This falsifies the possibility that the PAS result channel is always reporting success.

## Candidate B — PAS 4 replay

- Image SHA-256 `cb9a70ed0fc6838a0c2955a8afc281269f3f372d30245c43280d875370e3e230`
- `marbletime=1797978001`
- Ring [`logs/ring-modem-pas-0404c-b4.txt`](../../logs/ring-modem-pas-0404c-b4.txt)
- One begin marker for `pas=4`
- `init ret=0 r1=0 r2=0`
- `shutdown ret=0 r1=0 r2=0`
- Ring ended at `MARBLE GLINK: PSCI SYSTEM_RESET` and the device returned to Recovery

This repeats the PAS 4 INIT result from 0404b with the now parameterized PAS selector.

## Safety and scope

Both rings match their build timestamps. Neither ring contains an XPU, abort or SMMU-fault
marker. The device is back in Recovery, and the HFSX/ring check passed afterward. Only
`fastboot boot` was used. No flash, partition command, MPSS segment load, `PAS_MEM_SETUP`,
`PAS_AUTH_AND_RESET`, SMEM, SMP2P, GLINK, QRTR or QMI was exercised.

The low-PA ownership question for `0xf5000000` remains unresolved. These results establish
that PAS 99 is rejected and PAS 4 metadata INIT is accepted, followed by successful shutdown.
They do not establish MPSS startup or cellular signal.

Modem boot budget is now **4/500**. The two launches in this result are included.
