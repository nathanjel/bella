#!/usr/bin/env python3
"""Exercise a framed echo service with two concurrent streams.

A one-byte stream number identifies the even or odd requests. Each subsequent
frame has a four-byte network-order length followed by that many bytes.
The input gives the cut position in the frame and the text to send.
"""
from __future__ import annotations

import asyncio
import gc
import os
import socket
import struct
import sys
import warnings
from collections.abc import Coroutine
from contextvars import Context
from pathlib import Path
from typing import Never

HOST = "127.0.0.1"
HEADER = 4
WATCHDOG = 180
# On Linux the 8 KiB requests gave 16 KiB each on sender and accepted
# receiver. With reads paused, 496 KiB of a 512 KiB write stayed buffered.
# Allow ample room over both buffers, TCP segmentation and the high mark.
SOCKET_BUFFER = 8192
BULK = b"0123456789abcdef" * 32768


def frame(body: bytes) -> bytes:
    return struct.pack("!I", len(body)) + body


def length(header: bytes) -> int:
    size, = struct.unpack("!I", header)
    return int(size)


def checksum(body: bytes) -> int:
    total = 0
    for byte in body:
        total = (total * 31 + byte) % 65521
    return total


class Request:
    def __init__(self, number: int, cut: int, body: bytes) -> None:
        self.number = number
        self.cut = cut
        self.body = body
        assert 0 < cut < HEADER + len(body)
        self.fragment = asyncio.Event()
        self.received = 0
        self.result = ""


async def receive(reader: asyncio.StreamReader, request: Request) -> bytes:
    # The sender holds back the remainder until we have this exact fragment.
    first = await reader.readexactly(request.cut)
    request.received = len(first)
    request.fragment.set()
    if len(first) < HEADER:
        header = first + await reader.readexactly(HEADER - len(first))
        return await reader.readexactly(length(header))
    size = length(first[:HEADER])
    part = first[HEADER:]
    return part + await reader.readexactly(size - len(part))


async def close(writer: asyncio.StreamWriter) -> bool:
    sock = writer.get_extra_info("socket")
    writer.close()
    try:
        async with asyncio.timeout(WATCHDOG):
            await writer.wait_closed()
            return bool(sock.fileno() == -1)
    except TimeoutError:
        print("error: stream close watchdog expired")
        raise


class Echo:
    def __init__(self, requests: list[Request]) -> None:
        self.requests = requests
        self.started = asyncio.Event()
        self.reading = asyncio.Event()
        self.disconnected = False
        self.echoed = 0
        self.streams_closed = True
        self.header_received = asyncio.Event()
        self.permit = asyncio.Event()
        self.peer_read = False
        self.pressure = ""

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            stream = (await reader.readexactly(1))[0]
            assert stream in (0, 1)
            for request in self.requests[stream::2]:
                body = await receive(reader, request)
                assert body == request.body
                if request is self.requests[-1]:
                    # Hold the last reply until the client abandons the request.
                    self.started.set()
                    eof = await reader.read(1)
                    assert eof == b""
                    self.disconnected = True
                    return
                writer.write(frame(body))
                await writer.drain()
                self.echoed += 1
            if stream == 0:
                # Stop the transport itself so StreamReader cannot prefetch
                # the bulk body while the application is waiting for permission.
                size = length(await reader.readexactly(HEADER))
                transport = writer.transport
                assert isinstance(transport, asyncio.Transport)
                transport.pause_reading()
                self.header_received.set()
                await self.permit.wait()
                transport.resume_reading()
                first = await reader.readexactly(1)
                self.peer_read = True
                body = first + await reader.readexactly(size - 1)
                writer.write(frame(body))
                await writer.drain()
                self.echoed += 1
            eof = await reader.read(1)
            assert eof == b""
        finally:
            if not await close(writer):
                self.streams_closed = False

    async def bulk_exchange(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        sock = writer.get_extra_info("socket")
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SOCKET_BUFFER)
        transport = writer.transport
        transport.set_write_buffer_limits(high=16384, low=4096)
        low, high = transport.get_write_buffer_limits()

        async def drain() -> tuple[bool, bool]:
            await writer.drain()
            return self.peer_read, transport.get_write_buffer_size() <= low

        writer.write(struct.pack("!I", len(BULK)))
        await self.header_received.wait()
        writer.write(BULK)
        paused = transport.get_write_buffer_size() > high
        pending = asyncio.create_task(drain())
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        waiting = not pending.done()
        self.permit.set()
        peer_read, resumed = await pending
        self.pressure = f"paused={paused} waiting={waiting} peer_read={peer_read} low={resumed}"
        header = await reader.readexactly(HEADER)
        reply = await reader.readexactly(length(header))
        assert reply == BULK

    async def exchange(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, request: Request,
    ) -> None:
        data = frame(request.body)
        writer.write(data[:request.cut])
        await writer.drain()
        await request.fragment.wait()
        if request.number < 2:
            # Both streams must be in flight before either first frame completes.
            await self.requests[1 - request.number].fragment.wait()
        writer.write(data[request.cut:])
        await writer.drain()
        if request is self.requests[-1]:
            self.reading.set()
        header = await reader.readexactly(HEADER)
        reply = await reader.readexactly(length(header))
        assert reply == request.body
        request.result = f"bytes={len(reply)} checksum={checksum(reply)}"

    async def client(self, port: int, stream: int) -> None:
        reader, writer = await asyncio.open_connection(HOST, port)
        try:
            writer.write(bytes([stream]))
            await writer.drain()
            for request in self.requests[stream::2]:
                if request is self.requests[-1]:
                    async with asyncio.TaskGroup() as group:
                        pending = group.create_task(self.exchange(reader, writer, request))
                        await self.reading.wait()
                        await self.started.wait()
                        pending.cancel()
                    assert pending.cancelled()
                    request.result = "cancelled"
                else:
                    await self.exchange(reader, writer, request)
            if stream == 0:
                await self.bulk_exchange(reader, writer)
        finally:
            if not await close(writer):
                self.streams_closed = False

    async def run(self) -> None:
        handlers: list[asyncio.Task[None]] = []

        def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            handlers.append(group.create_task(self.serve(reader, writer)))

        async with asyncio.timeout(WATCHDOG):
            server = await asyncio.start_server(accept, HOST, 0)
            try:
                server.sockets[0].setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCKET_BUFFER)
                port = server.sockets[0].getsockname()[1]
                async with asyncio.TaskGroup() as group:
                    group.create_task(self.client(port, 0))
                    group.create_task(self.client(port, 1))
            finally:
                server.close()
                async with asyncio.timeout(WATCHDOG):
                    await server.wait_closed()

        for request in self.requests:
            assert request.result and request.received == request.cut
            print(f"request={request.number} split={request.received} {request.result}")
        print(f"echoed={self.echoed} disconnected={self.disconnected} serving={server.is_serving()}")
        print(self.pressure)
        print(f"streams_closed={self.streams_closed}")
        errors = sum(1 for task in handlers if task.exception() is not None)
        print(f"handler_errors={errors}")


