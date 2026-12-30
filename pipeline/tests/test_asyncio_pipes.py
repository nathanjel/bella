"""C-7-143. Unix pipe transports, wakeup descriptors and interrupted selector waits."""
from __future__ import annotations

import os
import platform
import select
import signal
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_import import child_reaping, run
from pipeline.tests.test_asyncio_runner import normal_startup as normal_startup

HERE = Path(__file__).with_name("asyncio_pipes")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")


def programs(tmp_path: Path, name: str) -> tuple[str, str]:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    return str(program), str(build(program, "prog.py", notes=False))


def compare(program: str, binary: str, *args: str) -> None:
    want = run(sys.executable, "-P", "-s", program, *args)
    assert want[0] == 0 and want[1] and not want[2], (args, want)
    assert run(binary, *args) == want, args


def require_fd_listing() -> None:
    try:
        os.listdir("/proc/self/fd")
    except OSError:
        pytest.skip("cannot count open descriptors")


# Probe in a separate interpreter so even SIGINT and SIGCHLD are local to
# the probe. Only explicit policy denial of the send is a reason to skip.
SIGNAL_PROBE = """
import os, signal, sys
sig = int(sys.argv[1])
signal.signal(sig, lambda *args: None)
signal.pthread_sigmask(signal.SIG_UNBLOCK, [sig])
try:
    if sys.argv[2] == "kill":
        os.kill(os.getpid(), sig)
    else:
        signal.raise_signal(sig)
except PermissionError:
    sys.exit(77)
"""


def require_self_signal(number: int, method: str) -> None:
    result = run(sys.executable, "-P", "-s", "-c", SIGNAL_PROBE, str(int(number)), method)
    if result == (77, "", ""):
        pytest.skip(f"self-send of {signal.Signals(number).name} via {method} denied")
    assert result == (0, "", ""), result


@pytest.mark.parametrize("name", ["transports", "inputs", "streams", "wakeup"])
def test_asyncio_pipes(tmp_path: Path, name: str) -> None:
    require_fd_listing()
    if name == "wakeup":
        for number in (signal.SIGUSR1, signal.SIGUSR2, signal.SIGCHLD, signal.SIGTERM):
            require_self_signal(number, "raise_signal")
            require_self_signal(number, "kill")
    if name == "inputs":
        fifo = tmp_path / "fifo"
        try:
            os.mkfifo(fifo)
            try:
                reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
                try:
                    os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
                finally:
                    os.close(reader)
            finally:
                fifo.unlink()
        except OSError as exc:
            pytest.skip(f"cannot create and open a temporary FIFO ({exc.strerror})")
        program, binary = programs(tmp_path, name)
        compare(program, binary, program, str(fifo))
    else:
        compare(*programs(tmp_path, name))


SIGNALS = (
    signal.SIGUSR1, signal.SIGUSR2, signal.SIGTERM, signal.SIGINT,
    signal.SIGCHLD, signal.SIGALRM,
)


@pytest.mark.parametrize(("number", "method"), [
    (number, method) for number in SIGNALS for method in ("kill", "raise_signal", "none")
] + [
    (signal.SIGKILL, "none"), (-1, "none"),
])
def test_signal_handlers(tmp_path: Path, number: int, method: str) -> None:
    require_fd_listing()
    if method != "none":
        require_self_signal(number, method)
    program, binary = programs(tmp_path, "handlers")
    for state in ("new", "running", "stopped", "closed"):
        for operation in ("add", "replace", "remove", "absent", "pending", "discard",
                          "async", "invalid", "fail"):
            send = "none"
            if number in SIGNALS and state != "closed":
                if operation in ("pending", "discard"):
                    send = "raise_signal"
                elif operation in ("add", "replace", "invalid", "fail"):
                    send = "kill"
            if send == method:
                compare(program, binary, str(int(number)), state, operation)


@pytest.mark.parametrize("modes", [("read", "write"), ("fire", "cancel")])
def test_pipe_and_signal_cancellation(tmp_path: Path, modes: tuple[str, ...]) -> None:
    if "fire" in modes:
        require_self_signal(signal.SIGUSR1, "raise_signal")
    program, binary = programs(tmp_path, "cancel")
    for mode in modes:
        compare(program, binary, mode)


