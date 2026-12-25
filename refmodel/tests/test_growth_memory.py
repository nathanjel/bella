"""A failed insertion leaves the caller's counts alone (RL-1356)."""
from __future__ import annotations

from typing import SupportsIndex

import pytest

from refmodel import objects
from refmodel.objects import RefClass, RefDict, RefModule, RefObject, RefWeak, decref, incref, weak_ref


class Full(RefDict):
    def __setitem__(self, key: object, value: object) -> None:
        raise MemoryError


@pytest.mark.parametrize("payload", [False, True])
def test_growth(payload: bool) -> None:
    target, key, value = Full(), RefDict(), RefDict()
    incref(key)
    incref(value)
    with pytest.raises(MemoryError):
        if payload:
            target.put(key, value)
        else:
            target.store("key", value)
    assert not target and key.refs == value.refs == 1
    decref(key)
    decref(value)


@pytest.mark.parametrize("view", [False, True])
def test_class_growth(view: bool) -> None:
    cls = RefClass("C")
    if view:
        cls.dict_view = Full()
    else:
        cls.attrs = Full()
    value = RefDict()
    incref(value)
    with pytest.raises(MemoryError):
        cls.set_attr("x", value)
    assert "x" not in cls.attrs and value.refs == 1
    decref(value)


def test_weak_growth() -> None:
    class FullList(list[RefWeak]):
        def insert(self, index: SupportsIndex, value: RefWeak, /) -> None:
            raise MemoryError

    cls = RefClass("C")
    cls.weakrefs = FullList()
    before = len(cls.heap.gc.tracked)
    with pytest.raises(MemoryError):
        weak_ref(cls)
    assert len(cls.heap.gc.tracked) == before


@pytest.mark.parametrize("lookup", ["hash", "eq"])
@pytest.mark.parametrize("fail", [False, True])
def test_borrowed_key_during_host_assignment(lookup: str, fail: bool) -> None:
    owner = RefDict()

    class Key(RefDict):
        calls = 0

        def drop(self) -> None:
            self.calls += 1
            if self.calls == 2:
                owner.delete("k")
                if fail:
                    raise MemoryError

        def __hash__(self) -> int:  # type: ignore[override]
            if lookup == "hash":
                self.drop()
            return 2

        def __eq__(self, other: object) -> bool:
            if lookup == "eq":
                self.drop()
            return self is other

    key, target = Key(), RefDict()
    owner.store("k", key)
    if lookup == "eq":
        target.put(2, 0)  # collision with key
    if fail:
        with pytest.raises(MemoryError):
            target.put(owner["k"], 5)
        assert not owner and len(target) == int(lookup == "eq")
    else:
        target.put(owner["k"], 5)
        assert not owner and key.alive and key.refs == 1
        stored, _ = target.popitem_()
        assert stored is key
        decref(stored)
    assert not key.alive


def test_instance_growth() -> None:
    class Field(str):
        def __hash__(self) -> int:
            raise MemoryError

    cls = RefClass("C")
    cls.slot_fields = (Field("x"),)
    before = cls.refs, cls.keys_left
    with pytest.raises(MemoryError):
        RefObject(cls)
    assert (cls.refs, cls.keys_left) == before


def test_module_registration(monkeypatch: pytest.MonkeyPatch) -> None:
    namespaces: list[RefDict] = []
    heap = objects.HEAP                # the heap in force now: another test module may have replaced the one this file was collected with
    link = heap.gc.link

    def register(obj: object) -> None:
        if isinstance(obj, RefModule):
            assert obj.namespace is not None
            namespaces.append(obj.namespace)
            raise MemoryError
        link(obj)

    monkeypatch.setattr(heap.gc, "link", register)
    with pytest.raises(MemoryError):
        RefModule("m")
    namespace, = namespaces
    assert namespace.refs == 0 and not namespace.alive and not heap.gc.is_tracked(namespace)
