#!/usr/bin/env python3
import os
import re
from pathlib import Path

from _common import rpmsg_lock, rpmsg_request, run_suites, start_rpu

CHANNELS = ("Temp Average", "CV Total", "CV SYS", "CV PS", "CV PL")
NOMINAL_VOLTS = 5


def query_sensor(tty, timeout):
    values = {}
    with rpmsg_request(tty, "sensor", timeout) as lines:
        for line in lines:
            name, _, reading = line.partition(":")
            if name not in CHANNELS:
                continue
            pattern = r"-?\d+\.\d{3} degC" if name == "Temp Average" else r"\d+\.\d{3} A"
            if not re.fullmatch(pattern, reading.strip()):
                raise ValueError(f"Invalid sensor reading: {line}")
            values[name] = reading.strip()
            if len(values) == len(CHANNELS):
                return values
    missing = ", ".join(name for name in CHANNELS if name not in values)
    raise RuntimeError(f"Sensor response timed out, missing {missing}")


@rpmsg_lock()
def run(results):
    state = Path(os.environ.get("SENSOR_REMOTEPROC_STATE") or "/sys/class/remoteproc/remoteproc0/state")
    tty = Path(os.environ.get("SENSOR_RPMSG_TTY") or "/dev/ttyRPMSG0")
    timeout = int(os.environ.get("SENSOR_RPMSG_TIMEOUT") or "10")
    if timeout < 1:
        raise ValueError("SENSOR_RPMSG_TIMEOUT must be at least 1 second")
    start_rpu(state, tty, timeout)
    values = query_sensor(tty, timeout)
    for name in CHANNELS:
        detail = values[name]
        if name == "CV Total":
            watts = float(detail.split()[0]) * NOMINAL_VOLTS
            detail += f" (estimated power {watts:.3f} W at {NOMINAL_VOLTS} V)"
        results.record(True, name, detail)


if __name__ == "__main__":
    raise SystemExit(run_suites({"sensor": run}))
