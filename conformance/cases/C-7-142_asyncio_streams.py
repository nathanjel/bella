# clause: C-7-142
# spec: section 7 (Concurrency)
# status: P1
# source: Lib/asyncio/streams.py, base_events.py, selector_events.py, unix_events.py
"""Plaintext transports and streams on one loop, without a resolver."""
import asyncio
import contextlib
import os
import signal
import socket
import tempfile

LOCAL = ("127.0.0.1", 0)
BLOCK = bytes(range(251)) * 1024


class Wire(asyncio.Protocol):
    def __init__(self, keep: bool) -> None:
        self.keep = keep
        self.trace: list[str] = []
        self.data = bytearray()
        self.ready = asyncio.Event()
        self.eof = asyncio.Event()
        self.lost = asyncio.Event()
        self.transport: asyncio.Transport

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        assert isinstance(transport, asyncio.Transport)
        self.transport = transport
        self.trace.append("made")
        self.ready.set()

    def data_received(self, data: bytes) -> None:
        if not self.data:
            self.trace.append("data")
        self.data.extend(data)

    def pause_writing(self) -> None:
        self.trace.append("pause")

    def resume_writing(self) -> None:
        self.trace.append("resume")

    def eof_received(self) -> bool:
        self.trace.append("keep" if self.keep else "eof")
        self.eof.set()
        return self.keep

    def connection_lost(self, exc: Exception | None) -> None:
        self.trace.append("lost " + type(exc).__name__)
        self.lost.set()

    def show(self, expected: bytes) -> None:
        print(self.trace, self.data == expected, self.transport.is_closing())


def fill(t: asyncio.WriteTransport) -> int:
    # The receiver is paused. Count complete blocks until pause_writing.
    t.get_extra_info("socket").setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
    high = t.get_write_buffer_limits()[1]
    for count in range(1, 65):  # At most 16 MiB per fill.
        t.write(BLOCK)
        if t.get_write_buffer_size() > high:
            return count
    raise AssertionError("no backpressure within the fill budget")


def describe(t: asyncio.Transport) -> None:
    print("socket", type(t.get_extra_info("socket")).__name__, t.can_write_eof(), t.is_closing())
    for name in ("sockname", "peername"):
        addr = t.get_extra_info(name)
        print(name, type(addr).__name__, len(addr) if isinstance(addr, tuple) else bool(addr))


async def wires(path: str) -> None:
    loop = asyncio.get_running_loop()
    peer = Wire(True)
    client = Wire(False)
    if path:
        server = await loop.create_unix_server(lambda: peer, path, start_serving=False)
    else:
        server = await loop.create_server(lambda: peer, *LOCAL, backlog=5, reuse_address=True,
                                          start_serving=False)
    async with server:
        print("bound", server.is_serving(), len(server.sockets), type(server.sockets[0]).__name__)
        await server.start_serving()
        print("serving", server.is_serving())
        if path:
            await loop.create_unix_connection(lambda: client, path)
        else:
            host, port = server.sockets[0].getsockname()
            await loop.create_connection(lambda: client, host, port)
        await peer.ready.wait()
        a, b = client.transport, peer.transport
        describe(a)
        describe(b)
        print("reading", b.is_reading())
        b.pause_reading()
        print("paused", b.is_reading())
        low, high = a.get_write_buffer_limits()
        print("limits", low > 0, high == 4 * low, a.get_write_buffer_size())
        a.set_write_buffer_limits(high=1024, low=0)
        print("set", a.get_write_buffer_limits())
        a.write(b"hello")
        count = fill(a) if path else 0
        if path:
            # writelines retries even an already paused writer synchronously.
            print("queued", a.get_write_buffer_size() > 1024, client.trace)
        a.writelines([b"abc", b"", b"def"])
        a.write_eof()
        b.resume_reading()
        print("resume", b.is_reading())
        await peer.eof.wait()
        print("half", b.is_closing(), a.get_write_buffer_size())
        b.write(b"reply")
        b.write_eof()
        await client.lost.wait()
        b.close()
        await peer.lost.wait()
        client.show(b"reply")
        peer.show(b"hello" + BLOCK * count + b"abcdef")
    print("closed", server.is_serving(), len(server.sockets), bool(path) and os.path.exists(path))


async def buffered(r: asyncio.StreamReader, n: int) -> None:
    # Wait for *delivery*, not for an arbitrary number of scheduler turns.
    while len(r._buffer) < n:  # type: ignore[attr-defined]
        await asyncio.sleep(0)


