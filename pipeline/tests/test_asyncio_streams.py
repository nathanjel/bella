"""C-7-142. Socket ownership, stream framing and the executor and TLS boundaries."""
from __future__ import annotations

import errno
import shutil
import socket
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from conformance.harness import simulation_env
from pipeline.build import build
from pipeline.tests.test_asyncio_executor import START
from pipeline.tests.test_asyncio_import import run
from pipeline.tests.test_asyncio_runner import CORO, normal_startup as normal_startup
from pipeline.tests.test_ssl_absent import run as run_env

HERE = Path(__file__).with_name("asyncio_streams")
KINDS = ("tcp", "unix", "v6", "inet-dgram", "unix-dgram", "sock-dgram", "v6-dgram")


@pytest.fixture(autouse=True)
def default_warnings(monkeypatch: pytest.MonkeyPatch) -> None:
    # In particular, drop intentionally finalizes an unclosed StreamWriter.
    monkeypatch.delenv("PYTHONWARNINGS", raising=False)


def write_program(tmp_path: Path, name: str) -> Path:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    return program


def programs(tmp_path: Path, name: str) -> tuple[str, str]:
    if not shutil.which("g++"):
        pytest.skip("compiling the fixture requires g++")
    program = write_program(tmp_path, name)
    return str(program), str(build(program, "prog.py", notes=False))


def rows(kind: str) -> Iterator[tuple[str, str, str]]:
    dgram = kind.endswith("dgram")
    sends = ("address", "implicit", "other") if dgram else ("write", "lines", "eof")
    for op in (*sends, "read", "limits", "abort", "close"):
        for state in ("fresh", "connected", "gone", "closing", "closed"):
            yield kind, op, state
        if not dgram:
            yield kind, op, "local-eof"
            yield kind, op, "remote-eof"


def compare(program: str, binary: str, *args: str) -> str:
    expected = run(sys.executable, "-P", "-s", program, *args)
    assert expected[0] == 0 and expected[1] and not expected[2], (args, expected)
    assert run(binary, *args) == expected, args
    return expected[1]


def check_datagram_error(kind: str, op: str, out: str) -> None:
    prefix = f"{kind} {op} gone\nbefore True False ['made']\n"
    after = "after True False ['made']\n"
    lost = "('lost', 'NoneType')] True True\n"
    refusal = "('error', 'ConnectionRefusedError')"
    if kind == "unix-dgram":
        log = f"['made', {refusal}"
        assert out == prefix + f"after True False {log}]\ndone {log}, " + lost
    elif kind == "inet-dgram" and op == "other":
        assert out == prefix + "caught ValueError\n" + after + "done ['made', " + lost
    else:
        assert out == prefix + after + "packet b'abcd' tuple\n" + f"done ['made', {refusal}, " + lost


def test_matrix_size() -> None:
    cases = [row for kind in KINDS for row in rows(kind)]
    assert len(cases) == len(set(cases)) == 287
    states = {"fresh", "connected", "gone", "closing", "closed"}
    common = {"read", "limits", "abort", "close"}
    assert set(cases) == {
        (kind, op, state)
        for kind in ("tcp", "unix", "v6")
        for op in common | {"write", "lines", "eof"}
        for state in states | {"local-eof", "remote-eof"}
    } | {
        (kind, op, state)
        for kind in ("inet-dgram", "sock-dgram", "v6-dgram", "unix-dgram")
        for op in common | {"address", "implicit", "other"}
        for state in states
    }


def require_ipv6(kind: str) -> None:
    if not hasattr(socket, "AF_INET6"):
        pytest.skip(f"{kind} requires socket.AF_INET6")
    sock_type = socket.SOCK_DGRAM if kind == "v6-dgram" else socket.SOCK_STREAM
    try:
        sock = socket.socket(socket.AF_INET6, sock_type)
    except OSError as exc:
        if exc.errno in (errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT, errno.EPERM, errno.EACCES):
            pytest.skip(f"cannot create IPv6 {sock_type.name} ({errno.errorcode[exc.errno]})")
        raise
    with sock:
        try:
            sock.bind(("::1", 0))
        except OSError as exc:
            if exc.errno in (errno.EADDRNOTAVAIL, errno.EPERM, errno.EACCES):
                pytest.skip(f"cannot bind IPv6 {sock_type.name} to ::1 ({errno.errorcode[exc.errno]})")
            raise


