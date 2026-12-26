# clause: C-7-119
# spec: section 7 (concurrency, process and signals)
# status: P1
# source: Modules/selectmodule.c (pollObject, update_ufd_array, select_poll_poll_impl), Modules/clinic/selectmodule.c.h
"""poll holds integer registrations, in insertion order, and a snapshot during each wait."""
import errno
import gc
import os
import select
import signal
import types
import weakref
from collections.abc import Callable


class End:
    def __init__(self, fd: int) -> None:
        self.fd = fd

    def fileno(self) -> int:
        return self.fd


def error(call: Callable[[], object]) -> str:
    try:
        call()
    except OSError as e:
        assert e.errno is not None
        return type(e).__name__ + " " + errno.errorcode[e.errno]
    except Exception as e:
        return type(e).__name__
    return "returned"


r, w = os.pipe()
p = select.poll()
cls = type(p)
print("type", cls.__module__, cls.__name__, sorted(vars(cls)), gc.is_finalized(p))
print("limits", error(cls), error(lambda: type("Child", (cls,), {})), error(lambda: weakref.ref(p)))
print("absent", error(lambda: p.unregister(r)), error(lambda: p.modify(r, select.POLLIN)))
print("invalid", error(lambda: p.register(-1)), error(lambda: p.register(r, -1)), error(lambda: p.register(r, 65536)))
print("empty", p.poll(0), p.poll(0.01))
end = End(r)
ref = weakref.ref(end)
p.register(end)
del end
print("released", ref() is None)
p.register(w, select.POLLOUT)
os.write(w, b".")
for timeout in (None, 0, 0.1, -0.5, 2**32):
    print("order", p.poll(timeout) == [(r, select.POLLIN), (w, select.POLLOUT)])
p.register(r, select.POLLPRI)
print("replace", p.poll(0) == [(w, select.POLLOUT)])
p.modify(r, select.POLLIN)
print("modify", p.poll(0) == [(r, select.POLLIN), (w, select.POLLOUT)])
p.unregister(r)
p.register(r)
print("again", p.poll(0) == [(w, select.POLLOUT), (r, select.POLLIN)])
p.unregister(w)
print("read", os.read(r, 1))


armed = False


def reenter(signum: int, frame: types.FrameType | None) -> None:
    global armed
    if not armed:
        return
    armed = False
    nested = error(lambda: p.poll(0))
    if nested == "returned":
        # No active snapshot. The outer poll may already have timed out.
        armed = True
        return
    signal.setitimer(signal.ITIMER_REAL, 0)
    print("nested", nested)
    p.unregister(r)
    os.write(w, b"x")


signal.signal(signal.SIGALRM, reenter)
try:
    signal.setitimer(signal.ITIMER_REAL, 0.02, 0.02)
    armed = True
    snapshot = p.poll(10000)
finally:
    armed = False
    signal.setitimer(signal.ITIMER_REAL, 0)
print("snapshot", snapshot == [(r, select.POLLIN)], p.poll(0), os.read(r, 1) if snapshot else b"")
signal.signal(signal.SIGALRM, signal.SIG_DFL)
p.register(r, 0)
os.close(w)
print("hangup", p.poll() == [(r, select.POLLHUP)])
os.close(r)
print("closed", p.poll() == [(r, select.POLLNVAL)])
p.unregister(r)
