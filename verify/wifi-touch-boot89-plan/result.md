# boot89 Result: Wi-Fi (#318) + Touch Coexistence + Kernel Ioctls

- Device: `2aa26095` (`marble`)
- Build: `xnu #318` (run `47136640177`), commit `e29c4c2` + CNTP NOP (`0x4d2348`)
- Pre-ring: `logs/raw/ring-wifi-touch-boot89-pre-20261204.bin` (`seq=120`)
- Post-boot ring: `logs/raw/ring-wifi-touch-boot89-20261204.bin` (`total=142642`, `seq=118`)
- Observed:
  - `SWEET MARK: wifi net v1 en0 io80211 ctl`
  - `en0 is up mac=00:03:7f:12:b2:af caps=0`
  - `SWEET MARBLE TOUCH: wifi rpmh settled=1 waited=0ms`, `BERLIN` patch `9916R` verified
  - All newly implemented `Apple80211` ioctls (`6, 18, 25, 57, 96, 97, 106, 115, 207, 365, 383, 423`) and `SIOCGIFDEVMTU` returned `0` (`req 1..170`: zero `EOPNOTSUPP = 102`, zero unhandled `if_ioctl`).
  - Pending user confirmation of Settings -> Wi-Fi UI state (whether switch became interactive or still greyed out, given `exec Preferences` launched before reboot to recovery).