@pytest.mark.parametrize("kind", KINDS)
def test_matrix(tmp_path: Path, kind: str) -> None:
    if kind.startswith("v6"):
        require_ipv6(kind)
    program, binary = programs(tmp_path, "matrix")
    for args in rows(kind):
        out = compare(program, binary, *args)
        if args[2] in ("connected", "remote-eof") and args[1] in ("write", "lines"):
            assert out.endswith("True True\nbytes b'abcd'\n")
        if args[2] == "connected" and args[1] == "read":
            assert "b'ping'" in out
        if args[2] == "connected" and args[1] == "other":
            assert ("caught ValueError" if kind == "inet-dgram" else "packet b'abcd'") in out
        if args[2] == "gone":
            if args[1] in ("write", "lines"):
                assert ("BrokenPipeError" if kind == "unix" else "ConnectionResetError") in out
            if args[1] in ("address", "implicit", "other"):
                check_datagram_error(kind, args[1], out)


def test_reuse_port(tmp_path: Path) -> None:
    if not hasattr(socket, "SO_REUSEPORT"):
        pytest.skip("no SO_REUSEPORT")
    with socket.socket() as sock:
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except OSError as exc:
            if exc.errno in (errno.ENOPROTOOPT, errno.EOPNOTSUPP, errno.EPERM, errno.EACCES):
                pytest.skip(f"cannot set IPv4 TCP SO_REUSEPORT ({errno.errorcode[exc.errno]})")
            raise
    out = compare(*programs(tmp_path, "servers"), "reuse", "tcp")
    assert out.splitlines()[1:] == [
        "options False False", "bool addr", "bool port", "options True True",
        "wrapper True",
    ]


@pytest.mark.parametrize("kind", ["tcp", "unix"])
def test_servers(tmp_path: Path, kind: str) -> None:
    program, binary = programs(tmp_path, "servers")
    for mode in ("forever", "close", "abort", "options", "flush", "discard", "lifecycle"):
        out = compare(program, binary, mode, kind)
        if mode == "lifecycle":
            assert "double RuntimeError" in out and "departed False False 0" in out
        if mode == "options" and kind == "tcp":
            assert out.endswith("address False\nbool addr\naddress True\nsupplied True\n")
        if mode in ("discard", "flush"):
            resume = "'resume', " if mode == "flush" else ""
            assert out.splitlines()[1:] == [
                "queued True ['made', 'pause']",
                f"closing True {mode == 'discard'}",
                f"['made', 'pause', {resume}('lost', 'NoneType')] "
                "['made', 'update', 'eof', ('lost', 'NoneType')] True",
            ]
    if kind == "unix":
        compare(program, binary, "paths", kind)


@pytest.mark.parametrize("kind", ["tcp", "unix"])
def test_streams(tmp_path: Path, kind: str) -> None:
    program, binary = programs(tmp_path, "streams")
    for mode in ("frames", "pressure", "sync", "raise", "cancel"):
        out = compare(program, binary, mode, kind)
        if mode == "frames":
            assert "ValueError b'ok\\n'\n" in out and "IncompleteReadError b'part' None True b''\n" in out
        if mode == "pressure":
            assert "pressure True False False\ncancelled\ndrained True 0 True\n" in out
        if mode == "raise":
            peer_type = "tuple" if kind == "tcp" else "str"
            assert out == (
                f"opened raise {kind} {peer_type}\ncleanup False\n"
                "callback b'' [(['exception', 'message', 'transport'], 'LookupError', False)]\n"
                "handler False True\n"
            )
    if kind == "unix":
        for mode in ("tuple", "wait", "drop", "line"):
            compare(program, binary, mode, kind)
    else:
        assert compare(program, binary, "reset", kind).count("ConnectionResetError") == 4


def test_endpoints(tmp_path: Path) -> None:
    program, binary = programs(tmp_path, "endpoints")
    for mode in ("bind", "connect", "unix", "datagram", "accept", "consumer"):
        out = compare(program, binary, mode)
        assert "pending True\ncancelled True" in out
        if mode in ("connect", "unix", "datagram"):
            assert "released [True]" in out
        if mode == "accept":
            assert "reused True b'y'" in out
    for mode, anchor in (
        ("vectors", "partial True b'abcd'"),
        ("refused", "dial ConnectionRefusedError"),
        ("empty", "lost RuntimeError"),
        ("raise", "lost LookupError"),
        ("reset", "lost ConnectionResetError b'x'"),
        ("address", "packet b'one'"),
        ("family", "broadcast False"),
        ("broadcast", "broadcast True"),
        ("queue", "queued True ['pause']\nclosed True ['pause', 'resume', 'NoneType']\n"
                  "sent [b'one', b'two']\npacket b'one'\npacket b'two'"),
    ):
        assert anchor in compare(program, binary, mode)
    assert run(sys.executable, "-P", "-s", program, "debug") == (0, "debug\nTrue\n", "")
    assert run(binary, "debug") == (70, "debug\n", f"bella: not implemented: {CORO}\n")


