# Wi-Fi loader shim rebuild preparation

Date: 2026-12-18.

The previous tracked `vendor/foxlinne-wifi/Ath12kWifi/src/nw_station_shim_ios.bin`
was 50,904 bytes and unsigned. The current full `nw_station_shim.c` was
compiled for arm64 iOS 16.7 and ad-hoc signed with identifier
`com.apple.launchd_cache_loader`. The signed payload is 69,568 bytes,
SHA-256 `eeb30b616f9adae04bd72aef8a1b0f3b58165a152af920db4515deb419ddc514`.
`codesign --verify --strict` and the expanded WPA host test (6 checks) pass.

`scripts/build_wifi_dxb.sh` then compiled the Wi-Fi archive against
`out/kernel.development.marble.raw` (111 wireless objects; 0 missing imports,
duplicate definitions, or XNU collisions) and staged the corrected shim in
the relocatable bundle. DXB stopped before its kernel build while requesting
the release JSON to discover `XNU_VERSION`; the command exited 35 at
“Cloning xnu”. The local source tag is pinned to
`xnu-8796.141.3` / `1b191cb58250d0705d8a51287127505aa4bc0789`.

For local builds with the already-validated `WIFI_XNU_SOURCE`, the build helper
now uses that exact pinned tag directly instead of depending on the release
metadata request. This attempt did not touch the device or modify the existing
dirty DXB source tree.
