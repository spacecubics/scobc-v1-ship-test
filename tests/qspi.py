#!/usr/bin/env python3
import fcntl
import os
import re
import shutil
import struct
import tempfile
import time
from pathlib import Path

from _common import command, rpmsg_lock, rpmsg_request, run_suites, start_rpu

TEST_SIZE = 1024
MTD_NO_ERASE = 0x1000
# Linux mtd-abi.h: _IOWR('M', 8, struct region_info_user) on arm64.
MEMGETREGIONINFO = 0xC0104D08
REGION_INFO = struct.Struct("=4I")
INVERT_BITS = bytes(range(255, -1, -1))


def setting(name, default):
    return os.environ.get("QSPI_" + name) or default


def number(name, default, minimum):
    value = setting(name, str(default))
    if not re.fullmatch(r"[0-9]+", value) or int(value) < minimum:
        raise ValueError(f"QSPI_{name} must be an integer >= {minimum}")
    return int(value)


def erase_command(device):
    if not device.is_char_device():
        raise ValueError(f"MTD character device not found: {device}")
    dev = device.stat().st_rdev
    info = Path("/sys/dev/char") / f"{os.major(dev)}:{os.minor(dev)}"
    size = int((info / "size").read_text())
    if size < TEST_SIZE:
        raise ValueError(f"MTD device is smaller than {TEST_SIZE} bytes: {device}")
    # The SPI NOR driver reports FRAM and MRAM as "nor" with MTD_NO_ERASE.
    kind = (info / "type").read_text().strip()
    flags = int((info / "flags").read_text(), 0)
    if kind not in ("nor", "ram"):
        raise ValueError(f"Unsupported MTD type for {device}: {kind}")
    if kind == "ram" or flags & MTD_NO_ERASE:
        return None

    regions = int((info / "numeraseregions").read_text())
    if regions:
        # The test starts at offset zero. Request region index zero only.
        with device.open("rb") as mtd:
            data = fcntl.ioctl(mtd, MEMGETREGIONINFO, bytes(REGION_INFO.size))
        offset, block, blocks, _ = REGION_INFO.unpack(data)
        if offset != 0 or blocks * block < TEST_SIZE or blocks * block > size:
            raise ValueError(f"Invalid first erase region for {device}")
    else:
        block = int((info / "erasesize").read_text())
    if block <= 0:
        raise ValueError(f"Unsupported erase geometry for {device}")
    count = (TEST_SIZE + block - 1) // block
    if count * block > size:
        raise ValueError(f"Erase range exceeds device size: {device}")
    if regions:
        # flash_erase uses the device-wide erase size, which can be larger
        # than the first sector. mtd_debug erase takes a byte length.
        return ("mtd_debug", "erase", device, "0", str(count * block))
    if shutil.which("flash_erase") is None:
        raise RuntimeError("Command not found: flash_erase")
    return ("flash_erase", device, "0", str(count))


class Memory:
    def __init__(self, device, directory, chunk, lock_fd):
        self.erase_args = erase_command(device)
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
        if not self.erase_args:
            return
        command(*self.erase_args, pass_fds=(self.lock_fd,))
        self.verify_ff()

    def verify(self, pattern):
        self.transfer("read", 0, self.size, self.readback)
        if self.readback.read_bytes() != pattern.read_bytes():
            raise ValueError(f"QSPI readback differs from {pattern.name}")

    def write(self, pattern):
        self.erase()
        self.transfer("write", 0, self.size, pattern)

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
        if self.erase_args:
            self.erase()
            return
        pattern = self.directory / "ff.bin"
        for offset in range(0, self.size, self.chunk):
            length = min(self.chunk, self.size - offset)
            pattern.write_bytes(b"\xff" * length)
            self.transfer("write", offset, length, pattern)
        self.verify_ff()

    def verify_ff(self, label=None):
        for offset in range(0, self.size, self.chunk):
            length = min(self.chunk, self.size - offset)
            self.transfer("read", offset, length, self.readback)
            if self.readback.read_bytes() != b"\xff" * length:
                raise ValueError(f"{label or self.device}: FF verification failed at offset {offset}")


def boot_memory_port(tty, request, timeout):
    with rpmsg_request(tty, request, timeout) as lines:
        for line in lines:
            if "Set boot memory failed" in line:
                raise RuntimeError(line)
            # The RPU can echo "bootmem " without a newline before the reply.
            line = re.sub(r"^bootmem ", "", line)
            if line.startswith("Boot memory port:"):
                port = line.partition(":")[2].strip()
                if port not in ("0", "1"):
                    raise ValueError(f"Invalid boot memory response: {line}")
                return int(port)
    raise RuntimeError(f"Timed out waiting for a reply to {request}")


def switch_bank(tty, bank, delay, timeout):
    selected = boot_memory_port(tty, f"bootmem {bank}", timeout)
    time.sleep(delay)
    # The shell reads the selector immediately after setting it.
    if selected != bank:
        selected = boot_memory_port(tty, "bootmem", timeout)
        if selected != bank:
            raise RuntimeError(f"Boot memory port {selected} selected, expected {bank}")


def run(results):
    with rpmsg_lock() as lock_fd, tempfile.TemporaryDirectory() as directory:
        run_locked(results, lock_fd, Path(directory))


def run_locked(results, lock_fd, directory):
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

    with results.check("Boot Memory (CS0)"):
        boot = Memory(cs0, directory, chunk, lock_fd)
        start_rpu(state, tty, timeout)
        switch_bank(tty, 0, delay, timeout)
        bank0 = boot.write_random("bank0.bin")
        try:
            switch_bank(tty, 1, delay, timeout)
            bank1 = boot.write_inverse(bank0, "bank1.bin")
            # Every bit differs between banks. Read each only after switching
            # away and back, so an ignored selection cannot pass a local echo.
            switch_bank(tty, 0, delay, timeout)
            boot.verify(bank0)
            switch_bank(tty, 1, delay, timeout)
            boot.verify(bank1)
            boot.fill_ff()
        finally:
            switch_bank(tty, 0, delay, timeout)
        # Filling bank 1 must leave the test pattern in bank 0 intact.
        boot.verify(bank0)
        boot.fill_ff()

    if results.failed:
        return

    with results.check("High Reliability Memory (CS1)"):
        memory = Memory(cs1, directory, chunk, lock_fd)
        pattern = memory.write_random("cs1.bin")
        memory.verify(pattern)
        # A write and read on the same misrouted chip select can agree.
        boot.verify_ff("CS0 bank 0 after CS1 write")
        try:
            switch_bank(tty, 1, delay, timeout)
            boot.verify_ff("CS0 bank 1 after CS1 write")
        finally:
            switch_bank(tty, 0, delay, timeout)
        memory.fill_ff()


if __name__ == "__main__":
    raise SystemExit(run_suites({"qspi": run}))
