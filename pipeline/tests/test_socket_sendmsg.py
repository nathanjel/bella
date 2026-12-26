"""Vectored output and the socket library's stream consumers."""
import subprocess
from itertools import product
from pathlib import Path

import pytest

from pipeline.tests.test_socket_type import binary, check_output, compare, compare_program


@pytest.mark.parametrize("program", ["io", "transport", "signals", "limits", "release"])
def test_sendmsg(program: str, tmp_path: Path) -> None:
    compare_program(f"sendmsg_{program}", tmp_path)


def test_sendmsg_arguments(tmp_path: Path) -> None:
    exe = binary(tmp_path, "sendmsg_args")
    failures = []
    for args in product(("unix", "v4", "v6"), ("stream", "datagram"),
                        ("fresh", "bound", "connected", "closed", "detached"), "0123"):
        try:
            compare(exe, tmp_path, list(args))
        except (AssertionError, subprocess.TimeoutExpired) as exc:
            failures.append(f"{args} {exc}")
    assert not failures, "\n".join(failures)


def test_sendmsg_stops(tmp_path: Path) -> None:
    exe = binary(tmp_path, "sendmsg_stops")
    for mode in ("buffer", "control", "multiple", "send_fds", "recv_fds"):
        done = subprocess.run([exe, mode], cwd=tmp_path, capture_output=True, timeout=30)
        if mode in ("buffer", "control"):
            check_output(done, 70, b"export 0\n", b"bella: not implemented: [P2+] the buffer protocol (__buffer__)\n")
        elif mode == "multiple":
            check_output(done, 70, b"", b"bella: not implemented: _socket.sendmsg ancillary data\n")
        else:
            # The same entry stops as test_subprocess_import.test_entry_stops_after_binding.
            reason = f"[P2+] socket:{mode} is not supported in phase 1 (closure.lock.json unsupported_functions)"
            check_output(done, 70, b"", f"bella: not implemented: {reason}\n".encode())
