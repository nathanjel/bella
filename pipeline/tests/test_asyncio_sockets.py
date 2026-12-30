"""C-7-141. Each socket state gets a fresh loop, descriptors and process."""
from __future__ import annotations

import shutil
import socket
import struct
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from pipeline.build import build
from pipeline.tests.test_asyncio_executor import START
from pipeline.tests.test_asyncio_import import run
from pipeline.tests.test_asyncio_runner import normal_startup as normal_startup

HERE = Path(__file__).with_name("asyncio_sockets")
pytestmark = pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")
READS = ("recv", "recv_into", "recvfrom", "recvfrom_into")
OPS = (*READS, "connect", "accept", "sendall", "sendto", "sendfile")


def programs(tmp_path: Path, name: str) -> tuple[str, str]:
    program = tmp_path / "prog.py"
    source = (HERE / f"{name}.txt").read_text(encoding="utf-8")
    program.write_text("# mypy: ignore-errors\n" + source, encoding="utf-8")
    return str(program), str(build(program, "prog.py", notes=False))


def rows(family: str) -> Iterator[tuple[str, str, str]]:
    dgram = family.endswith("dgram")
    for op in OPS:
        for state in ("blocking", "wrong", "bad_socket", "fresh", "closed"):
            yield op, family, state
        if dgram and op in ("accept", "sendfile") or not dgram and op == "sendto":
            continue
        for state in ("ready", "idle", "loop"):
            yield op, family, state
        if op == "connect" and family in ("tcp", "v6"):
            yield op, family, "preconnected"
        if op not in ("accept", "connect"):
            yield op, family, "zero"
            if family.startswith("unix") or op in READS and dgram:
                yield op, family, "peer"
            if family == "unix" or op in READS and not dgram:
                yield op, family, "hangup"
        # UDP sends and Unix / datagram connects normally finish inline.
        if (op in READS or op == "accept" or op == "connect" and family in ("tcp", "v6")
                or op.startswith("send") and (not dgram or family == "unix-dgram")):
            for state in ("wait", "cancel"):
                yield op, family, state


def check_loopback(family: str, *, refuse: bool = False, reset: bool = False,
                   creation_only: bool = False) -> None:
    """Probe the host independently of asyncio and of either program under test."""
    unix = family.startswith("unix")
    ipv6 = family.startswith("v6")
    dgram = family.endswith("dgram")
    kind = socket.SOCK_DGRAM if dgram else socket.SOCK_STREAM
    address = "" if unix else ("::1" if ipv6 else "127.0.0.1", 0)
    step = "socket creation"
    try:
        af = socket.AF_UNIX if unix else socket.AF_INET6 if ipv6 else socket.AF_INET
        if creation_only:
            socket.socket(af, kind).close()
            return
        with socket.socket(af, kind) as server, socket.socket(af, kind) as client:
            server.settimeout(5)
            client.settimeout(5)
            step = "bind"
            server.bind(address)
            if refuse:
                step = "connection refusal"
                try:
                    client.connect(server.getsockname())
                except ConnectionRefusedError:
                    return
                pytest.skip(f"no {family} loopback refusal on a bound nonlistener")
            if dgram:
                client.bind(address)
                step = "datagram delivery"
                client.sendto(b"x", server.getsockname())
                if server.recvfrom(1) != (b"x", client.getsockname()):
                    pytest.skip(f"no {family} loopback delivery with source address")
                step = "connected datagram reply"
                client.connect(server.getsockname())
                server.connect(client.getsockname())
                server.sendall(b"y")
                if client.recv(1) != b"y":
                    pytest.skip(f"no {family} loopback reply")
                return
            step = "listen"
            server.listen()
            step = "connect and accept"
            client.connect(server.getsockname())
            peer, _ = server.accept()
            with peer:
                peer.settimeout(5)
                step = "stream delivery"
                client.sendall(b"x")
                if peer.recv(1) != b"x":
                    pytest.skip(f"no {family} loopback delivery")
                if reset:
                    step = "abortive close"
                    peer.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            if reset:
                try:
                    client.recv(1)
                except ConnectionResetError:
                    pass
                else:
                    pytest.skip(f"no {family} loopback reset after abortive close")
    except (AttributeError, OSError) as exc:
        pytest.skip(f"no {family} loopback ({step}, {type(exc).__name__})")


