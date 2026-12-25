# 0409 launch record

0409 combines the verified 0408 active SMP2P path with GLINK item and version
preparation. Static image checks and host codec tests passed before device
access. The device preflight passed in Android with HFSX `HX`, 4,194,304 total
blocks, 405,209 free blocks and old ring header `80610/16`.

Only one `fastboot boot` is permitted for this candidate. After the command the
host only observes ADB, reads HFSX and captures the ring. No reboot or power
command is issued after launch.
