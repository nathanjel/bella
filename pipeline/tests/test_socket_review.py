"""A142. IDNA overrides and full argument diagnostics for the implemented socket calls."""
import subprocess
from pathlib import Path

from pipeline.tests.test_socket_type import binary, check_output, compare, compare_program


def test_codec_answers(tmp_path: Path) -> None:
    compare_program("codec_answers", tmp_path)


def test_socket_type_names(tmp_path: Path) -> None:
    compare_program("type_names", tmp_path)


def test_codec_stops(tmp_path: Path) -> None:
    exe = binary(tmp_path, "codec_stops")
    for name in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getaddrinfo",
                 "bind", "connect", "connect_ex", "sendto", "sendmsg"):
        for mode in ("fake", "empty", "dots", "long", "fallback", "iterator", "mapping", "label", "bytes", "array"):
            done = subprocess.run([exe, name, mode], cwd=tmp_path, capture_output=True, timeout=30)
            check_output(
                done, 70, b"encode ascii\n",
                b"bella: not implemented: the idna codec for a host name whose encode is the program's own\n",
            )


def test_socket_argument_text(tmp_path: Path) -> None:
    # Give a no-argument call an extra argument. Exercise the inner address tuples too.
    groups = (
        (0, "gethostname if_nameindex getdefaulttimeout __repr__ __del__ socket.close detach fileno "
            "getblocking gettimeout getsockname getpeername _accept"),
        (1, "__new__ close dup setdefaulttimeout setblocking settimeout shutdown inet_aton inet_ntoa gethostbyname "
            "gethostbyname_ex gethostbyaddr sethostname getprotobyname if_nametoindex if_indextoname "
            "bind address6 CMSG_LEN CMSG_SPACE connect connect_ex listen htons ntohs htonl ntohl"),
        (2, "recv recvfrom send sendall inet_pton inet_ntop getnameinfo getservbyname getservbyport bind4 name4 connect4 connect_ex4"),
        (3, "socketpair recv_into recvfrom_into sendto setsockopt getsockopt"),
        (4, "socket __init__ name6 bind6 connect6 connect_ex6 null sendmsg"),
        (6, "getaddrinfo"),
    )
    compare_groups(tmp_path, "argument_text", groups)


def test_deferred_int_conversions(tmp_path: Path) -> None:
    compare_groups(tmp_path, "deferred_ints", (
        (1, "recvmsg recvmsg_into sendmsg_afalg"),
        (2, "control"),
    ))


def compare_groups(tmp_path: Path, program: str, groups: tuple[tuple[int, str], ...]) -> None:
    exe = binary(tmp_path, program)
    failures = []
    for count, names in groups:
        for name in names.split():
            for i in range(max(count, 1)):
                try:
                    compare(exe, tmp_path, [name, str(i)])
                except AssertionError as e:
                    failures.append(str(e))
    if failures:
        raise AssertionError("\n".join(failures))
