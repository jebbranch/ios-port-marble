# 0404c PAS-ID negative control and MPSS replay candidates

Both images use the CI #537 kernel from commit
`5c8b0282023c6f7e17bea7bb7a13e4a104ccfedb`. The kernel, ADT and firmware blob
are byte-identical across both candidates. Only `marblemodempas` and
`marbletime` differ.

## Shared inputs

- CI #537 raw kernel SHA-256
  `f2abaeb0ac8df87f17405b31b72f3f71f49c799be8c4e986db343c8120bf3b92`
- Patched kernel SHA-256
  `837a1914aba2e16ddbbf82f4a44ca6ef1af9a8afa1f9e198819a0875e16db3b2`
- Unique CNTP patch offset `0x490388`
- Firmware blob SHA-256
  `3e6e75be4713b44933180072e7595a04abaccf18e457b8c3d31fa3dca503c329`
- ADT SHA-256
  `9ea937d32964fc49fd98242ec6f833b10ae19fcb4ae72f2f07ef51a7d3939740`
- Payload size `148857952` bytes
- Firmware table has 57 entries. `modem.mdt` is 6,364 bytes and its hash piece
  is `modem.b31`.
- Both Android images are v4 and are 160,505,856 bytes.

## Candidate A

- PAS ID 99, negative control
- `marbletime=1797978000`
- Boot line 284 bytes
- Image SHA-256
  `2b58bf1991b22047515d7fe205fb5589e1020e06d5582e8bc79a6b2cd3f708be`
- Payload SHA-256
  `949c2c1cd9b78367c40d43a26375ccbf0bd57ebbe2382f949c5cb1c433cbff81`
- Static result [`static-preflight-a99.json`](static-preflight-a99.json)

## Candidate B

- PAS ID 4, MPSS replay
- `marbletime=1797978001`
- Boot line 283 bytes
- Image SHA-256
  `cb9a70ed0fc6838a0c2955a8afc281269f3f372d30245c43280d875370e3e230`
- Payload SHA-256
  `0954f2e22895d9f53d789e83e6ffec53e5662a57f901cc323fbbb0bb58132052`
- Static result [`static-preflight-b4.json`](static-preflight-b4.json)

## Device state

Both static verifiers pass. The device was not online when the live device
preflight began, and the preflight did not produce a report. `adb devices -l`,
`fastboot devices -l`, and `ioreg -p IOUSB` showed no target device. Neither
0404c image has been booted. Resume with candidate A only after the target is
enumerated again, then repeat the live preflight before candidate B.