@pytest.mark.parametrize("mode", ["accept", "queue"])
def test_endpoints_evaluators(tmp_path: Path, mode: str) -> None:
    # A205. L2 refuses the module before it can dispatch either mode.
    program = str(write_program(tmp_path, "endpoints"))
    pipeline = HERE.parents[1]
    expected = run(sys.executable, "-P", "-s", program, mode)
    assert expected[0] == 0 and expected[1] and not expected[2]
    assert run(sys.executable, str(pipeline / "l1/run.py"), program, mode) == expected
    assert run(sys.executable, str(pipeline / "l2/run.py"), program, mode) == (
        70, "", "bella-eval2: unsupported: eval2 generated text is too deeply nested\n",
    )


# Extend B4 through the public wrappers. Never let CPython start the worker.
POOL = {
    "open_connection": "name service convert wild local happy tls",
    "start_server": "name service convert wild blank mixed",
    "create_connection": "happy tls",
    "sendfile": "fallback",
}
EARLY = {
    "open_connection": "conflict overflow wrong nul hostname timeout",
    "start_server": "conflict overflow wrong nul tls timeout",
    "create_connection": "hostname timeout",
    "create_server": "tls timeout",
}


def test_thread_boundary(tmp_path: Path) -> None:
    program, binary = programs(tmp_path, "boundary")
    for op, shapes in POOL.items():
        for shape in shapes.split():
            expected = run(sys.executable, "-P", "-s", program, op, shape, "reference")
            prefix = f"{op} {shape}\n"
            if shape == "convert":
                prefix += "convert\n"
            if op == "sendfile":
                prefix += "before True\n"
            prefix += "_worker 1\n"
            cleanup = "restore True True 2\n" if op == "sendfile" else ""
            assert expected == (0, prefix + cleanup + "reference\n", ""), (op, shape)
            assert run(binary, op, shape) == (70, prefix, START), (op, shape)


def test_validation_and_sendfile(tmp_path: Path) -> None:
    program, binary = programs(tmp_path, "boundary")
    for op, shapes in EARLY.items():
        for shape in shapes.split():
            error = {"wrong": "TypeError", "tls": "TypeError", "overflow": "OverflowError"}.get(shape, "ValueError")
            prefix = f"{op} {shape}\n" + ("convert\n" if shape == "overflow" else "")
            assert compare(program, binary, op, shape) == prefix + f"caught {error}\n"
    for shape in ("native", "native-paused", "disabled", "local"):
        out = compare(program, binary, "sendfile", shape)
        reading = shape != "native-paused"
        prefix = f"sendfile {shape}\nbefore {reading}\n"
        if shape == "disabled":
            assert out == prefix + "restore True True 0\ncaught SendfileNotAvailableError\n"
        else:
            if shape == "local":
                prefix += "submit readinto 6\n"
            assert out == prefix + f"sent 6 b'234567'\nrestore True {reading} 8\n"


def test_tls(tmp_path: Path) -> None:
    # D-20 omits _ssl. Observe the pin both with its provider and with the
    # same omission, including whether validation precedes socket ownership.
    program, binary = programs(tmp_path, "tls")
    env = simulation_env("D-20", sys.executable)
    common = {
        "server-true": "caught TypeError",
        "server-false": "caught TypeError",
        "server-object": "serving True",
        "plain": "plaintext True\nclosed True",
        "missing": "closed False\ncaught ValueError",
        "hostname": "closed False\ncaught ValueError",
        "false": "closed False\ncaught ValueError",
    }
    provider = {
        "upgrade": "TypeError", "writer": "TypeError", "timeout": "ValueError",
        "shutdown": "ValueError", "object": "AttributeError", "handshake": "SSLError",
    }
    for mode in (*common, *provider):
        command = (sys.executable, "-P", "-s", program, mode)
        full = run(*command)
        expected = run_env(*command, env=env)
        if mode in provider:
            prefix = mode + "\n" + ("" if mode in ("upgrade", "writer") else "closed True\n")
            assert full == (0, prefix + f"caught {provider[mode]}\n", "")
            assert expected == (0, prefix + "caught RuntimeError\n", "")
        else:
            assert expected == full == (0, f"{mode}\n{common[mode]}\n", "")
        assert run(binary, mode) == expected, mode
