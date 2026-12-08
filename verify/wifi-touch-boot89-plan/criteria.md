# boot89 Criteria: Wi-Fi (#318) + Touch Coexistence + Settings Toggle

- Device: `2aa26095` (`marble`)
- Build: `xnu #318` (run `47136640177`), commit `e29c4c2` + CNTP NOP (`0x4d2348`)
- Boot mode: `KEEPALIVE=1 CPUS=8 sweetadsp=0 sweetbatt=0 sweetglink=0 sweetwifi=3 sweetwifitouch=1 sweetwifinet=1 sweetwifireside=0 sweetwifimhi=30 sweetwifidrv=6 sweethap=0 sweetgpu=0`
- Pass criteria:
  1. `SWEET MARK: wifi net v1 en0 io80211 ctl`, `wifi rpmh settled=1`, `en0` up, OTA scan sees APs.
  2. `BERLIN 9916R` active, touch works alongside Wi-Fi without panic.
  3. Previous `102` (`EOPNOTSUPP`) ioctls (`6, 18, 25, 57, 96, 97, 106, 115, 207, 365, 383, 423`, `SIOCGIFDEVMTU`) return `0`.
  4. Settings -> Wi-Fi toggle enabled / interactive UI scan check.
