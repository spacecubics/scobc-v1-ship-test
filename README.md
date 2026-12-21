# Shipping tests for SC-OBC Module V1

## Tests and pass conditions

| Suite | Test procedure | Pass condition |
| --- | --- | --- |
| `emmc` | Mount partition 1, write 4 KiB of random data to a temporary file, flush it and request page-cache eviction. | Every byte read back matches the data written. The test file is removed and the partition unmounts successfully. |
| `eth` | Send three IPv4 pings through the selected Ethernet port to its gateway or fixture peer. | At least one echo reply arrives from the peer. |
| `gpio` | Within each bank, drive one tested output HIGH and all other tested outputs LOW. Repeat for every output. | On every pattern, the selected output’s paired input reads HIGH (`1`) and **every other tested input** in that bank reads LOW (`0`). |
| `pl_gpio` | Use `devmem` to drive all-zero and single-bit patterns from port 0 to 1 and port 2 to 3. On port 4, hold bit 7 HIGH while exercising the three loopback pairs. | Direction registers match the fixture masks. Ports 1 and 3 reproduce every output pattern exactly. Port 4 reads `0x00`, `0x03`, `0x0C` and `0x30` for outputs `0x80`, `0x81`, `0x84` and `0x90`, respectively. |
| `qspi` | Check the first 1 KiB of each CS0 bank and CS1. NOR erases whole blocks. Write complementary patterns to the CS0 banks and random data to CS1. Read back each pattern, then fill the tested regions with `0xFF` and verify them. | Every tested byte matches. Each reselected CS0 bank returns its own pattern, and bank 0 retains its pattern after the first 1 KiB of bank 1 is filled with `0xFF`. |
| `rtc` | Set the RTC from system time, then compare elapsed RTC and system monotonic time once per second for ten samples. | At every sample the RTC has not gone backwards and the two elapsed times differ by at most 1.1 s. |
| `sensor` | Send `sensor` to the RPU shell over RPMsg. Read the Safety Processor temperature and currents for Total, SYS, PS and PL. | All five readings arrive with the expected units before the timeout. No temperature or current limits are applied. |

The eMMC test creates a FAT32 partition on an unpartitioned device. If setup
was interrupted after partitioning, the test can resume on an unmountable
`/dev/mmcblk1p1` when it is the only partition, its MBR type is `0x0b`, and
every byte is `0x00` or every byte is `0xff`. This recovery reads the entire
partition before formatting. A mountable partition goes straight to the 4 KiB test.

**The QSPI test is destructive.** Run it on unprogrammed shipping units.
The test writes to CS1 only after both CS0 banks pass and read back as
`0xFF`. While CS1 holds its test pattern, both CS0 banks must still read
back as `0xFF`. This detects CS1 writes that reach either boot bank.

The test reads, writes and verifies the first 1 KiB of each CS0 bank and
CS1. It checks the MTD type and `MTD_NO_ERASE` flag to write FRAM and MRAM
directly. On NOR flash, the test erases whole blocks covering the first
1 KiB before programming and again after verification. It makes no backup.

Uniform NOR uses `flash_erase`. For NOR with multiple erase regions, the
test queries the first region with `MEMGETREGIONINFO` and passes the erase
length in bytes to `mtd_debug erase`. On a Rev.A S25FS512S with 4 KiB
sectors at the start, this erases the first 4 KiB of each bank even though
the device-wide erase size is 256 KiB. The test stops if the first region
cannot cover the test range.

## Requirements

- Run the shipping tests as root on Linux with Python 3.7 or later and
  the `fcntl` and `ctypes` modules. The QSPI and sensor suites need to create or
  open their shared lock in `/run` for writing.
- `gpiodetect`, `gpioset` with `--banner`, and `gpioget` from libgpiod 2.x for GPIO
- `devmem` for PL GPIO
- `mount`, `umount`, `fdisk` (BusyBox or util-linux), and `mkfs.vfat` for eMMC
- `mtd_debug` for QSPI and `flash_erase` for uniform NOR flash
- RPU firmware with the RPMsg shell commands `bootmem` for QSPI and `sensor` for sensor readings
- `hwclock` for RTC, and `ip` and `ping` for Ethernet

## Usage

```sh
./ship-test.py                 # Run all seven suites
./ship-test.py gpio pl_gpio    # Run selected suites once each
./ship-test.py sensor          # Read temperature and current and estimate power
./tests/rtc.py                 # Run a suite directly
```

The suite names are `emmc`, `eth`, `gpio`, `pl_gpio`, `qspi`, `rtc`, and `sensor`.
Ethernet uses `end0` when present, otherwise `eth0`. Set `ETH_INTERFACE` for
another port name. The default peer is that port's IPv4 gateway. Set `ETH_PEER`
to the IPv4 address of a fixture host that answers ping to test an isolated LAN.

The QSPI and sensor suites share an exclusive lock at `/run/ship-test-rpmsg.lock`
for the entire run of each suite. If the lock is busy, the suite reports
the wait once and aborts after `RPMSG_LOCK_TIMEOUT` seconds (default 30,
minimum 1). The timeout leaves the current holder's lock intact. Avoid
using the RPMsg console manually while either suite is running.

QSPI supports `QSPI_CS0_DEVICE`, `QSPI_CS1_DEVICE`, `QSPI_CHUNK_SIZE` (bytes),
`QSPI_REMOTEPROC_STATE`, `QSPI_RPMSG_TTY`, `QSPI_RPMSG_TIMEOUT` (seconds),
and `QSPI_BANK_SWITCH_DELAY` (seconds).
The test checks the port reported by `bootmem` before accessing the selected
bank. If the first reply still shows the other port, it queries the port
again after the settling delay (default 1 second). `QSPI_RPMSG_TIMEOUT`
limits the wait for the console and each reply (default 10 seconds).

The sensor suite estimates input power in watts by multiplying `CV Total`
in amperes by the nominal 5 V input. The shell reports no measured voltage.
Use `SENSOR_REMOTEPROC_STATE` and `SENSOR_RPMSG_TTY` to override
`/sys/class/remoteproc/remoteproc0/state` and `/dev/ttyRPMSG0`.
`SENSOR_RPMSG_TIMEOUT` defaults to 10 seconds for the console to appear
and another 10 seconds for the response.

## Host regression tests

Run the regression tests from the repository root on a Linux development
machine. They use the Python standard library and require no board or root
privileges.

```sh
python3 -m unittest discover -s unit_tests
```
