"""Internet socket addresses, name service and argument converters on Linux."""
import socket
from pathlib import Path

import pytest

from pipeline.tests.test_socket_type import binary, compare, compare_program


@pytest.mark.parametrize("name", ["hostnames", "nameservice"])
def test_name_service(name: str, tmp_path: Path) -> None:
    compare_program(name, tmp_path)


def test_internet_arguments(tmp_path: Path) -> None:
    exe = binary(tmp_path, "internet_args")
    # Keep an unexpected stop on one parameter from hiding the others.
    failures = []
    for count, names in (
        (0, "gethostname if_nameindex getsockname getpeername"),
        (1, "inet_aton inet_ntoa gethostbyname gethostbyname_ex gethostbyaddr sethostname "
            "getprotobyname if_nametoindex if_indextoname bind"),
        (2, "inet_pton inet_ntop getnameinfo getservbyname getservbyport bind4"),
        (4, "name6 bind6"),
        (6, "getaddrinfo"),
    ):
        for name in names.split():
            for i in range(max(count, 1)):
                try:
                    compare(exe, tmp_path, [name, str(i)])
                except AssertionError as e:
                    failures.append(str(e))
    if failures:
        raise AssertionError("\n".join(failures))


def test_connected_names(tmp_path: Path) -> None:
    exe = binary(tmp_path, "peer")
    for af, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            listener = socket.socket(af)
            with listener:
                listener.bind((host, 0))
                listener.listen()
                with socket.socket(af) as client:
                    client.connect(listener.getsockname())
                    server, _ = listener.accept()
                    with server:
                        for endpoint in (client, server):
                            fd = endpoint.fileno()
                            args = [str(fd), str(endpoint.getsockname()[1]), str(endpoint.getpeername()[1])]
                            compare(exe, tmp_path, args, (fd,))
        except OSError:
            if af != socket.AF_INET6:
                raise