async def streams(path: str) -> None:
    accepted: asyncio.Future[tuple[asyncio.StreamReader, asyncio.StreamWriter]] = (
        asyncio.get_running_loop().create_future()
    )

    def connected(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        accepted.set_result((r, w))

    async with await asyncio.start_unix_server(connected, path, limit=8) as server:
        reader, writer = await asyncio.open_unix_connection(path, limit=len(BLOCK))
        r, w = await accepted
        print("streams", server.is_serving(), type(writer.get_extra_info("socket")).__name__,
              writer.get_extra_info("peername") == path, reader.at_eof(), writer.is_closing())
        split = asyncio.create_task(r.readuntil(b"<>"))
        writer.write(b"ab<")
        await buffered(r, 3)
        print("split", split.done())
        writer.write(b">line\n")
        print(await split, await r.readline())
        pending = asyncio.create_task(r.readexactly(6))
        writer.write(b"old")
        await buffered(r, 3)
        print("cancel", pending.cancel())
        try:
            await pending
        except asyncio.CancelledError as exc:
            print(type(exc).__name__)
        writer.write(b"new")
        print("retry", await r.readexactly(6))
        writer.write(b"123456789!")
        try:
            await r.readuntil(b"!")
        except asyncio.LimitOverrunError as over:
            print(type(over).__name__, over.consumed, await r.readexactly(10))
        writer.write(b"end")
        writer.write_eof()
        try:
            await r.readexactly(4)
        except asyncio.IncompleteReadError as short:
            print(type(short).__name__, short.partial, short.expected, r.at_eof())
        reader_transport = writer.transport
        assert isinstance(reader_transport, asyncio.Transport)
        reader_transport.pause_reading()
        count = fill(w.transport)
        drain = asyncio.create_task(w.drain())
        await asyncio.sleep(0)
        print("blocked", drain.done(), w.transport.get_write_buffer_size() > 0)
        reader_transport.resume_reading()
        # Consume concurrently so the reader limit cannot stall drain.
        reading = asyncio.create_task(reader.read())
        await drain
        w.write_eof()
        data = await reading
        print("drained", data == BLOCK * count, reader.at_eof())
        for end in (writer, w):
            end.close()
            await end.wait_closed()
            print("writer", end.is_closing())


async def handlers(fail: bool) -> None:
    loop = asyncio.get_running_loop()
    started = asyncio.Event()
    calls: list[str] = []
    handlers: list[asyncio.Task[object]] = []

    async def serve(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        handlers.append(task)
        started.set()
        try:
            if fail:
                raise LookupError
            await r.read()
        finally:
            calls.append("finally")

    def report(loop: asyncio.AbstractEventLoop, context: dict[str, object]) -> None:
        calls.extend(sorted(context))
        calls.append(type(context["exception"]).__name__)

    loop.set_exception_handler(report)
    async with await asyncio.start_server(serve, *LOCAL) as server:
        host, port = server.sockets[0].getsockname()
        reader, writer = await asyncio.open_connection(host, port)
        await started.wait()
        if not fail:
            handlers[0].cancel()
        print("handler", await reader.read(), calls, handlers[0].cancelled())
        writer.close()
        await writer.wait_closed()
    loop.set_exception_handler(None)


class Packets(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.trace: list[str] = []
        self.arrived = asyncio.Event()
        self.closed = asyncio.Event()

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.trace.append("made")

    def datagram_received(self, data: bytes, addr: object) -> None:
        self.trace.extend([data.decode("ascii"), type(addr).__name__])
        self.arrived.set()

    def connection_lost(self, exc: Exception | None) -> None:
        self.trace.append(type(exc).__name__)
        self.closed.set()


async def packets(path: str) -> None:
    loop = asyncio.get_running_loop()
    a, b = Packets(), Packets()
    if path:
        left = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        right = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        left.bind("a")
        right.bind("b")
        right.connect("a")
        t, _ = await loop.create_datagram_endpoint(lambda: a, sock=left)
        u, _ = await loop.create_datagram_endpoint(lambda: b, sock=right)
    else:
        t, _ = await loop.create_datagram_endpoint(lambda: a, local_addr=LOCAL)
        u, _ = await loop.create_datagram_endpoint(lambda: b, remote_addr=t.get_extra_info("sockname"))
    u.sendto(b"ping")
    await a.arrived.wait()
    t.sendto(b"pong", u.get_extra_info("sockname"))
    await b.arrived.wait()
    t.close()
    u.abort()
    await a.closed.wait()
    await b.closed.wait()
    print("packets", a.trace, b.trace, t.is_closing(), u.is_closing())


async def main(path: str) -> None:
    for address in ("", path):
        await wires(address)
        await packets(address)
    await streams(path)
    await handlers(True)
    await handlers(False)


signal.alarm(60)
# Linux allows 107 pathname bytes. Bind relative to the temporary
# directory so even a long temp base costs nothing (one byte per name).
with tempfile.TemporaryDirectory() as directory, contextlib.chdir(directory):
    asyncio.run(main("s"))
