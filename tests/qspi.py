#!/usr/bin/env python3
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from _common import command, rpmsg_lock, run_suites, start_rpu, verify_files

TEST_SIZE = 1024
MTD_NO_ERASE = 0x1000
INVERT_BITS = bytes(range(255, -1, -1))


def setting(name, default):
    return os.environ.get("QSPI_" + name) or default


def number(name, default, minimum):
    value = setting(name, str(default))
    if not re.fullmatch(r"[0-9]+", value) or int(value) < minimum:
        raise ValueError(f"QSPI_{name} must be an integer >= {minimum}")
    return int(value)


def erase_geometry(device):
    if not device.is_char_device():
        raise ValueError(f"MTD character device not found: {device}")
    dev = device.stat().st_rdev
    info = Path("/sys/dev/char") / f"{os.major(dev)}:{os.minor(dev)}"
    size = int((info / "size").read_text())
    if size < TEST_SIZE:
        raise ValueError(f"MTD device is smaller than {TEST_SIZE} bytes: {device}")
    # The SPI NOR driver reports MRAM as "nor" too, but sets MTD_NO_ERASE.
    kind = (info / "type").read_text().strip()
    flags = int((info / "flags").read_text(), 0)
    if kind not in ("nor", "ram"):
        raise ValueError(f"Unsupported MTD type for {device}: {kind}")
    if kind == "ram" or flags & MTD_NO_ERASE:
        return 0, 0

    if shutil.which("flash_erase") is None:
        raise RuntimeError("Command not found: flash_erase")
    block = int((info / "erasesize").read_text())
    if block <= 0 or int((info / "numeraseregions").read_text()) != 0:
        raise ValueError(f"Unsupported erase geometry for {device}")
    count = (TEST_SIZE + block - 1) // block
    if count * block > size:
        raise ValueError(f"Erase range exceeds device size: {device}")
    return count, count * block - TEST_SIZE


class Memory:
    def __init__(self, device, directory, chunk, lock_fd):
        self.erase_blocks, self.tail_size = erase_geometry(device)
        self.lock_fd = lock_fd
        self.size = TEST_SIZE
        self.device = device
        self.chunk = min(chunk, TEST_SIZE)
        self.directory = directory
        self.readback = directory / "readback.bin"

    def transfer(self, operation, offset, length, path):
        command("mtd_debug", operation, self.device, str(offset), str(length), path,
                pass_fds=(self.lock_fd,))

    def erase(self):
        # A zero count tells flash_erase to erase the entire device.
        if not self.erase_blocks:
            return
        # Preserve the part of the last eraseblock outside the test range.
        tail = self.directory / "tail.bin"
        length = self.tail_size
        restore = False
        if length:
            self.transfer("read", self.size, length, tail)
            data = tail.read_bytes()
            if len(data) != length:
                raise ValueError(f"Incomplete eraseblock backup: {self.device}")
            restore = data != b"\xff" * length
        command("flash_erase", self.device, "0", str(self.erase_blocks),
                pass_fds=(self.lock_fd,))
        if restore:
            self.transfer("write", self.size, length, tail)
            self.transfer("read", self.size, length, self.readback)
            verify_files(tail, self.readback)
        self.verify_ff()

    def verify(self, pattern):
        self.transfer("read", 0, self.size, self.readback)
        verify_files(pattern, self.readback)
        self.readback.unlink()

    def write(self, pattern):
        self.erase()
        self.transfer("write", 0, self.size, pattern)
        os.sync()

    def write_random(self, name):
        pattern = self.directory / name
        with pattern.open("wb") as out:
            for offset in range(0, self.size, self.chunk):
                out.write(os.urandom(min(self.chunk, self.size - offset)))
        self.write(pattern)
        return pattern

    def write_inverse(self, original, name):
        pattern = self.directory / name
        with original.open("rb") as source, pattern.open("wb") as out:
            for block in iter(lambda: source.read(self.chunk), b""):
                out.write(block.translate(INVERT_BITS))
        self.write(pattern)
        return pattern

    def fill_ff(self):
        if self.erase_blocks:
            self.erase()
            return
        pattern = self.directory / "ff.bin"
        for offset in range(0, self.size, self.chunk):
            length = min(self.chunk, self.size - offset)
            pattern.write_bytes(b"\xff" * length)
            self.transfer("write", offset, length, pattern)
        os.sync()
        self.verify_ff()

    def verify_ff(self):
        for offset in range(0, self.size, self.chunk):
            length = min(self.chunk, self.size - offset)
            self.transfer("read", offset, length, self.readback)
            if self.readback.read_bytes() != b"\xff" * length:
                raise ValueError(f"FF verification failed at offset {offset}")


def switch_bank(tty, bank, delay):
    tty.write_text(f"bootmem {bank}\n")
    time.sleep(delay)


def run(results):
    with rpmsg_lock() as lock_fd:
        run_locked(results, lock_fd)


def run_locked(results, lock_fd):
    cs0 = Path(setting("CS0_DEVICE", "/dev/mtd0"))
    cs1 = Path(setting("CS1_DEVICE", "/dev/mtd1"))
    if cs0.resolve() == cs1.resolve():
        raise ValueError("CS0 and CS1 devices must differ")
    chunk = number("CHUNK_SIZE", 1048576, 1)
    timeout = number("RPMSG_TIMEOUT", 10, 1)
    delay = number("BANK_SWITCH_DELAY", 1, 0)
    state = Path(setting("REMOTEPROC_STATE", "/sys/class/remoteproc/remoteproc0/state"))
    tty = Path(setting("RPMSG_TTY", "/dev/ttyRPMSG0"))
    if shutil.which("mtd_debug") is None:
        raise RuntimeError("Command not found: mtd_debug")

    with results.check("Boot Memory (CS0)"), tempfile.TemporaryDirectory() as directory:
        memory = Memory(cs0, Path(directory), chunk, lock_fd)
        start_rpu(state, tty, timeout)
        switch_bank(tty, 0, delay)
        bank0 = memory.write_random("bank0.bin")
        try:
            switch_bank(tty, 1, delay)
            bank1 = memory.write_inverse(bank0, "bank1.bin")
            # Every bit differs between banks. Read each only after switching
            # away and back, so an ignored selection cannot pass a local echo.
            switch_bank(tty, 0, delay)
            memory.verify(bank0)
            switch_bank(tty, 1, delay)
            memory.verify(bank1)
            bank1.unlink()
            memory.fill_ff()
        finally:
            switch_bank(tty, 0, delay)
        # Filling bank 1 must leave the test pattern in bank 0 intact.
        memory.verify(bank0)
        bank0.unlink()
        memory.fill_ff()

    with results.check("High Reliability Memory (CS1)"), tempfile.TemporaryDirectory() as directory:
        memory = Memory(cs1, Path(directory), chunk, lock_fd)
        pattern = memory.write_random("cs1.bin")
        memory.verify(pattern)
        pattern.unlink()
        memory.fill_ff()


if __name__ == "__main__":
    raise SystemExit(run_suites({"qspi": run}))
