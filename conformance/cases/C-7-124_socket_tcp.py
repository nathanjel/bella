# clause: C-7-124
# spec: section 7 (network)
# status: P1
# source: Modules/socketmodule.c (internal_connect, sock_listen, sock_accept, sock_setsockopt, sock_getsockopt, byte order)
"""A TCP exchange on loopback, with both ends on one thread."""
import errno
import socket
import sys


def shape(address: tuple[str, int]) -> None:
    print(len(address), address[0] == "127.0.0.1", 0 < address[1] <= 65535)


short = socket.htons(0x1234)
long_word = socket.htonl(0x12345678)
print(socket.ntohs(short), socket.ntohl(long_word))
print(short == (0x3412 if sys.byteorder == "little" else 0x1234))
print(long_word == (0x78563412 if sys.byteorder == "little" else 0x12345678))

level = socket.SOL_SOCKET
with socket.socket() as listener, socket.socket() as client:
    listener.setsockopt(level, socket.SO_REUSEADDR, 1)
    print(bool(listener.getsockopt(level, socket.SO_REUSEADDR)))
    listener.bind(("127.0.0.1", 0))
    target = listener.getsockname()
    listener.listen()
    print(listener.getsockopt(level, socket.SO_TYPE) == socket.SOCK_STREAM,
          bool(listener.getsockopt(level, socket.SO_ACCEPTCONN)))
    client.connect(target)
    peer, remote = listener.accept()
    with peer:
        local = client.getsockname()
        shape(local)
        shape(client.getpeername())
        shape(peer.getsockname())
        shape(peer.getpeername())
        print(local == remote == peer.getpeername(), client.getpeername() == target == peer.getsockname())
        client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        print(bool(client.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY)), client.getsockopt(level, socket.SO_ERROR))
        client.sendall(b"hello")
        client.shutdown(socket.SHUT_WR)
        print(peer.recv(5, socket.MSG_WAITALL), peer.recv(1))
        peer.sendall(b"bye")
        peer.shutdown(socket.SHUT_WR)
        print(client.recv(3, socket.MSG_WAITALL), client.recv(1))
    listener.setblocking(False)
    try:
        listener.accept()
    except BlockingIOError as exc:
        print(type(exc).__name__, exc.errno == errno.EAGAIN)

with socket.socket() as bound, socket.socket() as caller:
    bound.bind(("127.0.0.1", 0))
    print(errno.errorcode[caller.connect_ex(bound.getsockname())])
