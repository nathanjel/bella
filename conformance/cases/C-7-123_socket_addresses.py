# clause: C-7-123
# spec: section 7 (network)
# status: P1
# source: Modules/socketmodule.c (setipaddr, getsockaddrarg, makesockaddr, socket_getaddrinfo, socket_getnameinfo)
"""Numeric Internet addresses and a kernel-assigned loopback port."""
import socket


def rejected(call: object, *args: object) -> None:
    try:
        if callable(call):
            call(*args)
    except OSError as e:
        print(type(e).__name__, e.errno)
    except Exception as e:
        print(type(e).__name__)


for text in ("127.1", "0x7f000001", "255.255.255.255"):
    packed = socket.inet_aton(text)
    print(packed.hex(), socket.inet_ntoa(packed))
for af, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1"), (socket.AF_INET6, "::ffff:127.0.0.1")):
    packed = socket.inet_pton(af, host)
    print(packed.hex(), socket.inet_ntop(af, packed))
    for family, kind, proto, canonical, address in socket.getaddrinfo(
        host.encode("ascii"), "65535", af, socket.SOCK_DGRAM, socket.IPPROTO_UDP, socket.AI_NUMERICHOST | socket.AI_NUMERICSERV
    ):
        print(int(family), int(kind), proto, canonical, address)
        print(socket.getnameinfo(address, socket.NI_NUMERICHOST | socket.NI_NUMERICSERV))

rejected(socket.inet_aton, "not an address")
rejected(socket.inet_ntoa, b"")
rejected(socket.inet_pton, socket.AF_INET, "127.1")
rejected(socket.inet_pton, -1, "::1")
rejected(socket.inet_ntop, socket.AF_INET6, bytes(4))
rejected(socket.getaddrinfo, b"::1", "80", socket.AF_INET, 0, 0, socket.AI_NUMERICHOST | socket.AI_NUMERICSERV)
rejected(socket.getnameinfo, ("::1", 0, 1 << 20), socket.NI_NUMERICHOST | socket.NI_NUMERICSERV)
rejected(socket.getnameinfo, ("127.0.0.1", 0, 0), socket.NI_NUMERICHOST | socket.NI_NUMERICSERV)
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as endpoint:
    rejected(endpoint.bind, ("127.0.0.1",))
    rejected(endpoint.bind, ("127.0.0.1", 65536))
    endpoint.bind(("127.0.0.1", 0))
    local = endpoint.getsockname()
    print(len(local), local[0] == "127.0.0.1", 0 < local[1] <= 65535)
    rejected(endpoint.getpeername)
rejected(endpoint.getsockname)