@pytest.mark.parametrize("family", [
    "unix", "unix-dgram", "tcp", "inet-dgram", "v6", "v6-dgram", "tcp-refusal", "v6-refusal",
])
def test_matrix(tmp_path: Path, family: str) -> None:
    refuse = family.endswith("-refusal")
    family = family.removesuffix("-refusal")
    check_loopback(family, refuse=refuse)
    program, binary = programs(tmp_path, "matrix")
    for args in rows(family):
        if (args == ("connect", family, "fresh") and family in ("tcp", "v6")) != refuse:
            continue
        expected = run(sys.executable, "-P", "-s", program, *args)
        assert expected[0] == 0 and expected[1] and not expected[2], (args, expected)
        op, _, state = args
        lines = expected[1].splitlines()
        assert lines[0] == " ".join(args), args
        if state == "blocking":
            assert "caught ValueError" in lines, args
        if (op == "connect" and family in ("tcp", "v6")
                and state in ("ready", "wait", "cancel", "fresh", "idle", "loop", "preconnected")):
            assert lines[1] == "connect registration True", args
            outcomes = {
                "fresh": ("ConnectionRefusedError",),
                "cancel": ("CancelledError",),
                "preconnected": ("OSError EISCONN", "success"),
                "idle": ("RuntimeError", "success"),
                "loop": ("RuntimeError", "success"),
            }.get(state, ("success",))
            if state == "cancel":
                assert lines[2] == "cancel True", args
            assert lines[3 if state == "cancel" else 2] in [
                f"connect outcome True {outcome}" for outcome in outcomes
            ], args
        elif state in ("cancel", "wait", "hangup"):
            event = 1 if op in (*READS, "accept") else 2
            assert lines[1] == f"first False {event}", args
            if state == "cancel":
                assert lines[2:4] == ["cancel True", "caught CancelledError"], args
            if state == "hangup" and op == "sendfile":
                assert lines[2] in ("repaired True BrokenPipeError", "repaired True exhausted"), args
            if op in ("sendall", "sendfile") and not family.endswith("dgram"):
                if state == "wait":
                    assert "whole 514048 2974463751 True" in lines, args
                if state == "cancel":
                    assert "prefix True True" in lines, args
                    if op == "sendfile":
                        assert "position True 0" in lines, args
        if state in ("cancel", "wait", "hangup"):
            assert lines.count("after 0 False False") == (2 if state == "cancel" else 1), args
        assert run(binary, *args) == expected, args


@pytest.mark.parametrize(("family", "modes"), [
    ("", ("files", "turns", "transport")),
    ("tcp", ("peer",)),
    ("inet-dgram", ("short", "too_many", "badhost", "overflow", "nul", "literal")),
])
def test_details(tmp_path: Path, family: str, modes: tuple[str, ...]) -> None:
    if family:
        check_loopback(family, reset=family == "tcp", creation_only=family == "inet-dgram")
    program, binary = programs(tmp_path, "details")
    for mode in modes:
        expected = run(sys.executable, "-P", "-s", program, mode)
        assert expected[0] == 0 and expected[1] and not expected[2], (mode, expected)
        assert run(binary, mode) == expected, mode


@pytest.mark.parametrize("modes", [
    ("name", "service", "none", "closed"), ("memory", "device"),
], ids=["ipv4", "files"])
def test_socket_thread_boundary(tmp_path: Path, modes: tuple[str, ...]) -> None:
    if "name" in modes:
        check_loopback("inet-dgram", creation_only=True)
    program, binary = programs(tmp_path, "details")
    for mode in modes:
        # Trace through queueing on both sides. CPython raises at the
        # start call, Bella enters it and must stop even under BaseException.
        prefix = mode + "\n_worker 1\n"
        assert run(sys.executable, "-P", "-s", program, mode, "reference") == (
            0, prefix + "reference\n", "",
        )
        assert run(binary, mode) == (70, prefix, START), mode


@pytest.mark.parametrize("family", ["tcp", "refusal", "inet-dgram"])
def test_loopback(tmp_path: Path, family: str) -> None:
    check_loopback("tcp" if family == "refusal" else family, refuse=family == "refusal")
    program, binary = programs(tmp_path, "network")
    want = run(sys.executable, "-P", "-s", program, family)
    assert want[0] == 0 and not want[2], want
    if family == "tcp":
        assert "connect True\n" in want[1], want
    elif family == "refusal":
        assert "refused ConnectionRefusedError\n" in want[1], want
    else:
        assert "reply 1 5\n" in want[1], want
    assert run(binary, family) == want


@pytest.mark.parametrize("family", ["unix", "unix-dgram", "tcp", "inet-dgram"])
def test_registrations(tmp_path: Path, family: str) -> None:
    if not family.startswith("unix"):
        check_loopback(family)
    program, binary = programs(tmp_path, "registrations")
    for mode in ("pair", "blocking", "cancel"):
        want = run(sys.executable, "-P", "-s", program, family, mode)
        assert want[0] == 0 and want[1] and not want[2], (mode, want)
        if mode == "cancel":
            assert want[1].count("cancel [(True, True)] False False") == 2, want
        assert run(binary, family, mode) == want, mode


def test_reset(tmp_path: Path) -> None:
    check_loopback("tcp", reset=True)
    program, binary = programs(tmp_path, "registrations")
    for mode in (*READS, "sendall", "sendfile"):
        want = run(sys.executable, "-P", "-s", program, "tcp", mode)
        assert want[0] == 0 and want[1] and not want[2], (mode, want)
        assert run(binary, "tcp", mode) == want, mode
