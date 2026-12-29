"""Darwin wait4 reports the individual child's high-water RSS in bytes."""

import os, sys, time, tempfile, subprocess, signal, hashlib


def measure(cmd, timeout=300):
    if sys.platform != "darwin":
        raise RuntimeError("Peak RSS reporting is calibrated for macOS")
    args = list(map(str, cmd))
    with tempfile.TemporaryFile() as log:
        actions = [(os.POSIX_SPAWN_DUP2, log.fileno(), fd) for fd in [1, 2]]
        start = time.perf_counter_ns()
        pid = os.posix_spawn(args[0], args, os.environ, file_actions=actions)

        def abort(*_):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        previous = signal.signal(signal.SIGALRM, abort)
        signal.alarm(timeout)
        try:
            _, status, usage = os.wait4(pid, 0)
            elapsed = (time.perf_counter_ns() - start) / 1e6
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        log.seek(0)
        return (
            subprocess.CompletedProcess(
                args, os.waitstatus_to_exitcode(status), stderr=log.read()
            ),
            elapsed,
            usage.ru_maxrss,
        )


def hash_stream(f):
    h = hashlib.sha256()
    while chunk := f.read(1024 * 1024):
        h.update(chunk)
    return h.hexdigest()
