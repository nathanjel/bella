# clause: C-7-125
# spec: section 7 (network)
# status: P1
# source: Modules/socketmodule.c (getsockaddrarg, makesockaddr, sock_sendto, sock_recvfrom, sock_recvfrom_into)
"""Unix names and one-thread exchanges over Unix streams, Unix datagrams and UDP."""
import errno
import os
import socket
import tempfile


def failure(exc: OSError) -> None:
    print(type(exc).__name__, errno.errorcode[exc.errno] if exc.errno is not None else None)


def unix() -> None:
    with socket.socket(socket.AF_UNIX) as server, socket.socket(socket.AF_UNIX) as client:
        server.bind("server")
        server.listen()
        client.connect(b"server")
        peer, remote = server.accept()
        with peer:
            local, target = client.getsockname(), client.getpeername()
            accepted, source = peer.getsockname(), peer.getpeername()
            print(type(local).__name__, type(target).__name__, type(accepted).__name__, type(source).__name__)
            print(local == remote == source == "", accepted == target == server.getsockname() == "server")
            client.sendall(b"hello")
            print(peer.recv(5, socket.MSG_WAITALL))
            peer.sendall(b"reply")
            print(client.recv(5, socket.MSG_WAITALL))

    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as left, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as right:
        left.bind(b"left")
        right.bind("right")
        print(left.sendto(b"abcdefgh", right.getsockname()))
        data, sender = right.recvfrom(4)
        print(data, type(sender).__name__, sender == left.getsockname() == "left")
        print(right.sendto(b"xyz", 0, sender))
        buf = bytearray(5)
        count, origin = left.recvfrom_into(buf)
        print(count, bytes(buf), origin == "right")

    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as bound, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as bare:
        bound.bind("")
        name = bound.getsockname()
        print(type(name).__name__, name.startswith(b"\0"), len(name) > 1)
        bare.sendto(b"", name)
        print(bound.recvfrom(1))
        for path in ("server", "missing/entry", "x" * 108):
            try:
                bare.bind(path)
            except OSError as exc:
                failure(exc)


def main() -> None:
    here = os.getcwd()
    folder = tempfile.mkdtemp()
    os.chdir(folder)
    try:
        unix()
    finally:
        os.chdir(here)
        for path in os.listdir(folder):
            os.unlink(os.path.join(folder, path))
        os.rmdir(folder)

    with socket.socket(type=socket.SOCK_DGRAM) as a, socket.socket(type=socket.SOCK_DGRAM) as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        print(a.sendto(b"ping", b.getsockname()))
        data, sender = b.recvfrom(8)
        print(data, sender == a.getsockname(), sender[0] == "127.0.0.1")
        b.connect(sender)
        print(b.send(b"pong"))
        data, sender = a.recvfrom(8)
        print(data, sender == b.getsockname())


main()
