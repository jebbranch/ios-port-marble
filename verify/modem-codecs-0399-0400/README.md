# Modem codec gates 0399–0401

This directory records the offline quality gates for the first two baseband
implementation slices after the UniXNU reference review.

They are deliberately hardware-independent:

- 0399 is a Qualcomm MDT/MBN parser and split-image reader.
- 0400 is an SMEM partition/allocator and SMP2P layout codec.
- 0401 is a GLINK FIFO/channel and QRTR/QMI/service-locator transport codec.
- 0403 is a bounded QMI RMTFS request/response and caller-owned file-window codec.

Neither slice calls PAS, maps MMIO, rings IPCC, waits for a remote processor,
loads MPSS/SLPI firmware, reads or writes modem NV partitions, or accesses the
device. The linked markers only witness that the codec objects are present in a
Marble kernel build; they do not mean that the modem is ready.

## Reproducible checks

From `work/xnu-gh`:

```sh
python3 -I tools/test_marble_mdt.py \
  --source verify/modem-codecs-0399-0400/trees/replay-0399b

python3 -I tools/test_marble_qcom_ipc.py \
  --source verify/modem-codecs-0399-0400/trees/replay-0400c

python3 -I tools/test_marble_qcom_transport.py \
  --source verify/modem-codecs-0399-0400/trees/replay-0401

python3 -I tools/test_marble_rmtfs.py \
  --source verify/modem-codecs-0399-0400/trees/replay-0401

clang -std=c11 -Wall -Wextra -Wformat=2 -Werror -fsyntax-only \
  verify/modem-codecs-0399-0400/trees/replay-0399b/bsd/dev/marble_mdt.c

clang -std=c11 -Wall -Wextra -Wformat=2 -Werror -fsyntax-only \
  verify/modem-codecs-0399-0400/trees/replay-0400c/bsd/dev/marble_qcom_ipc.c

python3 tools/test_fixed_profile_patch_replay.py \
  --profile-source <0398-integrated-XNU-source>
```

The replay trees are kept under `verify/` so the evidence does not depend on
`/tmp`, which is disposable.

## Result

See [`result.md`](result.md) for the exact scope and the remaining hardware
gates.
