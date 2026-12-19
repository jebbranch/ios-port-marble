# 0388 launch record

The 0388 diagnostic image has not been launched. No device preflight, device
write, or `fastboot` operation was performed for this candidate. Its static
build evidence is in [`build.md`](build.md) and
[`static-preflight.json`](static-preflight.json); the one-shot rules are frozen
in [`criteria.md`](criteria.md).

The latest hardware evidence remains 0387: PCI Command checks passed, then the
SMMU route planner rejected the snapshot with `EBUSY` before selecting a stream
slot. The 0388 image only adds the read-only conflict snapshot; it does not
change the route or resolve the conflict. Do not infer a hardware fix until a
new, explicitly authorized one-shot test returns an identity-matched ring.
