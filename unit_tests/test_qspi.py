import os
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import qspi
from _common import Results


class EraseTests(unittest.TestCase):
    def setUp(self):
        self.device = MagicMock()
        self.device.stat.return_value.st_rdev = os.makedev(90, 0)
        self.attrs = dict(size="67108864", type="nor", flags="0xc00",
                          numeraseregions="0", erasesize="262144")

    def erase_command(self):
        with patch.object(Path, "read_text", lambda path: self.attrs[path.name]):
            return qspi.erase_command(self.device)

    def test_mram_and_fram_skip_erase(self):
        self.attrs["flags"] = "0x1c00"
        self.assertIsNone(self.erase_command())

    def test_uniform_nor_erases_one_block(self):
        with patch.object(qspi.shutil, "which", return_value="flash_erase"):
            self.assertEqual(self.erase_command(), ("flash_erase", self.device, "0", "1"))

    def test_rev_a_nor_uses_first_sector_size(self):
        self.attrs["numeraseregions"] = "3"
        region = struct.pack("=4I", 0, 4096, 8, 0)
        with patch.object(qspi.fcntl, "ioctl", return_value=region):
            self.assertEqual(self.erase_command(), ("mtd_debug", "erase", self.device, "0", "4096"))

    def test_reject_region_shorter_than_test(self):
        self.attrs["numeraseregions"] = "3"
        with patch.object(qspi.fcntl, "ioctl", return_value=struct.pack("=4I", 0, 512, 1, 0)):
            with self.assertRaisesRegex(ValueError, "Invalid first erase region"):
                self.erase_command()

    def test_incomplete_erase_stops_before_write(self):
        erase = ("flash_erase", self.device, "0", "1")
        with tempfile.TemporaryDirectory() as tmp, patch.object(qspi, "command") as command, \
                patch.object(qspi, "erase_command", return_value=erase):
            memory = qspi.Memory(self.device, Path(tmp), 1024, 0)
            memory.readback.write_bytes(b"\xff" * 1023 + b"\xfe")
            with self.assertRaisesRegex(ValueError, "FF verification failed"):
                memory.write(Path(tmp) / "pattern")
            self.assertEqual(command.call_args_list, [
                call(*erase, pass_fds=(0,)),
                call("mtd_debug", "read", self.device, "0", "1024", memory.readback, pass_fds=(0,)),
            ])


class BankTests(unittest.TestCase):
    def exercise(self, *, stuck=False, cs1=2, corrupt=False):
        self.bank = 0
        self.storage = [bytearray(1024) for _ in range(3)]

        def switch(tty, bank, delay, timeout):
            if not stuck:
                self.bank = bank

        def transfer(tool, operation, device, offset, length, path, *, pass_fds):
            self.assertEqual((tool, offset, length), ("mtd_debug", "0", "1024"))
            index = {"cs0": self.bank, "cs1": cs1}[device.name]
            data = self.storage[index]
            if operation == "write":
                data[:] = path.read_bytes()
            else:
                self.assertEqual(operation, "read")
                if corrupt and index == 2:
                    data[0] ^= 1
                path.write_bytes(data)

        results = Results("qspi")
        log = StringIO()
        devices = {"QSPI_CS0_DEVICE": "cs0", "QSPI_CS1_DEVICE": "cs1"}
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(log), \
                patch.dict(os.environ, devices, clear=True), \
                patch.object(qspi.shutil, "which", return_value="mtd_debug"), \
                patch.multiple(qspi, command=transfer, switch_bank=switch,
                               erase_command=lambda device: None, start_rpu=MagicMock()), \
                patch.object(os, "urandom", lambda n: b"\x55" * n):
            qspi.run_locked(results, 0, Path(tmp))
        self.assertEqual(self.bank, 0)
        return results.passed, results.failed, log.getvalue()

    def test_independent_banks_finish_erased(self):
        passed, failed, log = self.exercise()
        self.assertEqual((passed, failed), (2, 0), log)
        self.assertEqual(self.storage, [b"\xff" * 1024] * 3)

    def test_stuck_selector_stops_before_cs1(self):
        passed, failed, log = self.exercise(stuck=True)
        self.assertEqual((passed, failed), (0, 1), log)
        self.assertIn("readback differs from bank0.bin", log)
        self.assertEqual(self.storage[2], bytes(1024))

    def test_cs1_routed_to_either_boot_bank(self):
        for bank in (0, 1):
            with self.subTest(bank=bank):
                passed, failed, log = self.exercise(cs1=bank)
                self.assertEqual((passed, failed), (1, 1), log)
                self.assertIn(f"CS0 bank {bank} after CS1 write", log)

    def test_single_bit_error(self):
        passed, failed, log = self.exercise(corrupt=True)
        self.assertEqual((passed, failed), (1, 1), log)
        self.assertIn("readback differs from cs1.bin", log)
