# 0389 one-shot launch result

0389 is statically packaged but has not been launched. Its purpose is to
isolate the CB74 collision identified in 0388 by disabling only MarbleAudio's
DMA/SMMU setup (`marble-audio=1`) while retaining the Wi-Fi profile. The user
authorized the next single boot and will perform the on-device Wi-Fi
observation after handoff.

Before launch, commit the frozen [`criteria.md`](criteria.md), perform the
immediate read-only Recovery preflight, record the pre-ring counters, and
reconfirm the image size/hash and `marbletime`. After launch, validate the
same identity and require current-run audio-skip/Wi-Fi witnesses; the
SWEETLOG total/sequence are per-boot and are recorded without a cross-boot
monotonicity requirement. Do not boot if any live preflight gate fails.
