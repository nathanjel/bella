# clause: C-7-126
# spec: section 7 (network)
# status: P1
# source: Modules/socketmodule.c (sock_sendmsg_iovec, sock_sendmsg_impl, socket_CMSG_LEN, socket_CMSG_SPACE)
"""Gather writes on Unix and IPv4 streams."""
import errno
import socket


def exchange(writer: socket.socket, reader: socket.socket) -> None:
    part = bytearray(b"cd")
    view = memoryview(b"_ef_")[1:3]
    count = writer.sendmsg([b"ab", b"", part, view])
    print(count, reader.recv(6, socket.MSG_WAITALL))
    part.append(33)
    view.release()
    print(writer.sendmsg([], []))
    print(writer.sendmsg((p for p in (part, b"g")), (), 0))
    print(reader.recv(4, socket.MSG_WAITALL))
    try:
        writer.sendmsg([memoryview(part)[::2]])
    except BufferError as exc:
        print(type(exc).__name__)
    try:
        writer.sendmsg([part], [], 2**40)
    except OverflowError as overflow:
        print(type(overflow).__name__)
    writer.close()
    try:
        writer.sendmsg([b"x"])
    except OSError as error:
        print(type(error).__name__, errno.errorcode[error.errno] if error.errno is not None else None)


def main() -> None:
    left, right = socket.socketpair()
    with left, right:
        exchange(left, right)
    with socket.socket() as listener, socket.socket() as client:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        client.connect(listener.getsockname())
        peer, _ = listener.accept()
        with peer:
            exchange(client, peer)
    for length in (0, 1, 8, 31):
        size = socket.CMSG_LEN(length)
        print(size == socket.CMSG_LEN(0) + length, size <= socket.CMSG_SPACE(length))
    for fn in (socket.CMSG_LEN, socket.CMSG_SPACE):
        try:
            fn(-1)
        except OverflowError as exc:
            print(type(exc).__name__)


main()
