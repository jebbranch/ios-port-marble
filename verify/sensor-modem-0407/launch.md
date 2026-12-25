# 0407 launch record

The frozen candidate is the local image in `criteria.md`. The static verifier
passed with `device_access=false`. The device preflight was run immediately
before this launch and passed with the device in Android, HFSX signature `HX`,
4,194,304 total blocks, 405,156 free blocks, and pre-ring header
`total=79267`, `seq=15`.

The only device command that starts the candidate is

```sh
fastboot -s <your-device> boot out/pas-0407-ready-1798110222/shim-build/shim-xnu.img
```

The observation window records ADB state changes without issuing a reboot or
power command after `fastboot boot`. The operator is to leave the phone alone
until it returns to Android or Recovery. ADB postcheck and `scripts/pull_logs.sh`
are read-only collection steps after the automatic return.
