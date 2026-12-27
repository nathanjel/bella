"""The point at which subtype_dealloc gives up a built-in base's dict (A186-7)."""
from __future__ import annotations

import asyncio
import functools
import weakref

from refmodel import objects as O


def _cpython(base: type, shape: str) -> list[str]:
    events: list[str] = []

    class Field:
        def __init__(self, label: str) -> None:
            self.label = label

        def __del__(self) -> None:
            events.append(self.label)

        def __call__(self) -> None:
            pass

        def get_debug(self) -> bool:
            return False

    cls = base if shape == "exact" else type("Child", (base,), {"__slots__": ("slot",)} if shape == "slots" else {})
    obj = cls(loop=Field("field")) if base is asyncio.Future else cls(Field("field"))
    obj.attr = Field("attr")
    if shape == "slots":
        obj.slot = Field("slot")
    watcher = weakref.ref(obj, lambda _: events.append("weak"))
    del obj
    assert watcher() is None
    return events


def _model(managed: bool, shape: str) -> list[str]:
    saved = O.HEAP
    heap = O.HEAP = O.Heap()
    try:
        rt = O.Runtime()
        field = O.RefClass("Field", heap=heap)
        base = O.RefClass("Base", slots=("field", "__dict__", "__weakref__"), hidden=("field",),
                          release=("__weakref__", "field", "__dict__"), release_managed_dict=managed,
                          dict_kind="inline" if managed else "plain", heap=heap)
        cls = base if shape == "exact" else O.RefClass("Child", (base,), slots=("slot",) if shape == "slots" else None, heap=heap)
        obj = O.RefObject(cls)
        O.incref(obj)
        rt.state_set(obj, "field", O.RefObject(field, tag="field"))
        rt.setattr(obj, "attr", O.RefObject(field, tag="attr"))
        if shape == "slots":
            rt.setattr(obj, "slot", O.RefObject(field, tag="slot"))
        watcher = O.weak_ref(obj, lambda _: heap.deaths.append("weak"))
        O.decref(obj)
        assert watcher() is None
        return list(heap.deaths)
    finally:
        O.HEAP = saved


def test_inherited_dict_release() -> None:
    for base in (asyncio.Future, functools.partial):
        managed = bool(base.__flags__ & (1 << 4))
        for shape in ("exact", "plain", "slots"):
            assert _model(managed, shape) == _cpython(base, shape), (base, shape)


if __name__ == "__main__":
    test_inherited_dict_release()
