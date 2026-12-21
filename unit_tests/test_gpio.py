import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import gpio
import pl_gpio
from _common import Results


class RestartDriverTests(unittest.TestCase):
    def test_rebind_after_interruption(self):
        def interrupt(results):
            self.assertEqual((driver / "unbind").read_text(), "gpio-restart\n")
            (driver / "gpio-restart").unlink()
            raise SystemExit(143)

        with tempfile.TemporaryDirectory() as tmp:
            driver = Path(tmp)
            (driver / "gpio-restart").touch()
            with patch.multiple(gpio, RESTART_DRIVER=driver, check_banks=interrupt):
                with self.assertRaises(SystemExit):
                    gpio.run(Results("gpio"))
            self.assertEqual((driver / "bind").read_text(), "gpio-restart\n")

    def test_leave_unbound_driver_alone(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(gpio, "check_banks"), \
                patch.object(gpio, "RESTART_DRIVER", Path(tmp)):
            gpio.run(Results("gpio"))
            self.assertEqual(list(Path(tmp).iterdir()), [])


class PLGPIOTests(unittest.TestCase):
    def test_restore_outputs_after_interruption(self):
        def write(offset, value):
            outputs[offset] = value
            if offset == port and value == (idle | 1):
                raise SystemExit(143)

        for port, idle in ((0x100, 0), (0x140, 0), (0x180, 0x80)):
            with self.subTest(port=port), patch.object(pl_gpio, "write", write), \
                    patch.object(pl_gpio, "verify", return_value=True):
                outputs = {}
                with self.assertRaises(SystemExit):
                    pl_gpio.run(Results("pl_gpio"))
                self.assertEqual(outputs[port], idle)

    def test_skip_outputs_on_direction_mismatch(self):
        with patch.object(pl_gpio, "write") as write, \
                patch.object(pl_gpio, "verify", return_value=False):
            pl_gpio.run(Results("pl_gpio"))
            self.assertEqual(write.call_args_list, [call(0x108, 0x7ff), call(0x148, 0x3ffffff)])
