# clause: C-3-116
# spec: section 3
# status: P1
# source: Objects/typeobject.c (slot_mp_ass_subscript, update_one_slot), Objects/abstract.c (PyObject_SetItem, PyObject_DelItem);
#         review A75, RL-1268
"""A class with `__setitem__` and no `__delitem__`, or the reverse. The two share one slot, so the class has it, and the
operation whose method is missing asks for that method: an AttributeError, with the key not looked at (its `__index__` does
not run). A class with neither has no such slot, and there an index is converted first and the TypeError follows (C-3-114).
What counts is what the class has when the operation runs: the methods found on the class and its bases, never an instance's
own attribute, and a method added to the class or taken from it later."""
import operator
from collections.abc import MutableMapping
from typing import Protocol, cast


class Mutable(Protocol):
    def __setitem__(self, key: object, value: object) -> None: ...
    def __delitem__(self, key: object) -> None: ...


class Index:
    def __init__(self) -> None:
        self.calls = 0

    def __index__(self) -> int:
        self.calls += 1
        return 1


class Neither:
    pass


class Writing:
    def __setitem__(self, key: object, value: object) -> None:
        print("    write", type(key).__name__, value)


class Removing:
    def __delitem__(self, key: object) -> None:
        print("    remove", type(key).__name__)


class Both(Writing, Removing):
    pass


class WritingChild(Writing):
    pass


class RemovingChild(Removing):
    pass


class Reading:
    def __getitem__(self, key: object) -> object:
        return key

    def __len__(self) -> int:
        return 3


class WritingTuple(tuple[int, ...]):
    def __setitem__(self, key: object, value: object) -> None:
        print("    write", type(key).__name__, value)


class RemovingList(list[int]):
    def __delitem__(self, key: object) -> None:      # a list's own __setitem__ is still there
        print("    remove", type(key).__name__)


class NoRemoving:
    __delitem__ = None

    def __setitem__(self, key: object, value: object) -> None:
        print("    write", type(key).__name__, value)


class NoWriting:
    __setitem__ = None


def give(target: object, name: str, value: object) -> None:
    setattr(target, name, value)


def attempt(target: object, key: object, how: str) -> str:
    o = cast(Mutable, target)
    try:
        if how == "store":
            o[key] = 77
        elif how == "delete":
            del o[key]
        elif how == "setitem":
            operator.setitem(cast(MutableMapping[object, object], target), key, 77)
        else:
            operator.delitem(cast(MutableMapping[object, object], target), key)
    except Exception as error:
        return type(error).__name__
    return "done"


def rows(label: str, target: object) -> None:
    for how in ("store", "delete", "setitem", "delitem"):
        results = []
        for kind in ("int", "str", "slice", "index"):
            index = Index()
            key: object = {"int": 1, "str": "k", "slice": slice(0, 1), "index": index}[kind]
            results.append(f"{kind}={attempt(target, key, how)}/{index.calls}")
        print(" ", label, how, *results)


def main() -> None:
    print("each class:")
    for cls in (Neither, Writing, Removing, Both, WritingChild, RemovingChild, Reading, NoRemoving, NoWriting):
        rows(cls.__name__, cls())
    rows("WritingTuple", WritingTuple((1, 2, 3)))
    removing_list = RemovingList([1, 2, 3])
    rows("RemovingList", removing_list)
    print("  list", list(removing_list))

    print("an instance's own attribute is not the class's:")
    writing = Writing()
    give(writing, "__delitem__", lambda key: print("    never"))
    rows("Writing+own", writing)

    print("a method added to the class, and taken from it:")

    def remove(self: object, key: object) -> None:
        print("    added remove", type(key).__name__)

    give(Writing, "__delitem__", remove)
    rows("Writing+remove", Writing())
    delattr(Writing, "__delitem__")
    rows("Writing again", Writing())
    delattr(Writing, "__setitem__")
    rows("Writing bare", Writing())
    give(Neither, "__delitem__", remove)
    rows("Neither+remove", Neither())
    delattr(Neither, "__delitem__")
    rows("Neither again", Neither())


main()
