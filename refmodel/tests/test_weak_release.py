"""A188-1. Resolving a weak reference and detaching it happen at different boundaries."""
from __future__ import annotations

import asyncio
import functools
import gc
import weakref
from typing import Any

from refmodel import collector
from refmodel import objects as O

type Events = list[tuple[str, bool, bool]]


def _python(base: type, cycle: bool, revive: bool) -> Events:
    events: Events = []
    saved: list[object] = []

    def observe(label: str) -> None:
        events.append((label, basic() is not None, other() is not None))

    def finalize(self: object) -> None:
        observe("del")
        if revive:
            saved.append(self)

    class Mark:
        def __init__(self, label: str) -> None:
            self.label = label

        def __del__(self) -> None:
            observe(self.label)

        def __call__(self) -> None:
            pass

        def get_debug(self) -> bool:
            return False

    slots = ("slot", "__dict__", "__weakref__") if base is object else ("slot",)
    cls = type("Child", (base,), {"__slots__": slots, "__del__": finalize})
    obj: Any
    if base is asyncio.Future:
        obj = cls(loop=Mark("field"))
    elif base is functools.partial:
        obj = cls(Mark("field"))
    else:
        obj = cls()
    obj.slot = Mark("slot")
    obj.attr = Mark("attr")
    basic = weakref.ref(obj)
    other = weakref.ref(obj, lambda _: observe("other"))
    callback = weakref.ref(obj, lambda _: observe("callback"))
    if cycle:
        obj.back = obj
    del obj
    if cycle:
        gc.collect()
    if saved:
        observe("saved")
        if cycle:
            delattr(saved[0], "back")
        saved.clear()
    assert callback() is None
    observe("end")
    return events


def _model(base: type, cycle: bool, revive: bool, heap: O.Heap) -> Events:
    events: Events = []
    rt = O.Runtime()

    def observe(label: str) -> None:
        events.append((label, basic() is not None, other() is not None))

    def finalize(self: O.RefObject) -> None:
        observe("del")
        if revive:
            O.incref(self)

    def mark(label: str) -> O.RefObject:
        return O.RefObject(O.RefClass(label, attrs={"__del__": lambda _: observe(label)}, heap=heap))

    attrs = {"__del__": finalize}
    if base is object:
        cls = O.RefClass("Child", slots=("slot", "__dict__", "__weakref__"), attrs=attrs, heap=heap)
    else:
        managed = base is asyncio.Future
        parent = O.RefClass("Base", slots=("field", "__dict__", "__weakref__"), hidden=("field",),
                            release=("__weakref__", "field", "__dict__"), release_managed_dict=managed,
                            dict_kind="inline" if managed else "plain", heap=heap)
        cls = O.RefClass("Child", (parent,), slots=("slot",), attrs=attrs, heap=heap)
    obj = O.RefObject(cls)
    O.incref(obj)
    if base is not object:
        rt.state_set(obj, "field", mark("field"))
    rt.setattr(obj, "slot", mark("slot"))
    rt.setattr(obj, "attr", mark("attr"))
    basic = O.weak_ref(obj)
    other = O.weak_ref(obj, lambda _: observe("other"))
    callback = O.weak_ref(obj, lambda _: observe("callback"))
    if cycle:
        rt.setattr(obj, "back", obj)
    O.decref(obj)
    if cycle:
        collector.collect(heap)
    if obj.alive:
        observe("saved")
        if cycle:
            rt.delattr(obj, "back")
        O.decref(obj)
    assert callback() is None
    observe("end")
    return events


def test_weak_release() -> None:
    saved = O.HEAP
    try:
        for base in (object, asyncio.Future, functools.partial):
            for cycle in (False, True):
                for revive in (False, True):
                    O.HEAP = O.Heap()
                    want = _python(base, cycle, revive)
                    got = _model(base, cycle, revive, O.HEAP)
                    if cycle:  # D-04: finalizers within an isolated graph may run in a different order.
                        assert sorted(got) == sorted(want), (base, cycle, revive)
                    else:
                        assert got == want, (base, cycle, revive)
    finally:
        O.HEAP = saved


def test_exporter_before_weaklist() -> None:
    events: list[tuple[str, bool]] = []

    class Exporter(bytearray):
        def __del__(self) -> None:
            events.append(("exporter", watcher() is None))

    view = memoryview(Exporter())
    watcher = weakref.ref(view, lambda r: events.append(("weak", r() is None)))
    del view
    expected = events.copy()
    events.clear()

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        def released(_: O.RefObject) -> None:
            events.append(("exporter", ref() is None))

        source = O.RefObject(O.RefClass("Exporter", attrs={"__del__": released}, heap=heap))
        model = O.view_new(O.buffer_classes(heap), source, False)
        O.incref(model)
        ref = O.weak_ref(model, lambda r: events.append(("weak", r() is None)))
        O.decref(model)
        assert events == expected
    finally:
        O.HEAP = saved


def test_one_dict_release() -> None:
    """The managed dict can be in the middle of the base's list (Task). Clear still uses that list."""
    events: list[str] = []

    class Counted(O.RefObject):
        def _release_dict(self) -> None:
            events.append("dict")
            super()._release_dict()

    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        rt = O.Runtime()
        field = O.RefClass("Field", attrs={"__del__": lambda _: events.append("field")}, heap=heap)
        base = O.RefClass("Base", slots=("a", "b", "__dict__", "__weakref__"), hidden=("a", "b"),
                          release=("__weakref__", "a", "__dict__", "b"), release_managed_dict=True, heap=heap)
        child = O.RefClass("Child", (base,), heap=heap)
        for cls in (base, child):
            for clear in (False, True):
                events.clear()
                obj = Counted(cls)
                O.incref(obj)
                rt.state_set(obj, "a", O.RefObject(field))
                rt.state_set(obj, "b", O.RefObject(field))
                if clear:
                    obj.gc_clear()
                else:
                    O.decref(obj)
                if clear or cls is base:
                    assert events == ["field", "dict", "field"]
                else:
                    assert events == ["dict", "field", "field"]
                if clear:
                    O.decref(obj)
    finally:
        O.HEAP = saved


if __name__ == "__main__":
    test_weak_release()
    test_exporter_before_weaklist()
    test_one_dict_release()
