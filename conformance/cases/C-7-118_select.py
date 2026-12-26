# clause: C-7-118
# spec: section 7 (concurrency, process and signals)
# status: P1
# source: Modules/selectmodule.c (seq2set, set2list, select_select_impl), Objects/fileobject.c, Python/pytime.c
"""Readiness preserves objects, order and repetitions. Interrupt two waits, one to retry and one to raise."""
import errno
import os
import select
import signal
import types


class End:
    def __init__(self, fd: int) -> None:
        self.fd = fd

    def fileno(self) -> int:
        return self.fd


class Broken:
    def fileno(self) -> int:
        raise LookupError


class Text:
    def fileno(self) -> str:
        return "fd"


def rejected(*args: object) -> None:
    call: object = select.select
    try:
        if callable(call):
            call(*args)
    except OSError as e:
        assert e.errno is not None
        print(type(e).__name__, errno.errorcode[e.errno])
    except Exception as e:
        print(type(e).__name__)


r, w = os.pipe()
s, t = os.pipe()
a, b = End(r), End(s)
print("module", select.error is OSError, select.PIPE_BUF == os.fpathconf(w, "PC_PIPE_BUF"), dir(select))
print("empty", select.select([], [], [], 0.0001))
reads, writes, exceptional = select.select([a, b], [t, w, t], [r, w], 0)
print("initial", reads == [], writes == [t, w, t], exceptional)
os.write(w, b"a")
print("one", select.select([b, a, a], [], [], None)[0] == [a, a])
os.write(t, b"b")
print("both", select.select((b, a, b), [], [r])[0] == [b, a, b])
print("drain", os.read(r, 1), os.read(s, 1))
rejected()
rejected(None, [], [], 0)
for bad in (Broken(), Text(), End(-1), object(), 2**40, 1024):
    rejected([bad], [], [], 0)
for timeout in (-1, -1e-12, "0", float("nan"), float("inf")):
    rejected([], [], [], timeout)


armed = False


def deliver(signum: int, frame: types.FrameType | None) -> None:
    global armed
    if not armed:
        return
    armed = False
    signal.setitimer(signal.ITIMER_REAL, 0)
    os.write(w, b"x")


def interrupt(signum: int, frame: types.FrameType | None) -> None:
    global armed
    if not armed:
        return
    armed = False
    signal.setitimer(signal.ITIMER_REAL, 0)
    raise InterruptedError("handler")


signal.signal(signal.SIGALRM, deliver)
try:
    signal.setitimer(signal.ITIMER_REAL, 0.02, 0.02)
    armed = True
    ready = select.select([r], [], [], 10.0)[0]
finally:
    armed = False
    signal.setitimer(signal.ITIMER_REAL, 0)
print("retry", ready == [r], os.read(r, 1) if ready else b"")
signal.signal(signal.SIGALRM, interrupt)
try:
    signal.setitimer(signal.ITIMER_REAL, 0.02, 0.02)
    armed = True
    select.select([r], [], [], 10.0)
except InterruptedError:
    print("raised")
finally:
    armed = False
    signal.setitimer(signal.ITIMER_REAL, 0)
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
for fd in (r, w, s, t):
    os.close(fd)
rejected([r], [], [], 0)
