#!/usr/bin/env python3
import os
import re
import select
import termios
import time
from pathlib import Path

from _common import rpmsg_lock, run_suites, start_rpu

CHANNELS = ("Temp Average", "CV Total", "CV SYS", "CV PS", "CV PL")
NOMINAL_VOLTS = 5
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def read_values(fd, timeout):
    deadline = time.monotonic() + timeout
    values = {}
    pending = b""
    while len(values) < len(CHANNELS):
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            missing = ", ".join(name for name in CHANNELS if name not in values)
            raise RuntimeError(f"Sensor response timed out, missing {missing}")
        data = os.read(fd, 4096)
        if not data:
            raise RuntimeError("RPMsg console disconnected")
        lines = (pending + data).replace(b"\r", b"\n").split(b"\n")
        pending = lines.pop()
        for raw in lines:
            line = ANSI.sub("", raw.decode("ascii", errors="replace")).strip()
            if "read failed" in line or "IPC is not initialized" in line or "not found" in line:
                raise RuntimeError(line)
            name, _, reading = line.partition(":")
            if name not in CHANNELS:
                continue
            pattern = r"-?\d+\.\d{3} degC" if name == "Temp Average" else r"\d+\.\d{3} A"
            if not re.fullmatch(pattern, reading.strip()):
                raise ValueError(f"Invalid sensor reading: {line}")
            values[name] = reading.strip()
    return values


def query_sensor(tty, timeout):
    with tty.open("r+b", buffering=0) as console:
        fd = console.fileno()
        saved = termios.tcgetattr(fd)
        settings = saved.copy()
        settings[1] &= ~termios.OPOST
        settings[3] &= ~(termios.ICANON | termios.ECHO)
        try:
            # Discard stale replies, including output from QSPI bank switching.
            termios.tcsetattr(fd, termios.TCSAFLUSH, settings)
            if console.write(b"sensor\n") != len(b"sensor\n"):
                raise RuntimeError("Incomplete RPMsg sensor command")
            return read_values(fd, timeout)
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, saved)


@rpmsg_lock()
def run(results):
    state = Path(os.environ.get("SENSOR_REMOTEPROC_STATE") or "/sys/class/remoteproc/remoteproc0/state")
    tty = Path(os.environ.get("SENSOR_RPMSG_TTY") or "/dev/ttyRPMSG0")
    timeout = int(os.environ.get("SENSOR_RPMSG_TIMEOUT") or "10")
    if timeout < 1:
        raise ValueError("SENSOR_RPMSG_TIMEOUT must be at least 1 second")
    start_rpu(state, tty, timeout)
    try:
        values = query_sensor(tty, timeout)
    except termios.error as exc:
        raise RuntimeError(f"Cannot configure {tty}: {exc}") from exc
    for name in CHANNELS:
        detail = values[name]
        if name == "CV Total":
            watts = float(detail.split()[0]) * NOMINAL_VOLTS
            detail += f" (estimated power {watts:.3f} W at {NOMINAL_VOLTS} V)"
        results.record(True, name, detail)


if __name__ == "__main__":
    raise SystemExit(run_suites({"sensor": run}))
