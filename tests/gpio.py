#!/usr/bin/env python3
import ctypes
import os
import select
import signal
import subprocess
from contextlib import contextmanager
from pathlib import Path

from _common import command, run_suites

PR_SET_PDEATHSIG = 1
RESTART_DRIVER = Path("/sys/bus/platform/drivers/restart-gpio")
BANKS = (
    ("LPD", "versal_gpio", [(3, 2), (7, 6), (9, 8), (11, 10)]),
    ("PMC", "pmc_gpio", [(37, 12), (8, 50)]),
)


@contextmanager
def hold_outputs(chip, settings):
    parent = os.getpid()
    prctl = ctypes.CDLL(None).prctl

    def stop_with_runner():
        # Arm the signal before exec and cover parent death between fork and prctl.
        if prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
            os._exit(1)

    # gpioset prints its banner only after acquiring all requested lines.
    args = ["gpioset", "--banner", "-c", chip, *settings]
    with subprocess.Popen(args, stdout=subprocess.PIPE, preexec_fn=stop_with_runner) as holder:
        try:
            if not select.select([holder.stdout], [], [], 5)[0]:
                raise RuntimeError("Timed out waiting for gpioset")
            if not holder.stdout.read1(4096) or holder.poll() is not None:
                raise RuntimeError("gpioset exited before input checks")
            yield holder
        finally:
            holder.terminate()
            try:
                holder.wait(timeout=2)
            except subprocess.TimeoutExpired:
                holder.kill()


def run(results):
    restart = RESTART_DRIVER / "gpio-restart"
    was_bound = restart.exists()
    try:
        if was_bound:
            (RESTART_DRIVER / "unbind").write_text("gpio-restart\n")
        check_banks(results)
    finally:
        if was_bound and not restart.exists():
            (RESTART_DRIVER / "bind").write_text("gpio-restart\n")


def check_banks(results):
    chips = command("gpiodetect").splitlines()
    for bank, label, pairs in BANKS:
        matches = [row.split()[0] for row in chips if label in row]
        if len(matches) != 1:
            results.record(False, bank, f"Expected one chip labelled {label}, found {matches}")
            continue
        chip = matches[0]
        for active, _ in pairs:
            values = [int(out == active) for out, _ in pairs]
            settings = [f"{out}={value}" for (out, _), value in zip(pairs, values)]
            try:
                with hold_outputs(chip, settings) as holder:
                    for (out, pin), expected in zip(pairs, values):
                        if holder.poll() is not None:
                            raise RuntimeError("gpioset released the outputs")
                        with results.check(f"{bank} output {out}={expected}, input {pin}"):
                            value = command("gpioget", "--numeric", "-c", chip, str(pin))
                            if holder.poll() is not None:
                                raise RuntimeError("gpioset exited during input checks")
                            if int(value) != expected:
                                raise ValueError(f"Read {value}, expected {expected}")
            except (OSError, RuntimeError) as exc:
                results.record(False, f"{bank} set {' '.join(settings)}", exc)


if __name__ == "__main__":
    raise SystemExit(run_suites({"gpio": run}))
