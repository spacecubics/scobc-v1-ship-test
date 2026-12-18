#!/usr/bin/env python3
import time
from pathlib import Path

from _common import command, run_suites

EPOCH = Path("/sys/class/rtc/rtc0/since_epoch")
DURATION = 10
# since_epoch has one-second resolution. Allow another 0.1 s for reading sysfs.
TOLERANCE = 1.1


def run(results):
    command("hwclock", "-w")
    start_epoch = previous = int(EPOCH.read_text())
    start = time.monotonic()
    for _ in range(DURATION):
        time.sleep(1)
        epoch = int(EPOCH.read_text())
        elapsed = time.monotonic() - start
        ticks = epoch - start_epoch
        detail = f"RTC advanced {ticks} s in {elapsed:.2f} s of system time"
        if epoch < previous or abs(ticks - elapsed) > TOLERANCE:
            results.record(False, "RTC tick rate", detail)
            return
        previous = epoch
    results.record(True, "RTC tick rate", detail)


if __name__ == "__main__":
    raise SystemExit(run_suites({"rtc": run}))
