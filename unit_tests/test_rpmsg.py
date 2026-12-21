import os
import select
import sys
import termios
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import _common
import qspi
import sensor


class RPMsgTests(unittest.TestCase):
    def setUp(self):
        self.master, self.slave = os.openpty()
        self.addCleanup(os.close, self.master)
        self.addCleanup(os.close, self.slave)
        self.tty = Path(os.ttyname(self.slave))
        self.settings = termios.tcgetattr(self.slave)
        os.set_blocking(self.master, False)

    def tearDown(self):
        self.assertEqual(termios.tcgetattr(self.slave), self.settings)

    def replies(self, *chunks):
        chunks = iter(chunks)

        def feed(read, write, errors, timeout):
            chunk = next(chunks, None)
            if chunk is None:
                return [], [], []
            os.write(self.master, chunk)
            return select.select(read, write, errors, timeout)

        # Deliver each fragment after the request has flushed stale input.
        polling = patch.object(_common, "select")
        polling.start().select.side_effect = feed
        self.addCleanup(polling.stop)

    def test_rev_b_echo_and_split_reply(self):
        self.replies(b"\x1b[0mbootmem Boot mem", b"ory port: 0\r\n")
        qspi.switch_bank(self.tty, 0, 0, 1)
        self.assertEqual(os.read(self.master, 128), b"bootmem 0\n")

    def test_recheck_after_stale_selection(self):
        self.replies(b"Boot memory port: 0\n", b"Boot memory port: 1\n")
        qspi.switch_bank(self.tty, 1, 0, 1)
        self.assertEqual(os.read(self.master, 128), b"bootmem 1\nbootmem\n")

    def test_persistent_mismatch(self):
        self.replies(b"Boot memory port: 0\n", b"Boot memory port: 0\n")
        with self.assertRaisesRegex(RuntimeError, "port 0 selected, expected 1"):
            qspi.switch_bank(self.tty, 1, 0, 1)

    def test_invalid_port(self):
        self.replies(b"Boot memory port: 10\n")
        with self.assertRaisesRegex(ValueError, "Invalid boot memory response"):
            qspi.switch_bank(self.tty, 1, 0, 1)

    def test_selection_error_overrides_port(self):
        self.replies(b"Set boot memory failed\r\nBoot memory port: 0\r\n")
        with self.assertRaisesRegex(RuntimeError, "Set boot memory failed"):
            qspi.switch_bank(self.tty, 0, 0, 1)

    def test_incomplete_reply_times_out(self):
        self.replies(b"bootmem 0\r\nBoot memory port: 0")
        with self.assertRaisesRegex(RuntimeError, "Timed out"):
            qspi.switch_bank(self.tty, 0, 0, 1)

    def test_sensor_readings(self):
        self.replies(b"sensor\r\nTemp Average: -2.500 degC\r\nCV Total: 1.000 A\r\n",
                     b"CV SYS: 0.500 A\nCV PS: 0.300 A\nCV PL: 0.200 A\n")
        values = sensor.query_sensor(self.tty, 1)
        self.assertEqual(values["Temp Average"], "-2.500 degC")
        self.assertEqual(values["CV Total"], "1.000 A")
        self.assertEqual(os.read(self.master, 128), b"sensor\n")

    def test_invalid_current_unit(self):
        self.replies(b"CV Total: 1.000 V\n")
        with self.assertRaisesRegex(ValueError, "Invalid sensor reading"):
            sensor.query_sensor(self.tty, 1)

    def test_missing_sensor_channels(self):
        self.replies(b"Temp Average: 2.500 degC\n")
        with self.assertRaisesRegex(RuntimeError, "missing CV Total, CV SYS, CV PS, CV PL"):
            sensor.query_sensor(self.tty, 1)
