#!/usr/bin/env python3
import errno
import os
import re
import tempfile
import time
from pathlib import Path

from _common import command, run_suites

DEVICE = Path("/dev/mmcblk1")
PARTITION = Path("/dev/mmcblk1p1")


def is_mounted(mount):
    # Device numbers can match when TMPDIR is on the eMMC partition.
    target = os.fsencode(mount.resolve())
    with open("/proc/self/mountinfo", "rb") as table:
        for entry in table:
            # The fifth field uses octal escapes for whitespace and backslashes.
            point = entry.split(b" ", 5)[4]
            if re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), point) == target:
                return True
    return False


def open_partition():
    deadline = time.monotonic() + 5
    while True:
        try:
            return PARTITION.open("rb", buffering=0)
        except OSError as exc:
            if exc.errno not in (errno.ENOENT, errno.ENXIO) or time.monotonic() >= deadline:
                raise
            time.sleep(0.1)


def is_erased(partition):
    size = partition.seek(0, os.SEEK_END)
    partition.seek(0)
    first = partition.read(1)
    if first not in (b"\x00", b"\xff"):
        return False
    erased = first * (1024 * 1024)
    remaining = size - 1
    while remaining > 0:
        length = min(remaining, len(erased))
        if partition.read(length) != erased[:length]:
            return False
        remaining -= length
    return True


def mount_emmc(mount):
    # Serialize provisioning by concurrent shipping-test runs.
    with Path("/run/ship-test-emmc.lock").open("a") as lock:
        os.lockf(lock.fileno(), os.F_LOCK, 0)
        table = command("fdisk", "-l", "-o", "Device", DEVICE)
        partitions = [row.strip() for row in table.splitlines() if row.startswith(f"{DEVICE}p")]
        if not partitions:
            # Coordinate the partition-table update with udev's disk lock.
            command("fdisk", "--lock=yes", DEVICE, input_text="n\np\n1\n\n\nt\nb\nw\n")
        elif str(PARTITION) not in partitions:
            raise ValueError(f"{PARTITION} is missing on an already partitioned device")

        # Holding the partition open prevents a rescan from dropping the node
        # between the readiness check and mkfs or mount.
        with open_partition() as partition:
            if partitions:
                try:
                    command("mount", PARTITION, mount)
                    return
                except RuntimeError as mount_error:
                    if is_mounted(mount) or partitions != [str(PARTITION)]:
                        raise
                    types = command("fdisk", "-l", "-o", "Device,Id", DEVICE)
                    if [str(PARTITION), "b"] not in [line.split() for line in types.splitlines()]:
                        raise
                    if not is_erased(partition):
                        raise RuntimeError(
                            f"{mount_error}. Automatic FAT32 setup requires an erased partition"
                        ) from mount_error
            command("mkfs.vfat", "-F", "32", PARTITION)
            command("mount", PARTITION, mount)


def run(results):
    mount = Path(tempfile.mkdtemp(prefix="emmc-test-"))
    try:
        mount_emmc(mount)
        if not is_mounted(mount):
            raise RuntimeError(f"eMMC mount not found at {mount}")
        expected = os.urandom(4096)
        with tempfile.NamedTemporaryFile(dir=mount) as target:
            target.write(expected)
            target.flush()
            os.fsync(target.fileno())
            os.posix_fadvise(target.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            if Path(target.name).read_bytes() != expected:
                raise ValueError("eMMC readback differs from the 4 KiB written")
    finally:
        # Mount may have taken effect before the command failed or was interrupted.
        if is_mounted(mount):
            command("umount", mount)
        mount.rmdir()
    results.record(True, "4 KiB write and readback")


if __name__ == "__main__":
    raise SystemExit(run_suites({"emmc": run}))
