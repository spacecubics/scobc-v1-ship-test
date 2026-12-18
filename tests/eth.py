#!/usr/bin/env python3
import os
import re
from ipaddress import IPv4Address
from pathlib import Path

from _common import command, run_suites

NET = Path("/sys/class/net")


def run(results):
    names = {device.name for device in NET.iterdir()}
    interface = os.environ.get("ETH_INTERFACE") or ("end0" if "end0" in names else "eth0")
    if interface not in names:
        raise ValueError(f"Ethernet interface not found: {interface}")

    peer = os.environ.get("ETH_PEER")
    if not peer:
        routes = command("ip", "-4", "route", "show", "default", "dev", interface)
        gateway = re.search(r"^default via (\S+)", routes, re.MULTILINE)
        if not gateway:
            raise ValueError(f"No IPv4 gateway on {interface}. Set ETH_PEER to a fixture peer.")
        peer = gateway[1]
    peer = str(IPv4Address(peer))
    route = command("ip", "-4", "route", "get", peer, "oif", interface).split()
    if route[:1] != [peer]:
        raise ValueError(f"{peer} is not a remote unicast destination on {interface}")

    with results.check(f"ICMP echo reply from {peer} via {interface}"):
        command("ping", "-I", interface, "-n", "-c", "3", "-W", "1", peer)


if __name__ == "__main__":
    raise SystemExit(run_suites({"eth": run}))
