# Shipping tests for SC-OBC Module V1

## Usage

Run as root on Linux with Python 3.7+ including `fcntl` and `ctypes`.
Connect the loopback fixture for both GPIO suites. Leave the RPU console
(`/dev/ttyRPMSG0`) free during QSPI and sensor tests.

**Run `emmc` and `qspi` only on unprogrammed boards.** Both run by default.
The eMMC test may partition and format `/dev/mmcblk1`. The QSPI test
overwrites the first 1 KiB of both CS0 banks and CS1 without backup.
On NOR flash it erases whole blocks covering that range.

```sh
./ship-test.py                         # Run all suites
./ship-test.py gpio pl_gpio            # Run selected suites
ETH_PEER=10.30.0.1 ./ship-test.py eth  # Ping a specific host
```

Ethernet uses `end0` if present, otherwise `eth0`. Override the port with
`ETH_INTERFACE`. The default ping target is the port's IPv4 gateway.

## Tests

| Suite | Pass condition | Required tools |
| --- | --- | --- |
| `emmc` | A 4 KiB file reads back unchanged and the partition unmounts. | `mount`, `umount`, `fdisk`, `mkfs.vfat` |
| `eth` | At least one of three pings gets a reply. | `ip`, `ping` |
| `gpio` | Only the paired input goes high for each active output. | `gpiodetect`, `gpioset --banner`, `gpioget` (libgpiod 2.x) |
| `pl_gpio` | Port directions and loopback patterns match the fixture. | `devmem` |
| `qspi` | Both CS0 banks and CS1 pass independent readback checks and end filled with `0xFF` in the tested range. | `mtd_debug`, `flash_erase` for uniform NOR, RPU `bootmem` |
| `rtc` | Once set from system time, the RTC never runs backwards and tracks elapsed time within 1.1 s over 10 s. | `hwclock` |
| `sensor` | Temperature and all four currents arrive with valid units. No limits are applied. | RPU `sensor` |

The sensor suite estimates input power from the total current assuming 5 V.

## Development

Run regression tests on a Linux host without a board or root privileges.

```sh
python3 -m unittest discover -s unit_tests
```
