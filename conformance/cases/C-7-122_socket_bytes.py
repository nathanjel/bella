# clause: C-7-122
# spec: section 7 (network, process and signals)
# status: P1
# source: Modules/socketmodule.c (sock_call_ex, sock_recv_guts, sock_recv_into), Lib/socket.py (SocketIO)
"""Stream reads, buffer lifetimes, timeouts and the last owner of a descriptor."""
import errno
import os
import signal
import socket
import types


def rejected(call: object, *args: object) -> None:
    try:
        if callable(call):
            call(*args)
    except OSError as e:
        print(type(e).__name__, errno.errorcode[e.errno] if e.errno is not None else "timeout")
    except Exception as e:
        print(type(e).__name__)


a, b = socket.socketpair()
data = bytearray(b"....")


armed = False


def deliver(signum: int, frame: types.FrameType | None) -> None:
    global armed
    if not armed:
        return
    armed = False
    try:
        data.extend(b"x")
    except BufferError:
        signal.setitimer(signal.ITIMER_REAL, 0)
        print("held")
    else:
        # recv_into has not yet taken the buffer.
        data.pop()
        armed = True
        return
    os.write(b.fileno(), b"!")


def interrupt(signum: int, frame: types.FrameType | None) -> None:
    global armed
    if not armed:
        return
    armed = False
    signal.setitimer(signal.ITIMER_REAL, 0)
    raise LookupError


with a, b:
    print("empty", a.recv(0), a.recv_into(bytearray()))
    rejected(a.send, "text")
    rejected(a.sendall, memoryview(b"abcd")[::2])
    rejected(a.shutdown, None)
    rejected(a.recv, -1)
    rejected(a.recv_into, b"immutable")
    rejected(a.recv_into, data, -1)
    rejected(a.recv_into, data, 5)
    rejected(a.recv, 1, socket.MSG_DONTWAIT)
    a.setblocking(False)
    rejected(a.recv_into, data)
    a.setblocking(True)
    print("written", os.write(b.fileno(), b"abcd"))
    print("peek", a.recv(2, socket.MSG_PEEK))
    print("into", a.recv_into(memoryview(data)[1:3], 0, socket.MSG_WAITALL), bytes(data))
    print("rest", a.recv(2, socket.MSG_WAITALL))
    a.settimeout(0.01)
    rejected(a.recv, 1)
    a.settimeout(10)
    signal.signal(signal.SIGALRM, deliver)
    try:
        signal.setitimer(signal.ITIMER_REAL, 0.02, 0.02)
        armed = True
        received = a.recv_into(data, 1)
    finally:
        armed = False
        signal.setitimer(signal.ITIMER_REAL, 0)
    print("resume", received, bytes(data))
    signal.signal(signal.SIGALRM, interrupt)
    try:
        signal.setitimer(signal.ITIMER_REAL, 0.02, 0.02)
        armed = True
        a.recv(1)
    except Exception as e:
        print(type(e).__name__)
    finally:
        armed = False
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, signal.SIG_DFL)
    data.extend(b"x")
    print("released", bytes(data))
    with a.makefile("rb") as stream:
        a.close()
        print("held open", a.fileno() >= 0)
        os.write(b.fileno(), b"line\n")
        b.close()
        print(stream.readline(), stream.read())
    print("closed", a.fileno() < 0)
    rejected(a.recv, 1)
    print(a.recv(0))
