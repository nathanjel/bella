# clause: C-9-31
# spec: section 9 (Finalisation and resources)
# status: P2+
# source: Last acyclic release, synchronous finalisation and weak reference callbacks
"""The worker deleting the only list entry runs the entire disposal before continuing."""
import threading
import weakref

order: list[str | tuple[str, bool] | tuple[str, bool, bool]] = []


class Marker:
    def __del__(self) -> None:
        order.append(("del", threading.current_thread() is child))


def older(ref: weakref.ReferenceType[Marker]) -> None:
    order.append(("older", threading.current_thread() is child, ref() is None))


def newer(ref: weakref.ReferenceType[Marker]) -> None:
    order.append(("newer", threading.current_thread() is child, ref() is None))


def run() -> None:
    order.append("before")
    del sole[0]
    order.append("successor")
    order.append(("after", plain() is None))


sole: list[Marker] = [Marker()]
plain: weakref.ReferenceType[Marker] = weakref.ref(sole[0])
first: weakref.ReferenceType[Marker] = weakref.ref(sole[0], older)
second: weakref.ReferenceType[Marker] = weakref.ref(sole[0], newer)
child: threading.Thread = threading.Thread(target=run)
child.start()
child.join()
print(order, child.is_alive())
