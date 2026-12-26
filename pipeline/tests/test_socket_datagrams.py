"""Unix addresses, connected and unconnected datagrams on Linux."""
from pathlib import Path

import pytest

from pipeline.tests.test_socket_type import binary, compare, compare_program

PROGRAMS = ("unix_names", "unix_pairs", "unix_echo", "datagrams", "datagram_routes", "datagram_signals", "datagram_echo")
OPERATIONS = {
    "bind": 1, "connect": 1, "connect_ex": 1, "listen": 1, "_accept": 0, "getsockname": 0, "getpeername": 0,
    "sendto": 2, "sendto_flags": 3, "recvfrom": 2, "recvfrom_into": 3,
}


@pytest.mark.parametrize("name", PROGRAMS)
def test_datagrams(name: str, tmp_path: Path) -> None:
    compare_program(name, tmp_path)


def test_unix_arguments(tmp_path: Path) -> None:
    exe = binary(tmp_path, "unix_args")
    failures = []
    for kind in ("stream", "datagram"):
        for state in ("fresh", "bound", "connected", "closed", "detached"):
            for name, count in OPERATIONS.items():
                for i in range(max(count, 1)):
                    try:
                        compare(exe, tmp_path, [kind, state, name, str(i)])
                    except AssertionError as e:
                        failures.append(str(e))
    assert not failures, "\n".join(failures)
