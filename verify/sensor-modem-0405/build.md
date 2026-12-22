# 0405 PAS4 lifecycle candidate build

The CI #541 kernel is bound to commit `defe3f6a23a622465064277fa7d1576c7dbd7c8f`.
The extracted run artifact manifest is [`BUILD-IDENTITY.txt`](../ci-0541/BUILD-IDENTITY.txt)
and its kernel digest is in [`SHA256SUMS`](../ci-0541/SHA256SUMS). It identifies
run `51148145639`, attempt 1, target `ios`, release `kernel-profile`, with
`patch_gate: passed`.

- Raw kernel size 17,663,312 bytes, SHA-256
  `fa6123dc6f6fa8d43dc4248928758a96529ac68f65297afde5ec187455e0e3b6`
- Patched kernel SHA-256
  `4c9a32e1724906cf85fdf756a80915f91134343c01be260d21634744fbb16506`
- Unique CNTP patch offset `0x490388`
- Firmware blob size 131,802,376 bytes, SHA-256
  `3e6e75be4713b44933180072e7595a04abaccf18e457b8c3d31fa3dca503c329`
- Payload size 148,854,688 bytes, SHA-256
  `c130db8bca69cad8511e9e9f433676ab390e466d98babfb9463d61f91ba0b561`
- Android boot-v4 image size 160,501,760 bytes, SHA-256
  `55a86ee62c70aab1b6044758227a605015d8cbe738afc97538bb62085041707f`
- Boot line is 283 bytes and includes PAS4, `marbleadsp=0`,
  `marblereboot=1`, and the frozen timestamp `1797981600`
- MDT has 30 valid PT_LOAD segments, span `0x8bc00000 + 0x13200000`
- All 27 nonempty MDT pieces are present and at least their declared `filesz`

The full image and payload are local under `out/pas-init-0405-ci539/`. The
private firmware is included only in the local RAMDisk and is not committed or
uploaded.

Static report: [`static-preflight.json`](static-preflight.json)

Live device preflight: [`device-preflight.json`](device-preflight.json)

Memory gate: [`memory-gate.txt`](memory-gate.txt)
