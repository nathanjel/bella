# clause: C-7-146
# spec: section 7 (Concurrency)
# status: P2+
# source: Library Reference, threading (Thread.start, primitive lock release and acquire, Thread.join)
"""The child publishes its reply by releasing the parent's lock, then finishes after go."""
import threading


def run() -> None:
    try:
        assert box[0] == ("parent", 7)
        assert box[1] is nested and nested == [3, 5]
        box.append(("reply", sum(nested)))
    finally:
        gate.release()
    go.wait()
    box.append(("end", 11))


gate: threading.Lock = threading.Lock()
gate.acquire()
go: threading.Event = threading.Event()
nested: list[int] = [3, 5]
box: list[tuple[str, int] | list[int]] = [("parent", 7), nested]
child: threading.Thread = threading.Thread(target=run)
child.start()
try:
    acquired: bool = gate.acquire()
    assert acquired
    reply: list[tuple[str, int] | list[int]] = box.copy()
    assert child.ident is not None and child.native_id is not None
    print(reply, child.ident != threading.get_ident(), child.native_id != threading.get_native_id(), child.is_alive())
finally:
    go.set()
    child.join()
print(box[-1], child.is_alive())
