"""socketmodule.c on Linux, compared with the pinned interpreter."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.build import build


def compare_program(name: str, folder: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program = folder / "prog.py"
    program.write_bytes((Path(__file__).parent / "socket" / f"{name}.txt").read_bytes())

    def run(command: list[str]) -> tuple[int, bytes, bytes]:
        done = subprocess.run(command, cwd=folder, env={**os.environ, "PYTHONHASHSEED": "0"},
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        return done.returncode, done.stdout, done.stderr

    want = run([sys.executable, "-P", "-s", "prog.py"])
    assert want[0] == 0 and want[1], want
    assert run([str(build(program, "prog.py", notes=False))]) == want


@pytest.mark.parametrize("name", ["names", "ownership", "descriptors", "adoption", "arguments", "review_type", "order",
                                  "finalize", "deferred", "hooks", "conversions", "messages", "addresses"])
def test_socket_type(name: str, tmp_path: Path) -> None:
    compare_program(name, tmp_path)


def test_socket_stops_at_call(tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program = tmp_path / "prog.py"
    program.write_bytes((Path(__file__).parent / "socket" / "stops.txt").read_bytes())
    binary = build(program, "prog.py", notes=False)
    for name in ("bind", "listen", "connect", "_accept", "recvmsg", "sendmsg", "getaddrinfo", "inet_aton",
                 "recvfrom_into", "sendmsg_afalg", "setsockopt", "recvmsg_into", "recvfrom", "sendto",
                 "getsockopt", "getnameinfo", "getservbyport", "inet_ntoa", "inet_ntop", "CMSG_LEN", "CMSG_SPACE",
                 "bind:a tuple subclass", "bind:a bool port", "bind:a bytearray host, a port by __index__",
                 "bind:the broadcast name"):
        done = subprocess.run([binary, name], cwd=tmp_path, capture_output=True, timeout=30)
        assert (done.returncode, done.stdout) == (70, b"True True\n"), done
        operation = name.partition(":")[0]             # a row "operation:shape" holds an argument shape CPython accepts
        assert done.stderr.endswith(f"bella: not implemented: _socket.{operation} (sockets: step 3 or later)\n".encode()), done


@pytest.mark.parametrize("name", ["idna", "delegating"])
def test_socket_conversion_stops(name: str, tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("needs g++")
    program = tmp_path / "prog.py"
    program.write_bytes((Path(__file__).parent / "socket" / f"{name}.txt").read_bytes())
    binary = build(program, "prog.py", notes=False)

    def stop(message: str, *args: str) -> None:
        done = subprocess.run([binary, *args], cwd=tmp_path, capture_output=True, timeout=30)
        assert (done.returncode, done.stdout) == (70, b""), done
        assert done.stderr == f"bella: not implemented: {message}\n".encode(), done

    if name == "idna":
        for fn in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
            for i in range(3):
                stop(f"_socket.{fn} (sockets: step 3 or later)", fn, str(i))
    else:
        for mode in ("out", "into", "pair"):
            stop("[P2+] the buffer protocol of a class over bytes or bytearray "
                 "(its own __buffer__ or __release_buffer__; spec section 6)", mode)
