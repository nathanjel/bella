# clause: C-7-121
# spec: section 7 (network)
# status: P1
# source: Modules/socketmodule.c (init_sockobject, socket_socketpair, sock_finalize), Lib/socket.py
"""Ownership of a stream pair, descriptor flags and the timeout kept per object."""
import errno
import os
import socket
import warnings
import weakref


def state(s: socket.socket) -> None:
    print(s.family.name, s.type.name, s.proto, s.gettimeout(), s.getblocking(),
          os.get_blocking(s.fileno()), os.get_inheritable(s.fileno()))


print(socket.error is OSError, socket.timeout is TimeoutError, socket.has_ipv6,
      issubclass(socket.herror, OSError), issubclass(socket.gaierror, OSError))
a, b = socket.socketpair()
with a, b:
    state(a)
    for timeout in (None, 0.0, 0.125, 1e-12):
        a.settimeout(timeout)
        state(a)
    for bad in (-1.0, float("nan"), 1e30):
        try:
            a.settimeout(bad)
        except (ValueError, OverflowError) as e:
            print(type(e).__name__)
    a.setblocking(True)
    with a.dup() as other, socket.fromfd(b.fileno(), b.family, b.type) as copy:
        print(other.fileno() != a.fileno(), copy.fileno() != b.fileno())
        state(other)
        state(copy)
    fd = b.detach()
    print(b.fileno() < 0, not os.get_inheritable(fd))
    socket.close(fd)
    try:
        socket.close(fd)
    except OSError as err:
        assert err.errno is not None
        print(errno.errorcode[err.errno])
a.close()
print(a.fileno() < 0, "[closed]" in repr(a))
socket.setdefaulttimeout(0.25)
c, d = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
socket.setdefaulttimeout(None)
with c, d:
    print(socket.getdefaulttimeout(), c is not d)
    state(c)
with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always", ResourceWarning)
    lost = socket.socket(socket.AF_UNIX)
    ref = weakref.ref(lost)
    del lost
    print(len(seen), seen[0].category.__name__, ref() is seen[0].source)
print(ref() is None)
