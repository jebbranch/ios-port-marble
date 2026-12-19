# Wi-Fi UI contract handoff after 0389

Date: 2026-12-19.

## Established by 0389

The 0389 ring is an identity-matched, bottom-up Wi-Fi pass:

- audio DMA/SMMU setup was skipped with `marble-audio=1`;
- Wi-Fi SMMU configured CB74 / slot 6 through step 7;
- PCI Command, MSI, BME, MHI, BHI transfer and
  `firmware-and-stack-ready` all passed;
- `en0` came up, five scans completed, WPA2 join returned `result=0`,
  status type 13 reached 4 (`UP`), DHCP ACK returned
  `192.168.144.72`, and ARP replies were bidirectional;
- no `net-if-down`, `link lost`, SMMU reject, or runtime failure was recorded.

The operator's hollow status-bar icon is therefore not evidence of a radio,
firmware, SMMU, association, DHCP, or ARP failure.

## UI-facing evidence

The same ring records:

```text
MARBLE WIFI NET: en0 is up mac=00:03:7f:12:31:83 caps=0
MARBLE WIFI NET: IO80211Interface uc type 0 refused (ioctl path)
```

The type-0 refusal occurs four times during early `wifid`/`configd`
initialization. The current `0304-marble-wifi-net-interface.patch` deliberately
returns `kIOReturnUnsupported` from `IO80211Interface::newUserClient()` and
expects the BSD ioctl path to be sufficient.

The iPhone X 20H392 I/O Registry captured in
`work/iphone-x-recon/dyld/ioservice.txt` shows the actual interface contract:

- the infrastructure interface is an `IOUserNetworkWLAN`/IO80211 interface;
- it advertises `IO80211APIUserClientProperties` with
  `IOClass=IOUserUserClient` and `IOUserClass=IO80211APIUserClient`;
- multiple `IO80211APIUserClient` instances are created by `wifid`;
- `airportd.sb` explicitly permits both `IOUserUserClient` and
  `IO80211APIUserClient`.

This is enough evidence to prepare a UI-only candidate; it is not permission to
alter the working network path.

## Candidate scope (offline only)

The first candidate should be intentionally narrow:

1. Add an `IO80211APIUserClient` class with safe `initWithTask`,
   `clientClose`, `clientDied`, and bounded `externalMethod` logging.
2. In `IO80211Interface::newUserClient()`, accept only type `0` and return that
   user client; retain the existing refusal for unexpected types.
3. Do not change Apple80211 ioctl answers, SMMU routing, BME, WPA, DHCP, ARP,
   or the existing link/event code.
4. Do not change `en0` capability bits in the first candidate. `caps=0` is a
   separate variable; changing it at the same time would make a UI result
   ambiguous.

The purpose of the first UI candidate is to learn whether merely satisfying
the type-0 open contract changes Settings/status-bar behavior and which
external selectors the UI requests. A successful open with unsupported
selectors is still useful evidence; selector behavior must be recorded before
implementing data methods.

## Required local gates before any future boot

- Patch must be generated against the 0389 integrated source baseline and
  carry a unique marker.
- Build a clean linked kernel and matching prelink/RAMDisk; do not binary-patch
  0389 in place.
- Compile the new user-client class with `-Wall -Wextra -Wformat=2 -Werror`.
- Verify all kernel segments, RAMDisk/ADT mapping, CNTP NOP, marker uniqueness,
  and boot-line budget.
- Freeze a one-shot criteria file; only then ask/consume the next device boot.

No device operation is authorized by this handoff. 0389 remains consumed and
must not be retried.