class EchoLoop(asyncio.EventLoop):
    """Account for the runner's own tasks too, including shutdown."""

    def __init__(self) -> None:
        super().__init__()
        self.tasks: list[asyncio.Task[object]] = []
        self.executor_calls = 0
        self.set_task_factory(self.track)

    def track[T](
        self, loop: asyncio.AbstractEventLoop, coro: Coroutine[object, object, T],
        *, context: Context | None = None, name: str | None = None,
    ) -> asyncio.Task[T]:
        task = asyncio.Task(coro, loop=loop, context=context, name=name)
        self.tasks.append(task)
        return task

    def run_in_executor(self, executor: object, func: object, *args: object) -> Never:
        self.executor_calls += 1
        raise RuntimeError("echo must run on the event loop")

    def report(self) -> None:
        finished = sum(1 for task in self.tasks if task.done())
        cancelled = sum(1 for task in self.tasks if task.cancelled())
        pending = len(asyncio.all_tasks(self))
        print(f"done={finished}/{len(self.tasks)} cancelled={cancelled} pending={pending}")
        ready = len(vars(self)["_ready"])
        scheduled = len(vars(self)["_scheduled"])
        print(f"closed={self.is_closed()} ready={ready} scheduled={scheduled} executor={self.executor_calls}")
        self.tasks.clear()


async def process(lines: list[str]) -> None:
    requests: list[Request] = []
    for number, line in enumerate(lines):
        offset, text = line.split(" ", 1)
        requests.append(Request(number, int(offset), text.encode("utf-8")))
    await Echo(requests).run()


def run(path: str) -> None:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    loop = EchoLoop()
    with asyncio.Runner(loop_factory=lambda: loop) as runner:
        runner.run(process(lines))
    loop.report()


def main(path: str) -> int:
    unraisable = 0

    def count_error(event: object) -> None:
        nonlocal unraisable
        unraisable += 1

    before = len(os.listdir("/proc/self/fd"))
    previous = sys.unraisablehook
    sys.unraisablehook = count_error
    try:
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            try:
                run(path)
            except TimeoutError:
                print("error: echo watchdog expired")
                return 1
            gc.collect()
    finally:
        sys.unraisablehook = previous
    delta = len(os.listdir("/proc/self/fd")) - before
    print(f"fd_delta={delta} unraisable={unraisable} warnings={len(seen)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
