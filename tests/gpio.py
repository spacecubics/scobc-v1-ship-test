#!/usr/bin/env python3
import subprocess
from pathlib import Path

from _common import command, run_suites

RESTART_DRIVER = Path("/sys/bus/platform/drivers/restart-gpio")
BANKS = (
    ("LPD", "versal_gpio", [(3, 2), (7, 6), (9, 8), (11, 10)]),
    ("PMC", "pmc_gpio", [(37, 12), (8, 50)]),
)


def run(results):
    if (RESTART_DRIVER / "gpio-restart").exists():
        (RESTART_DRIVER / "unbind").write_text("gpio-restart\n")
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
                # Release lines held by a previous gpioset on the shipping fixture.
                subprocess.run(["killall", "gpioset"], stderr=subprocess.DEVNULL)
                command("gpioset", "-c", chip, "-t0", *settings)
            except (OSError, RuntimeError) as exc:
                results.record(False, f"{bank} set {' '.join(settings)}", exc)
                continue
            for (out, pin), expected in zip(pairs, values):
                with results.check(f"{bank} output {out}={expected}, input {pin}"):
                    value = command("gpioget", "--numeric", "-c", chip, str(pin))
                    if int(value) != expected:
                        raise ValueError(f"Read {value}, expected {expected}")


if __name__ == "__main__":
    raise SystemExit(run_suites({"gpio": run}))