def test_asyncio_subprocess(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("_PYTHON_SUBPROCESS_USE_POSIX_SPAWN", raising=False)
    program, binary = programs(tmp_path, "subprocess")
    for mode in ("exec", "shell"):
        options = ["universal_newlines", "shell", "bufsize", "text", "encoding", "errors"]
        if mode == "shell":
            options.append("cmd")
        prefix = "".join(f"{key} ValueError\n" for key in options) + "start\n"
        assert run(sys.executable, "-P", "-s", program, mode) == (0, prefix + "exit 0\n", "")
        assert run(binary, mode) == (
            70, prefix, "bella: not implemented: _posixsubprocess.fork_exec (child processes)\n",
        ), mode


# Linux syscall numbers for (e)poll and select, including the libc wrappers'
# ppoll, epoll_pwait and pselect6. A sleeping process alone could be in nanosleep.
WAITS = {"x86_64": {7, 23, 232, 270, 271, 281, 441}, "aarch64": {22, 72, 73, 441}}


def interrupted(*command: str) -> tuple[int, str, str]:
    waits = WAITS.get(platform.machine())
    if not waits:
        pytest.skip("unknown Linux selector syscall numbers")
    marker = "waiting\n"
    # A pause between the child's timestamp and syscall entry can use
    # up the first window. Retry with a longer finite wait and overrun.
    for window in ("0.3", "0.6", "1.2", "2.4"):
        env = {**os.environ, "PYTHONHASHSEED": "0", "BELLA_TEST_WAIT": window}
        with child_reaping(), subprocess.Popen(
            command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        ) as child:
            assert child.stdout is not None
            try:
                end = time.monotonic() + 60
                # Unbuffered print may write the newline separately.
                first = ""
                while len(first) < len(marker):
                    remaining = end - time.monotonic()
                    if remaining <= 0 or not select.select([child.stdout], [], [], remaining)[0]:
                        raise TimeoutError(command)
                    chunk = os.read(child.stdout.fileno(), len(marker) - len(first))
                    if not chunk:
                        break
                    first += chunk.decode()
                path = Path(f"/proc/{child.pid}/syscall")
                sent = False
                while first == marker and child.poll() is None:
                    if time.monotonic() >= end:
                        raise TimeoutError(command)
                    try:
                        number = path.read_text().partition(" ")[0]
                    except OSError:
                        if child.poll() is not None:
                            break
                        pytest.skip("cannot observe child syscall through procfs")
                    if number.isdecimal() and int(number) in waits:
                        child.send_signal(signal.SIGUSR1)
                        sent = True
                        break
                    time.sleep(0.002)
                out, err = child.communicate(timeout=max(end - time.monotonic(), 0.1))
            finally:
                if child.poll() is None:
                    child.kill()
            result = child.returncode, first + out, err
            if child.returncode or err or not out.startswith("missed "):
                if child.returncode == -signal.SIGALRM:
                    pytest.fail(f"signal not delivered or wakeup stalled: {result}")
                assert sent and first == marker, result
                return result
    pytest.fail(f"signal not delivered in time, missed all four selector waits: {command}, last result {result}")


@pytest.mark.parametrize("name", ["EpollSelector", "PollSelector", "SelectSelector", "loop"])
def test_interrupts(tmp_path: Path, name: str) -> None:
    if name == "EpollSelector":
        try:
            select.epoll().close()
        except (AttributeError, OSError):
            pytest.skip("epoll is unavailable")
    program, binary = programs(tmp_path, "interrupts")
    traces = {
        "ready": f"{name} ready ['signal', 'ready', '!']",
        "raise": f"{name} raise ['signal', 'raised']",
        "expired": f"{name} expired ['signal', 'timeout', '!']",
    }
    if name == "loop":
        traces = {"wake": "loop ['signal', 'resumed']"}
    for mode, trace in traces.items():
        want = interrupted(sys.executable, "-P", "-s", program, name, mode)
        assert want == (0, f"waiting\n{trace}\n", "")
        assert interrupted(binary, name, mode) == want
