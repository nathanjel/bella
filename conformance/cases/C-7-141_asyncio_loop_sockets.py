# clause: C-7-141
# spec: section 7 (Concurrency)
# status: P1
# source: Lib/asyncio/selector_events.py, unix_events.py, base_events.py
"""One-thread socket operations, readiness, cancellation and native file transfer."""
import asyncio
import os
import socket
import tempfile
import zlib


async def receive(s: socket.socket, size: int) -> bytes:
    loop = asyncio.get_running_loop()
    data = bytearray()
    while len(data) < size:
        part = await loop.sock_recv(s, size - len(data))
        assert part
        data.extend(part)
    return bytes(data)


def large(s: socket.socket, pattern: bytes) -> bytearray:
    # Size the transfer from the actual queue limit, including any rounding.
    s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
    capacity = s.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF)
    return bytearray(pattern * (max(327680, 4 * capacity) // len(pattern) + 1))


def events(s: socket.socket) -> int:
    loop = asyncio.get_running_loop()
    key = loop._selector.get_map().get(s.fileno())  # type: ignore[attr-defined]
    return 0 if key is None else int(key.events)


def removed(s: socket.socket) -> None:
    loop = asyncio.get_running_loop()
    print("after", events(s), loop.remove_reader(s), loop.remove_writer(s.fileno()))


async def stream(a: socket.socket, b: socket.socket) -> None:
    loop = asyncio.get_running_loop()
    await loop.sock_sendall(a, b"")
    print("empty", await loop.sock_recv(b, 0))
    task = asyncio.create_task(loop.sock_recv(b, 8))
    await asyncio.sleep(0)
    print("cancel", events(b), task.cancel())
    try:
        await task
    except asyncio.CancelledError as exc:
        print(type(exc).__name__)
    removed(b)
    hello = asyncio.create_task(loop.sock_sendall(a, b"hello"))
    buf = bytearray(b"........")
    loop.call_soon(lambda: print("slice", events(b)))
    n = await loop.sock_recv_into(b, memoryview(buf)[1:6])
    while n < 5:
        more = await loop.sock_recv_into(b, memoryview(buf)[1 + n:6])
        assert more
        n += more
    await hello
    print(n, bytes(buf))
    removed(b)
    data = bytearray(b"sent")
    await loop.sock_sendall(a, data)
    data[0] = 88
    print("copy", await receive(b, 4))
    packet = large(a, bytes(range(251)))
    sender = asyncio.create_task(loop.sock_sendall(a, memoryview(packet)))
    await asyncio.sleep(0)
    print("writer", events(a), sender.done())
    packet[-1] = 90
    await drain(b, packet)
    await sender
    removed(a)
    a.close()
    print("eof", await loop.sock_recv(b, 4))
    try:
        await loop.sock_sendall(b, b"x")
    except OSError as exc:
        print(type(exc).__name__)


async def drain(s: socket.socket, expected: bytearray) -> None:
    loop = asyncio.get_running_loop()
    data = bytearray()
    while len(data) < len(expected):
        piece = await loop.sock_recv(s, 3072)
        assert piece
        data.extend(piece)
        await asyncio.sleep(0)
    print("received", len(data) == len(expected), zlib.crc32(data) == zlib.crc32(expected), data == expected)


async def files(a: socket.socket, b: socket.socket, path: str) -> None:
    loop = asyncio.get_running_loop()
    payload = large(a, b"abcdefghij")
    with open(path, "wb") as out:
        out.write(payload)
    with open(path, "rb") as f:
        for offset, count in [(2, 4), (len(payload) - 5, 12), (len(payload), 1)]:
            f.seek(1)
            sent = await loop.sock_sendfile(a, f, offset, count, fallback=False)
            print("native", sent, f.tell() == offset + sent, await receive(b, sent))
            removed(a)
        f.seek(1)
        task = asyncio.create_task(loop.sock_sendfile(a, f, 3, fallback=False))
        await asyncio.sleep(0)
        print("partial", events(a), task.cancel())
        try:
            await task
        except asyncio.CancelledError:
            print("cancelled", f.tell())
        removed(a)
        # No writer remains. Drain even a fragmented prefix before restarting.
        prefix = bytearray()
        while True:
            try:
                part = b.recv(len(payload))
            except BlockingIOError:
                break
            assert part
            prefix.extend(part)
        print(0 < len(prefix) < len(payload) - 3, prefix == payload[3:3 + len(prefix)])
        task = asyncio.create_task(loop.sock_sendfile(a, f, fallback=False))
        await asyncio.sleep(0)
        print("restart", events(a))
        await drain(b, payload)
        print("sent", await task == len(payload), f.tell() == len(payload))
        removed(a)


async def connect_accept() -> None:
    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_UNIX) as listener, socket.socket(socket.AF_UNIX) as client:
        listener.bind("")
        listener.setblocking(False)
        client.setblocking(False)
        listener.listen()
        accept = asyncio.create_task(loop.sock_accept(listener))
        await asyncio.sleep(0)
        print("accept", events(listener))
        connect = asyncio.create_task(loop.sock_connect(client, listener.getsockname()))
        await asyncio.sleep(0)
        print("connect", events(client) == (0 if connect.done() else 2))
        await connect
        peer, addr = await accept
        with peer:
            print("stream", addr == client.getsockname(), peer.getblocking(),
                  client.getpeername() == listener.getsockname())
            removed(listener)
            removed(client)
            await loop.sock_sendall(client, b"!")
            print(await loop.sock_recv(peer, 1))
    with socket.socket(socket.AF_UNIX) as bound, socket.socket(socket.AF_UNIX) as client:
        bound.bind("")
        client.setblocking(False)
        try:
            await loop.sock_connect(client, bound.getsockname())
        except OSError as exc:
            print("refused", type(exc).__name__)
        removed(client)


async def datagrams(a: socket.socket, b: socket.socket) -> None:
    loop = asyncio.get_running_loop()
    a.setblocking(False)
    b.setblocking(False)
    print("sent", await loop.sock_sendto(a, b"hello", b.getsockname()))
    msg, addr = await loop.sock_recvfrom(b, 3)
    print(msg, addr == a.getsockname())
    buf = bytearray(5)
    read = asyncio.create_task(loop.sock_recvfrom_into(a, buf, 4))
    await asyncio.sleep(0)
    print("reply", events(a), await loop.sock_sendto(b, b"reply", addr))
    n, addr = await read
    print(n, bytes(buf), addr == b.getsockname())
    removed(a)


async def callbacks(a: socket.socket, b: socket.socket) -> None:
    loop = asyncio.get_running_loop()
    fd = a.fileno()
    done = asyncio.Event()

    def ready(write: bool) -> None:
        print("ready", write, events(a), loop.remove_writer(a) if write else loop.remove_reader(fd))
        if write:
            done.set()

    loop.add_reader(a, print, "old")
    loop.add_reader(fd, ready, False)
    loop.add_writer(fd, print, "old")
    loop.add_writer(a, ready, True)
    await loop.sock_sendall(b, b"x")
    await done.wait()
    removed(a)
    loop.add_reader(fd, print, "stale")
    c, d = socket.socketpair()
    with c, d:
        # Replace the registered file atomically. Remove the stale key before
        # readiness, since poll and epoll track different objects across dup2.
        os.dup2(c.fileno(), fd, inheritable=False)
        a.setblocking(False)
        await loop.sock_sendall(d, b"y")
        print("reuse", a.fileno() == fd, events(a), loop.remove_reader(a), await loop.sock_recv(a, 1))


async def main() -> None:
    # Linux autobind avoids port allocation and filesystem pathname limits.
    # The TCP and UDP counterparts run in the loopback tests.
    await connect_accept()
    folder = tempfile.mkdtemp()
    try:
        a, b = socket.socketpair(type=socket.SOCK_DGRAM)
        with a, b:
            a.bind("")
            b.bind("")
            await datagrams(a, b)
        for action in ("stream", "files", "callbacks"):
            a, b = socket.socketpair()
            with a, b:
                a.setblocking(False)
                b.setblocking(False)
                if action == "stream":
                    await stream(a, b)
                elif action == "files":
                    await files(a, b, folder + "/data")
                else:
                    await callbacks(a, b)
    finally:
        for name in os.listdir(folder):
            os.unlink(folder + "/" + name)
        os.rmdir(folder)


asyncio.run(main(), debug=False)
