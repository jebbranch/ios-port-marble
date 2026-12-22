# 0404 build record

## Inputs and outputs

- CI kernel release `kernel-profile`, run #534
- raw kernel SHA-256 `933d4711c99c1e4fa46f1452fdffb51b8740691c83694419057a60927e1f232f`
- patched kernel SHA-256 `9abfa00083dd1c44d1f02126fe81792339121e8c7da6702827bedcc4ca7977d8`
- CNTP patch offset `0x490388`
- firmware blob SHA-256 `3e6e75be4713b44933180072e7595a04abaccf18e457b8c3d31fa3dca503c329`
- payload SHA-256 `849e1828068ab928af042cf3c8299db043d1de027f89de5471cddf60663d15d1`
- Android boot image SHA-256 `e913d4bf4c96e59d10e227fe4011321cb995b7d556547b3313ebe7d8b4eefa9e`
- image size `160501760` bytes

## Reproduction

```sh
python3 -I tools/verify_pas_init_candidate.py \
  --raw-kernel out/pas-init-0404-ci534/kernel.development.marble.raw \
  --kernel out/pas-init-0404-ci534/kernel.adsp \
  --payload out/pas-init-0404-ci534/marble-modem-init.payload \
  --fwblob out/pas-init-0404-ci534/modem-init.fwblob \
  --shim out/pas-init-0404-ci534/shim-build/Image \
  --image out/pas-init-0404-ci534/shim-build/shim-xnu.img \
  --expected-cmdline "$(cat out/pas-init-0404-ci534/cmdline.txt)" \
  --ci-run 534 \
  --ci-commit bf660f223f6e4da5365848230108c55687a92795 \
  --out verify/sensor-modem-0404/static-preflight.json
```

The verifier reports `device_access=false`, `device_booted=false`,
`device_writes=false`, and `ownership_proven=false`.
