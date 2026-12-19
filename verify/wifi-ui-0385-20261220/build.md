# Wi-Fi UI user-client contract · 0385 local build

Date: 2026-12-20. Branch: `interrupt`.

## Source and build

- Base is the exact 0388/0389 integrated XNU source patch
  `out/wifi-repair-0387/marble-unified-20261219.complete.patch`,
  SHA-256 `024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`.
- New source change is isolated in
  [`0385-marble-wifi-api-userclient.patch`](../../xnu/patches/0385-marble-wifi-api-userclient.patch).
  It changes only the Wi-Fi interface type-0 user-client contract and has a
  unique full-format-string marker.
- `git apply --check` passed against both the exact integrated source and a
  clean 8796.141.3 tree after the standard 0304/0307/0311 Wi-Fi source patches.
- The Wi-Fi C++ object was rebuilt with the XNU/DXB kernel configuration from
  an isolated copy of the 0388 build tree. The compiler input was the candidate
  integrated `MarbleWifiNet.cpp`; the final kernel contains
  `IO80211APIUserClient` class/vtable symbols and the 0385 marker exactly once.
- The new class and `IO80211Interface::newUserClient()` passed a strict stub
  compile with `-std=gnu++17 -Wall -Wextra -Wformat=2 -Werror`.
- Existing Wi-Fi regression checks still pass: PCI Command 6/6, WPA service
  6/6, and join state machine 14/14.
- The external data volume had only 49 MiB free. All candidate build, package,
  and image outputs were kept under the local workspace `out/` tree; the
  external 0388 artifacts and source/build trees were not overwritten.

## Kernel and prelink

- Raw kernel: 19,857,696 bytes, SHA-256
  `1a81e583ec30999461c4b41f2b847cad9524c91fd0fab6062dbfa5c429b226fc`.
- Exactly one raw `CNTP_CTL_EL0` instruction was found at `0x584388`; the
  boot copy replaces only those four bytes with NOP `1f2003d5`.
- CNTP-patched kernel: 19,857,696 bytes, SHA-256
  `733ac96926e9430c38f45aead19bd095cca3e04ed034ef43e8f0754922a39115`.
- Prelink was regenerated against the candidate kernel and the captured
  iPhone X 20H392 kernelcache: 13 kexts, 391,107 relocations, 0 uncatchable
  relocations, 0 unresolved kernel symbols, 0 extra `kmod_info` entries.
- `prelink.bin` and `prelink.plist` match the 0388 lengths/hashes;
  `prelink.rel` is 6,257,744 bytes with SHA-256
  `ffeba749ff57937b4a136346e08b63dbab60031c7cd3e8fd6c36f67897cf2cfb`.

## Package and image

- The MARBLEFW1 package preserves the 0388 39-entry inventory and total size
  91,997,932 bytes. Only `prelink.rel` differs from the 0388 blob.
- The payload is 111,247,888 bytes, contains 10 kernel segments and one
  RAMDisk segment, and maps the RAMDisk at `0x8427f4000` for `0x57c0000`
  bytes. The ADT `RAMDisk` property matches exactly.
- Boot image:
  [`shim-xnu.img`](../../out/wifi-ui-0385-20261220/shim-xnu.img), 122,896,384
  bytes, SHA-256 `66a1c5afd124bd2db73c47292f581c1fad85f1f9df39869d07ee57a348e8b81c`.
- The frozen boot line is 588 bytes (590-byte project budget), with
  `marble-audio=1`, `marbletime=1797698666`, KEEPALIVE, eight CPUs, and no
  automatic reset.
- Complete static checks are in
  [`static-preflight.json`](static-preflight.json). The image has not been
  launched, and no device operation occurred.

Artifacts are under
[`out/wifi-ui-0385-20261220`](../../out/wifi-ui-0385-20261220/). The temporary
build copy is not an input dependency for the user test.
