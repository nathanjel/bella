# clause: C-7-120
# spec: section 7 (concurrency, process and signals)
# status: P1
# source: Modules/selectmodule.c (pyEpoll_Object, pyepoll_internal_ctl, select_epoll_poll_impl), Lib/selectors.py
"""Linux epoll, shared registrations through fromfd, and the library's selector classes."""
import errno
import os
import select
import selectors
import signal
import types
import weakref
from collections.abc import Callable


def error(call: Callable[[], object]) -> str:
    try:
        call()
    except OSError as e:
        return type(e).__name__ if e.errno is None else type(e).__name__ + " " + errno.errorcode[e.errno]
    except Exception as e:
        return type(e).__name__
    return "returned"


r, w = os.pipe()
print("constructor", error(lambda: select.epoll(0)), error(lambda: select.epoll(-2)),
      error(lambda: select.epoll(flags=1)), error(lambda: select.epoll(2**32)))
with select.epoll(sizehint=1, flags=select.EPOLL_CLOEXEC) as ep:
    print("open", ep.closed, os.get_inheritable(ep.fileno()), ep.__enter__() is ep)
    print("type", sorted(vars(type(ep))), error(lambda: weakref.ref(ep)))
    print("invalid", error(lambda: ep.poll(maxevents=0)), error(lambda: ep.poll(2**32)),
          error(lambda: ep.register(-1)), error(lambda: ep.unregister(w)))
    ep.register(fd=r)
    print("initial", ep.poll(0.0001), error(lambda: ep.register(r)))
    with select.epoll.fromfd(os.dup(ep.fileno())) as other:
        other.modify(fd=r, eventmask=select.EPOLLIN | select.EPOLLONESHOT)
        os.write(w, b"a")
        print("once", ep.poll(timeout=None, maxevents=1) == [(r, select.EPOLLIN)], other.poll(0))
    ep.modify(r, select.EPOLLIN)
    print("again", other.closed, ep.poll(-1) == [(r, select.EPOLLIN)], os.read(r, 1))
    ep.unregister(r)
    print("absent", ep.poll(0), error(lambda: ep.modify(r, select.EPOLLIN)))
print("closed", ep.closed, error(ep.fileno), error(lambda: ep.poll(0)), error(lambda: ep.register(r)),
      error(lambda: ep.modify(r, 0)), error(lambda: ep.unregister(r)), error(ep.__enter__))
ep.close()
print("still", ep.closed)


armed = False


def wake(signum: int, frame: types.FrameType | None) -> None:
    global armed
    if not armed:
        return
    armed = False
    signal.setitimer(signal.ITIMER_REAL, 0)
    os.write(w, b"x")


def exercise(selector: selectors.BaseSelector) -> None:
    global armed
    read, write = selectors.EVENT_READ, selectors.EVENT_WRITE
    with selector:
        print(type(selector).__name__, selector.select(0))
        key = selector.register(r, read, "read")
        mapping = selector.get_map()
        assert mapping is not None
        print("key", key.fileobj == r, key.fd == r, key.events == read, key.data, mapping[r] is key)
        print("duplicate", error(lambda: selector.register(r, read)), selector.select(0.001))
        out = selector.register(w, write, "write")
        print("writer", len(mapping), selector.select(None) == [(out, write)])
        print("removed", selector.unregister(w) is out, len(mapping))
        updated = selector.modify(r, read | write, "both")
        print("modified", selector.get_key(r) is updated, mapping[r].events == read | write, updated.data)
        latest = selector.modify(r, read | write, "latest")
        try:
            signal.setitimer(signal.ITIMER_REAL, 0.02, 0.02)
            armed = True
            ready = selector.select(10)
        finally:
            armed = False
            signal.setitimer(signal.ITIMER_REAL, 0)
        print("signal", ready == [(latest, read)], os.read(r, 1) if ready else b"")
        selector.unregister(r)
        print("absent", error(lambda: selector.get_key(r)), error(lambda: selector.unregister(r)),
              error(lambda: selector.modify(r, read)), len(mapping))
    print("closed", selector.get_map() is None, error(lambda: selector.get_key(r)))


default: object = selectors.DefaultSelector
print("default", default is selectors.EpollSelector)
signal.signal(signal.SIGALRM, wake)
exercise(selectors.SelectSelector())
exercise(selectors.PollSelector())
exercise(selectors.EpollSelector())
signal.signal(signal.SIGALRM, signal.SIG_DFL)
os.close(r)
os.close(w)
