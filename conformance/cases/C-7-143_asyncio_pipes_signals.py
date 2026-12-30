# clause: C-7-143
# spec: section 7 (Concurrency)
# status: P1
# source: Lib/asyncio/unix_events.py, streams.py, Modules/signalmodule.c, selectmodule.c
"""Unix pipe transports and delivery through the event loop's wakeup socket."""
import asyncio
import os
import signal
import socket


class Endpoint(asyncio.Protocol):
    def __init__(self) -> None:
        self.trace: list[str] = []
        self.received = asyncio.Event()
        self.closed = asyncio.Event()
        self.data = bytearray()

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.trace.append("made")

    def data_received(self, data: bytes) -> None:
        self.data.extend(data)
        self.received.set()

    def eof_received(self) -> bool:
        self.trace.append("eof")
        return False

    def connection_lost(self, exc: Exception | None) -> None:
        self.trace.append(type(exc).__name__)
        self.closed.set()

    def pause_writing(self) -> None:
        self.trace.append("pause")

    def resume_writing(self) -> None:
        self.trace.append("resume")


def flags(fd: int) -> None:
    try:
        print("flags", os.get_blocking(fd), os.get_inheritable(fd))
    except OSError as err:
        print("closed", type(err).__name__)


async def pair(sockets: bool) -> None:
    loop = asyncio.get_running_loop()
    if sockets:
        a, b = socket.socketpair()
        r, w = a.fileno(), b.fileno()
        reader, rx = await loop.connect_read_pipe(Endpoint, a)
        writer, tx = await loop.connect_write_pipe(Endpoint, b)
        print("socket", reader.get_extra_info("pipe") is a, writer.get_extra_info("pipe") is b)
    else:
        r, w = os.pipe()
        src, dst = os.fdopen(r, "rb", 0), os.fdopen(w, "wb", 0)
        reader, rx = await loop.connect_read_pipe(Endpoint, src)
        writer, tx = await loop.connect_write_pipe(Endpoint, dst)
        print("fifo", reader.get_extra_info("pipe") is src, writer.get_extra_info("pipe") is dst)
    flags(r)
    flags(w)
    print("open", reader.is_reading(), writer.can_write_eof(), writer.get_write_buffer_limits())
    target = 0
    for piece in (b"abc", b"de"):
        target += len(piece)
        reader.pause_reading()
        reader.pause_reading()
        writer.write(piece)
        await asyncio.sleep(0)
        print("paused", reader.is_reading(), rx.received.is_set())
        reader.resume_reading()
        reader.resume_reading()
        while len(rx.data) < target:
            await rx.received.wait()
            rx.received.clear()
        rx.trace.append(rx.data.decode())
    if not sockets:
        # Fill the kernel pipe first, so even the exact user-space remainder is known.
        reader.pause_reading()
        filled = 0
        for block in (b"x" * 4096, b"x"):
            while True:
                try:
                    filled += os.write(w, block)
                except BlockingIOError:
                    break
        writer.set_write_buffer_limits(high=8, low=2)
        writer.write(b"y" * 8)
        print("high", writer.get_write_buffer_limits(), writer.get_write_buffer_size(), tx.trace)
        writer.write(b"z" * 65536)
        print("over", writer.get_write_buffer_size() == 65544, tx.trace)
        reader.resume_reading()
    else:
        filled = 0
    writer.write_eof()
    writer.close()
    print("closing", writer.is_closing(), reader.is_reading())
    await tx.closed.wait()
    await rx.closed.wait()
    writer.close()
    reader.close()
    reader.close()
    print("lost", rx.trace, tx.trace, reader.is_reading(), writer.get_write_buffer_size())
    if not sockets:
        print("payload", rx.data == b"abcde" + b"x" * filled + b"y" * 8 + b"z" * 65536)
    flags(r)
    flags(w)


async def broken(abort: bool) -> None:
    r, w = os.pipe()
    writer, tx = await asyncio.get_running_loop().connect_write_pipe(Endpoint, os.fdopen(w, "wb", 0))
    if abort:
        writer.set_write_buffer_limits(high=0)
        while not writer.get_write_buffer_size():
            writer.write(b"." * 65536)
        writer.abort()
        os.close(r)
    else:
        os.close(r)
        writer.write(b"x")
    await tx.closed.wait()
    print("abort", abort, tx.trace, writer.get_write_buffer_size())


