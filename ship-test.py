#!/usr/bin/env python3
"""Run all SC-OBC shipping tests, or select suites by name."""

import argparse
import sys
from importlib import import_module
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent / "tests"
sys.path.insert(0, str(TEST_DIR))
from _common import run_suites


def main():
    modules = sorted(path.stem for path in TEST_DIR.glob("*.py")
                     if not path.name.startswith("_"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tests", nargs="*", help="Available: " + ", ".join(modules))
    names = parser.parse_args().tests or modules
    suites = {name: import_module(name).run for name in modules if name in names}
    return run_suites(suites, names)


if __name__ == "__main__":
    sys.exit(main())
