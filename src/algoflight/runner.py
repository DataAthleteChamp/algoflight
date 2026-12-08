"""Run one child process and measure it.

Everything AlgoFlight reports about time and memory comes from here, so the
rules are worth stating:

* wall time is `perf_counter` around spawn + wait, so it includes fork/exec
  (about a millisecond); it is what a judge with a wall-clock limit sees.
* CPU time and peak RSS come from the kernel's own accounting for exactly this
  child (`wait4`), not from polling.
* stdin and stdout are files, never pipes: no reader thread, no deadlock, and
  no Python in the measured path.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

# ru_maxrss is bytes on macOS and kilobytes on Linux.
_RSS_DIVISOR = 1024 if sys.platform == "darwin" else 1

_live_lock = threading.Lock()
_live: set[int] = set()


@dataclass
class ExecResult:
    status: str  # ok | nonzero | signal | timeout | spawn_error
    returncode: int | None
    signal: str | None
    wall_s: float
    cpu_s: float
    rss_kb: int
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def describe(self) -> str:
        if self.status == "nonzero":
            return f"exit code {self.returncode}"
        if self.status == "signal":
            return f"killed by {self.signal}"
        if self.status == "timeout":
            return f"timed out after {self.wall_s:.2f}s"
        if self.status == "spawn_error":
            return f"could not start: {self.stderr}"
        return "ok"


def execute(
    argv: Sequence[str],
    *,
    stdin: Path | str | None = None,
    stdout: Path | str | None = None,
    timeout: float | None = None,
    cwd: Path | str | None = None,
    env: dict[str, str] | None = None,
    stderr_limit: int = 4000,
) -> ExecResult:
    """Run `argv` to completion, killing its whole process group on timeout."""
    fin = open(stdin, "rb") if stdin is not None else None
    fout = open(stdout, "wb") if stdout is not None else None
    ferr = tempfile.TemporaryFile()
    try:
        start = time.perf_counter()
        try:
            proc = subprocess.Popen(
                list(argv),
                stdin=fin if fin is not None else subprocess.DEVNULL,
                stdout=fout if fout is not None else subprocess.DEVNULL,
                stderr=ferr,
                cwd=cwd,
                env=env,
                start_new_session=True,
            )
        except OSError as exc:
            return ExecResult("spawn_error", None, None, 0.0, 0.0, 0, str(exc))

        pid = proc.pid
        with _live_lock:
            _live.add(pid)
        state = {"done": False, "timed_out": False}
        lock = threading.Lock()

        def on_timeout() -> None:
            with lock:
                if state["done"]:
                    return
                state["timed_out"] = True
                _kill_group(pid)

        timer = None
        if timeout is not None:
            timer = threading.Timer(timeout, on_timeout)
            timer.daemon = True
            timer.start()
        try:
            _, raw_status, usage = os.wait4(pid, 0)
        finally:
            with lock:
                state["done"] = True
            if timer is not None:
                timer.cancel()
            with _live_lock:
                _live.discard(pid)
        wall = time.perf_counter() - start
        code = os.waitstatus_to_exitcode(raw_status)
        proc.returncode = code  # we reaped it ourselves; keep Popen consistent

        err = _read_stderr(ferr, stderr_limit)

        sig = None
        if state["timed_out"]:
            status = "timeout"
        elif code < 0:
            status = "signal"
            try:
                sig = signal.Signals(-code).name
            except ValueError:
                sig = f"signal {-code}"
        elif code != 0:
            status = "nonzero"
        else:
            status = "ok"
        return ExecResult(
            status=status,
            returncode=code,
            signal=sig,
            wall_s=wall,
            cpu_s=usage.ru_utime + usage.ru_stime,
            rss_kb=int(usage.ru_maxrss // _RSS_DIVISOR),
            stderr=err,
        )
    finally:
        if fin is not None:
            fin.close()
        if fout is not None:
            fout.close()
        ferr.close()


def _read_stderr(handle, limit: int) -> str:
    """The child's stderr, capped at `limit` bytes. When it is longer, keep the
    beginning and the end: diagnostics such as a sanitizer report put the
    error on the first line and the summary near the last."""
    handle.seek(0, os.SEEK_END)
    size = handle.tell()
    handle.seek(0)
    if size <= limit:
        return handle.read().decode("utf-8", "replace")
    head = limit // 3
    first = handle.read(head)
    handle.seek(size - (limit - head))
    last = handle.read()
    omitted = size - limit
    return (
        first.decode("utf-8", "replace")
        + f"\n[... {omitted} bytes of stderr omitted ...]\n"
        + last.decode("utf-8", "replace")
    )


def _kill_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def kill_all() -> None:
    """Kill every child still running. Children live in their own sessions,
    so Ctrl-C in the terminal does not reach them by itself."""
    with _live_lock:
        pids = list(_live)
    for pid in pids:
        _kill_group(pid)


def raise_stack_limit(megabytes: int = 1024) -> None:
    """Give children a deep stack: recursive solutions are normal in this
    domain and judges run them with large stacks."""
    try:
        import resource

        soft, hard = resource.getrlimit(resource.RLIMIT_STACK)
        want = megabytes * 1024 * 1024
        if hard != resource.RLIM_INFINITY:
            want = min(want, hard)
        if soft == resource.RLIM_INFINITY or soft >= want:
            return
        resource.setrlimit(resource.RLIMIT_STACK, (want, hard))
    except (ImportError, ValueError, OSError):
        pass


T = TypeVar("T")
R = TypeVar("R")


def parallel_map(
    fn: Callable[[T], R],
    items: Iterable[T],
    jobs: int,
    on_result: Callable[[T, R], Any] | None = None,
    stop: Callable[[], bool] | None = None,
) -> list[tuple[T, R]]:
    """Map over `items` with `jobs` workers. Results come back in input order.

    `items` is consumed lazily, so it may be endless. `stop` is polled before
    each submission; once it returns True nothing new is started, and what is
    already running is allowed to finish. On Ctrl-C the running children are
    killed before re-raising.
    """
    source = iter(items)
    seen: list[T] = []
    results: dict[int, R] = {}

    def take() -> bool:
        """Pull the next item, unless told to stop or the input is exhausted."""
        if stop is not None and stop():
            return False
        try:
            seen.append(next(source))
        except StopIteration:
            return False
        return True

    if jobs <= 1:
        while take():
            index = len(seen) - 1
            results[index] = fn(seen[index])
            if on_result is not None:
                on_result(seen[index], results[index])
        return [(seen[i], results[i]) for i in sorted(results)]

    pool = ThreadPoolExecutor(max_workers=jobs)
    pending: dict[Any, int] = {}
    exhausted = False
    try:
        while True:
            while not exhausted and len(pending) < jobs:
                if take():
                    pending[pool.submit(fn, seen[-1])] = len(seen) - 1
                else:
                    exhausted = True
            if not pending:
                break
            done, _ = wait(list(pending), return_when=FIRST_COMPLETED)
            for future in done:
                index = pending.pop(future)
                results[index] = future.result()
                if on_result is not None:
                    on_result(seen[index], results[index])
    except BaseException:
        kill_all()
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    pool.shutdown(wait=True)
    return [(seen[i], results[i]) for i in sorted(results)]
