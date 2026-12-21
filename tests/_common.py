"""Shared command execution and reporting for the shipping tests."""

import fcntl
import os
import re
import select
import signal
import subprocess
import termios
import time
from contextlib import contextmanager
from pathlib import Path

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
RPMSG_LOCK = Path("/run/ship-test-rpmsg.lock")


def command(*args, input_text=None, pass_fds=()):
    # Popen can be interrupted after fork but before it returns a handle.
    # Record the first signal and let the parent finish launching the child.
    pending = None
    communicating = False

    def cancel(signum, frame):
        nonlocal pending
        if pending is None:
            pending = SystemExit(128 + signum)
            if communicating:
                raise pending

    handlers = {}
    try:
        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            handlers[sig] = signal.signal(sig, cancel)
        stdin = subprocess.PIPE if input_text is not None else None
        with subprocess.Popen(args, stdin=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, errors="replace",
                              pass_fds=pass_fds) as process:
            try:
                communicating = True
                if pending is None:
                    stdout, stderr = process.communicate(input_text)
            finally:
                # Popen waits on context exit. Keep further signals from
                # interrupting the kill and wait before hardware cleanup.
                communicating = False
                if process.returncode is None:
                    process.kill()
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)
        if pending is not None:
            raise pending

    if process.returncode:
        detail = stderr.strip() or stdout.strip()
        raise RuntimeError(f"{' '.join(map(str, args))} exited {process.returncode}: {detail}")
    return stdout.strip()


@contextmanager
def rpmsg_lock():
    """Keep bank selection and console traffic exclusive across test runs."""
    timeout = int(os.environ.get("RPMSG_LOCK_TIMEOUT") or "30")
    if timeout < 1:
        raise ValueError("RPMSG_LOCK_TIMEOUT must be at least 1 second")
    with RPMSG_LOCK.open("a") as lock:
        # The lock survives the runner if an MTD worker still holds this fd.
        deadline = time.monotonic() + timeout
        waiting = False
        while time.monotonic() < deadline:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if not waiting:
                    print(f"Waiting up to {timeout} s for RPMsg lock {RPMSG_LOCK}", flush=True)
                    waiting = True
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(min(0.1, remaining))
        else:
            raise RuntimeError(f"Timed out after {timeout} s waiting for {RPMSG_LOCK}")
        yield lock.fileno()


def start_rpu(state, tty, timeout):
    if state.read_text().strip() not in ("running", "attached"):
        state.write_text("start\n")
    deadline = time.monotonic() + timeout
    while not tty.is_char_device():
        if time.monotonic() >= deadline:
            raise RuntimeError(f"RPMsg console did not appear: {tty}")
        time.sleep(1)


def _reply_lines(fd, timeout):
    deadline = time.monotonic() + timeout
    pending = b""
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            return
        data = os.read(fd, 4096)
        if not data:
            raise RuntimeError("RPMsg console disconnected")
        lines = (pending + data).replace(b"\r", b"\n").split(b"\n")
        pending = lines.pop()
        for raw in lines:
            line = ANSI.sub("", raw.decode("ascii", errors="replace")).strip()
            if "read failed" in line or "IPC is not initialized" in line or "not found" in line:
                raise RuntimeError(line)
            yield line


@contextmanager
def rpmsg_request(tty, request, timeout):
    message = (request + "\n").encode("ascii")
    try:
        with tty.open("r+b", buffering=0) as console:
            fd = console.fileno()
            saved = termios.tcgetattr(fd)
            settings = saved.copy()
            settings[1] &= ~termios.OPOST
            settings[3] &= ~(termios.ICANON | termios.ECHO)
            try:
                # Flush stale replies before sending the next command.
                termios.tcsetattr(fd, termios.TCSAFLUSH, settings)
                if console.write(message) != len(message):
                    raise RuntimeError(f"Incomplete RPMsg {request} command")
                yield _reply_lines(fd, timeout)
            finally:
                termios.tcsetattr(fd, termios.TCSANOW, saved)
    except termios.error as exc:
        raise RuntimeError(f"Cannot configure {tty}: {exc}") from exc


class Results:
    def __init__(self, suite):
        self.suite = suite
        self.passed = 0
        self.failed = 0

    def record(self, passed, check, detail=""):
        message = " ".join(f"{self.suite} | {check}".splitlines())
        if detail:
            message += " | " + " ".join(str(detail).splitlines())
        if passed:
            self.passed += 1
            print(f"PASS | {message}", flush=True)
        else:
            self.failed += 1
            print(f"FAIL | {message}", flush=True)
            if os.environ.get("GITHUB_ACTIONS") == "true":
                print("::error::" + message.replace("%", "%25"), flush=True)

    @contextmanager
    def check(self, label):
        try:
            yield
        except (OSError, RuntimeError, ValueError) as exc:
            self.record(False, label, exc)
        else:
            self.record(True, label)


def exit_on_signal(signum, frame):
    # Unwind mount and temporary-file cleanup when the runner cancels a job.
    raise SystemExit(128 + signum)


def run_suites(suites, names=()):
    for signum in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(signum, exit_on_signal)
    reports = []
    for name in sorted(set(names or suites)):
        report = Results(name)
        reports.append(report)
        if name not in suites:
            report.record(False, "Unknown test")
            continue
        try:
            suites[name](report)
        except (OSError, RuntimeError, ValueError) as exc:
            report.record(False, "Test aborted", exc)

    passed = sum(report.passed for report in reports)
    failed = sum(report.failed for report in reports)
    print(f"SUMMARY | {passed} passed | {failed} failed", flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as out:
            print("### SC-OBC Module V1 shipping tests\n", file=out)
            print("| Test | Passed checks | Failed checks |", file=out)
            print("| --- | ---: | ---: |", file=out)
            for report in reports:
                label = report.suite if report.suite in suites else "Unknown test"
                print(f"| {label} | {report.passed} | {report.failed} |", file=out)
            print(f"| **Total** | **{passed}** | **{failed}** |\n", file=out)
    return int(failed != 0)
