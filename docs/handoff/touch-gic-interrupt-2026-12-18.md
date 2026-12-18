# GT9916R GPIO interrupt path · 2026-12-18

Branch: `touch/foxlinne-interrupt`, based on `6f456cc`.

FoXLinne's `MarbleTouch.cpp` uses TLMM GPIO21 and GIC SPI INTID 240 (`32 + 208`):
the ISR clears the TLMM latch and wakes a worker that waits on an atomic IRQ
counter. The reference falls back to 1 ms polling if interrupt registration
fails. Its IRQ setup selects a falling-edge TLMM detector and a level-triggered
GIC SPI.

Patch `0384-marble-touch-gic-interrupt.patch` ports only this event-notification
path. It keeps the project's existing GENI SPI FIFO/PIO transfer, Goodix report
parser, power setup, and HID publication. It does not import FoXLinne's DMA or
SMMU-bypass transport. A missing/failed SPI registration or unexpected GIC
readback leaves GPIO21 polling enabled.

Validation completed locally:

- Replayed the 15 existing patches that modify `bsd/dev/marble_touch.c`; the
  new patch applies cleanly afterward.
- Strict Clang syntax check passed against the available XNU exported headers
  with `-Wall -Wextra -Wformat=2 -Werror` (suppressing only pre-existing
  warnings in that source).
- Added the complete IRQ-route format string to the kernel marker gate.

Not yet verified: a full clean Marble kernel build, CI replay, actual TLMM/GIC
readback, IRQ polarity/trigger behavior on iOS 16, lost-wakeup behavior under
device load, and touch operation on-device. No image was built or booted. Treat
this as an unqualified branch experiment; the prior 2 ms GPIO polling remains
the known behavior until those checks pass.