async def streams() -> None:
    loop = asyncio.get_running_loop()
    r, w = os.pipe()
    src = asyncio.StreamReader()
    dst = asyncio.StreamReader()
    await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(src), os.fdopen(r, "rb", 0))
    transport, protocol = await loop.connect_write_pipe(
        lambda: asyncio.StreamReaderProtocol(dst), os.fdopen(w, "wb", 0))
    out = asyncio.StreamWriter(transport, protocol, None, loop)
    out.write(b"one\ntwo")
    await out.drain()
    out.write_eof()
    await out.wait_closed()
    print("streams", (await src.readline()) == b"one\n", (await src.readexactly(3)).decode(),
          await src.read() == b"", src.at_eof(), out.is_closing())


async def signals() -> None:
    loop = asyncio.get_running_loop()
    gate = asyncio.Event()
    order: list[str] = []

    def record(label: str, end: bool) -> None:
        order.append(label)
        print("callback", label, asyncio.current_task() is None)
        if end:
            gate.set()

    def send() -> None:
        signal.raise_signal(signal.SIGUSR2)
        os.kill(os.getpid(), signal.SIGUSR1)
        signal.raise_signal(signal.SIGUSR2)
        signal.raise_signal(signal.SIGINT)
        order.append("sent")

    loop.add_signal_handler(signal.SIGUSR1, record, "old", True)
    signal.raise_signal(signal.SIGUSR1)
    await gate.wait()
    gate.clear()
    loop.add_signal_handler(signal.SIGUSR1, record, "new", False)
    loop.add_signal_handler(signal.SIGUSR2, record, "two", False)
    print("runner", signal.getsignal(signal.SIGINT) is signal.default_int_handler)
    loop.add_signal_handler(signal.SIGINT, record, "int", True)
    loop.call_soon(send)
    loop.call_soon(order.append, "marker")
    await gate.wait()
    print("order", order)
    for sig in (signal.SIGUSR1, signal.SIGINT):
        print("remove", loop.remove_signal_handler(sig), loop.remove_signal_handler(sig),
              signal.getsignal(sig) == signal.SIG_DFL, signal.getsignal(sig) is signal.default_int_handler)
    def fails() -> None:
        raise LookupError

    def report(owner: asyncio.AbstractEventLoop, context: dict[str, object]) -> None:
        print("failure", owner is loop, sorted(context), type(context["exception"]).__name__)
        gate.set()

    gate.clear()
    loop.set_exception_handler(report)
    loop.add_signal_handler(signal.SIGCHLD, fails)
    signal.raise_signal(signal.SIGCHLD)
    await gate.wait()
    loop.set_exception_handler(None)
    for invalid in (signal.SIGKILL, -1):
        try:
            loop.add_signal_handler(invalid, gate.set)
        except Exception as err:
            print("invalid", type(err).__name__)
    try:
        loop.add_signal_handler(signal.SIGTERM, signals)
    except TypeError as err:
        print("async", type(err).__name__)


def wakeup() -> None:
    r, w = os.pipe()
    os.set_blocking(r, False)
    os.set_blocking(w, False)
    sent = (signal.SIGTERM, signal.SIGUSR1, signal.SIGTERM)
    seen: list[int] = []

    def note(number: int, frame: object) -> None:
        seen.append(number)

    print("install", signal.set_wakeup_fd(w, warn_on_full_buffer=False) == -1)
    for sig in sent:
        signal.signal(sig, note)
        signal.raise_signal(sig)
    print("bytes", os.read(r, 16) == bytes(sent), seen == list(sent), signal.set_wakeup_fd(-1) == w)
    os.close(r)
    os.close(w)


async def main() -> None:
    await pair(False)
    await pair(True)
    await broken(False)
    await broken(True)
    await streams()
    await signals()


signal.signal(signal.SIGINT, signal.default_int_handler)
signal.pthread_sigmask(signal.SIG_UNBLOCK, [
    signal.SIGINT, signal.SIGUSR1, signal.SIGUSR2, signal.SIGTERM, signal.SIGCHLD,
])
asyncio.run(main(), debug=False)
print("shutdown", signal.getsignal(signal.SIGUSR2) == signal.SIG_DFL,
      signal.getsignal(signal.SIGINT) is signal.default_int_handler, signal.set_wakeup_fd(-1) == -1)
wakeup()
