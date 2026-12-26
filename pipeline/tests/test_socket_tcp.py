"""A loopback TCP server and clients sharing one thread."""
import os
import resource
import select
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.tests.test_socket_type import binary, compare, compare_program


@pytest.mark.parametrize("name", ["connect", "options", "library", "flags", "signals", "echo", "sendfile"])
def test_tcp(name: str, tmp_path: Path) -> None:
    compare_program(f"tcp_{name}", tmp_path)


def test_tcp_arguments(tmp_path: Path) -> None:
    exe = binary(tmp_path, "tcp_args")
    failures = []
    for state in ("fresh", "bound", "listening", "connected", "closed", "detached"):
        for name, count in (("connect", 1), ("connect_ex", 1), ("listen", 1), ("_accept", 0),
                            ("setsockopt", 3), ("null", 4), ("getsockopt", 3)):
            for i in range(max(count, 1)):
                try:
                    compare(exe, tmp_path, [state, name, str(i)])
                except AssertionError as e:
                    failures.append(str(e))
    assert not failures, "\n".join(failures)


def test_connect_poll_error(tmp_path: Path) -> None:
    exe = binary(tmp_path, "tcp_poll")

    def run(command: list[str]) -> tuple[int, bytes, bytes]:
        with subprocess.Popen(command, cwd=tmp_path, env={**os.environ, "PYTHONHASHSEED": "0"},
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            try:
                assert child.stdout is not None
                assert select.select([child.stdout], [], [], 30)[0], "no ready line from child"
                ready = child.stdout.readline()
                assert ready == b"ready\n", ready
                # One pollfd now exceeds the child's soft limit. Existing descriptors still work.
                limit = resource.RLIMIT_NOFILE
                _, hard = resource.prlimit(child.pid, limit)
                resource.prlimit(child.pid, limit, (0, hard))
                out, err = child.communicate(b"\n", timeout=30)
                return child.returncode, ready + out, err
            finally:
                if child.poll() is None:
                    child.kill()

    want = run([sys.executable, "-P", "-s", "prog.py"])
    assert want[0] == 0 and b"SystemError" in want[1], want
    assert run([str(exe)]) == want
