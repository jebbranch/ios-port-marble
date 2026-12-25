# 0408 launch record

The frozen active SMP2P candidate passed static validation and the strict host
codec harness before device access. The read-only device preflight passed in
Android with HFSX `HX`, 4,194,304 total blocks, 404,952 free blocks and the old
ring header `total=80716`, `seq=16`.

The candidate is launched once with `fastboot boot`. After the boot command,
the host only observes ADB state and performs read-only HFSX and ring capture.
No reboot or power command is issued after launch. The operator leaves the
phone untouched until Android or Recovery returns.
