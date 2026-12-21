#!/usr/bin/env python3
from _common import command, run_suites

BASE = 0x80000000


def write(offset, value):
    command("devmem", hex(BASE + offset), "32", f"0x{value:08X}")


def verify(results, offset, expected):
    address = hex(BASE + offset)
    with results.check(f"{address} expected 0x{expected:08X}"):
        actual = int(command("devmem", address, "32"), 0)
        if actual != expected:
            raise ValueError(f"Read 0x{actual:08X}")
        return True
    return False


def run(results):
    # Output ports 0 and 2 loop back to input ports 1 and 3 respectively.
    for output, width in ((0x100, 11), (0x140, 26)):
        direction = output + 8
        mask = (1 << width) - 1
        write(direction, mask)
        if not verify(results, direction, mask):
            continue
        try:
            for pattern in [0, *(1 << bit for bit in range(width))]:
                write(output, pattern)
                verify(results, output + 0x24, pattern)
        finally:
            write(output, 0)
        verify(results, output + 0x24, 0)

    # Port 4 keeps bit 7 high (clock output) while exercising pairs 0/1,
    # 2/3 and 4/5 on XPIO_702_L24 through L26.
    if not verify(results, 0x188, 0x95):
        return
    try:
        for output, expected in ((0x80, 0), (0x81, 3), (0x84, 12), (0x90, 48)):
            write(0x180, output)
            verify(results, 0x184, expected)
    finally:
        write(0x180, 0x80)


if __name__ == "__main__":
    raise SystemExit(run_suites({"pl_gpio": run}))
