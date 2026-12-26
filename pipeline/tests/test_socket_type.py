"""socketmodule.c on Linux, compared with the pinned interpreter."""
import os
import shutil
import subprocess
import sys
from itertools import zip_longest
from pathlib import Path

import pytest

from pipeline.build import build


def binary(folder: Path, name: str) -> Path:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program = folder / "prog.py"
    program.write_bytes((Path(__file__).parent / "socket" / f"{name}.txt").read_bytes())
    return build(program, "prog.py", notes=False)


def check_output(done: subprocess.CompletedProcess[bytes], status: int, stdout: bytes, stderr: bytes) -> None:
    for stream, want, got in (("stdout", stdout, done.stdout), ("stderr", stderr, done.stderr)):
        for i, (left, right) in enumerate(zip_longest(want.splitlines(True), got.splitlines(True))):
            if left != right:
                raise AssertionError(f"{done.args} {stream} row {i} (zero-based), exit {done.returncode}\n"
                                     f"expected {left!r}\ncompiled {right!r}")
    assert done.returncode == status, done.args


def compare(exe: Path, folder: Path, args: list[str], fds: tuple[int, ...] = ()) -> None:
    def run(command: list[str]) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run([*command, *args], cwd=folder, env={**os.environ, "PYTHONHASHSEED": "0"},
                              pass_fds=fds, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)

    want = run([sys.executable, "-P", "-s", "prog.py"])
    assert want.returncode == 0 and want.stdout, (args, want.returncode, want.stderr)
    check_output(run([str(exe)]), want.returncode, want.stdout, want.stderr)


def compare_program(name: str, folder: Path) -> None:
    compare(binary(folder, name), folder, [])


@pytest.mark.parametrize("name", ["names", "ownership", "descriptors", "adoption", "arguments", "review_type", "order",
                                  "finalize", "deferred", "hooks", "conversions", "messages", "addresses"])
def test_socket_type(name: str, tmp_path: Path) -> None:
    compare_program(name, tmp_path)


def test_socket_stops_at_call(tmp_path: Path) -> None:
    exe = binary(tmp_path, "stops")
    for name in ("bind", "listen", "connect", "connect_ex", "_accept", "recvmsg", "sendmsg",
                 "recvfrom_into", "sendmsg_afalg", "setsockopt", "recvmsg_into", "recvfrom", "sendto",
                 "getsockopt"):
        done = subprocess.run([exe, name], cwd=tmp_path, capture_output=True, timeout=30)
        reason = "sendmsg ancillary data" if name == "sendmsg" else f"{name} (sockets: step 3 or later)"
        check_output(done, 70, b"True True\n", f"bella: not implemented: _socket.{reason}\n".encode())


@pytest.mark.parametrize("name", ["idna", "delegating"])
def test_socket_conversion_stops(name: str, tmp_path: Path) -> None:
    exe = binary(tmp_path, name)

    def stop(message: str, *args: str) -> None:
        done = subprocess.run([exe, *args], cwd=tmp_path, capture_output=True, timeout=30)
        check_output(done, 70, b"", f"bella: not implemented: {message}\n".encode())

    if name == "idna":
        for fn in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getaddrinfo",
                   "bind", "connect", "connect_ex", "sendto", "sendmsg"):
            for host in ("unicode", "surrogate"):
                stop("the idna codec for a host name with a character outside ASCII", fn, host)
    else:
        for mode in ("out", "into", "pair"):
            stop("[P2+] the buffer protocol of a class over bytes or bytearray "
                 "(its own __buffer__ or __release_buffer__; spec section 6)", mode)
