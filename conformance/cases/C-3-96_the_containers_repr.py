# clause: C-3-96
# spec: section 3
# status: P1
# source: Objects/listobject.c (list_repr, list_repr_impl), Objects/tupleobject.c (tuple_repr), Objects/dictobject.c
#         (anydict_repr_impl, frozendict_repr, dictview_repr), Objects/setobject.c (set_repr_lock_held), Objects/object.c
#         (Py_ReprEnter, Py_ReprLeave), Objects/unicode_writer.c (PyUnicodeWriter_WriteRepr)
"""The containers' repr in the order CPython's C makes it (the final round's A1). A container met again while its own repr
is being made shows as `[...]`, `(...)`, `{...}`, `set(...)`, `frozenset(...)` or `...`, and the guard is entered before an
empty dict or set is told apart, so one emptied by an item's repr and met again shows the guard's text. A set's items are
taken as they are when its repr starts and shown through a list's repr; a list's length is read again at each item and a
dict is walked as it is at each step. A subclass's own `__len__` and `__iter__` are not asked; a set's and a frozendict's
subclass shows its name. An item whose repr raises leaves no container behind in the guard. A nesting 20 000 deep is shown
whole."""
from collections.abc import Callable


def show(label: str, f: Callable[[], object]) -> None:
    try:
        print(label, f())
    except Exception as e:  # noqa: BLE001  # the row shows what any raise is
        print(label, type(e).__name__)


# ---- met again
loop: list[object] = [1]
loop.append(loop)
show("a list in itself", lambda: repr(loop))
d: dict[object, object] = {}
d["self"] = d
show("a dict in itself", lambda: repr(d))


class Box:
    def __init__(self) -> None:
        self.held: object = None

    def __repr__(self) -> str:
        return "Box(" + repr(self.held) + ")"


box = Box()
cycle = (box, 2)
box.held = cycle
show("a tuple through an object", lambda: repr(cycle))
values: dict[str, object] = {}
values["v"] = values.values()
show("a view of its own dict", lambda: repr(values))
items: dict[str, object] = {}
items["i"] = items.items()
show("an items view of its own dict", lambda: repr(items))
fd = frozendict({"a": box})
box.held = fd
show("a frozendict through an object", lambda: repr(fd))
fs_box = Box()
fs = frozenset({fs_box})
fs_box.held = fs
show("a frozenset through an object", lambda: repr(fs))

# ---- emptied by an item's repr and met again
emptied: dict[object, object] = {}


class Clears:
    def __init__(self, target: dict[object, object] | set[object]) -> None:
        self.target = target

    def __repr__(self) -> str:
        self.target.clear()
        return "cleared " + repr(self.target)

    def __hash__(self) -> int:
        return 7


emptied["k"] = Clears(emptied)
show("a dict emptied by its value's repr", lambda: repr(emptied))
s: set[object] = set()
s.add(Clears(s))
s.add(1)
show("a set emptied by an item's repr", lambda: sorted(repr(s).split(", ")))
show("and the set after", lambda: repr(s))


# ---- changed while shown
class Pops:
    def __init__(self, target: list[object]) -> None:
        self.target = target

    def __repr__(self) -> str:
        self.target.pop()
        return "popped"


shrinking: list[object] = []
shrinking.extend([Pops(shrinking), 2, 3])
show("a list shortened by an item's repr", lambda: repr(shrinking))


class Grows:
    def __init__(self, target: list[object]) -> None:
        self.target = target

    def __repr__(self) -> str:
        if len(self.target) < 4:
            self.target.append(len(self.target))
        return "grew"


growing: list[object] = []
growing.append(Grows(growing))
show("a list lengthened by an item's repr", lambda: repr(growing))


class Adds:
    def __init__(self, target: dict[object, object]) -> None:
        self.target = target

    def __repr__(self) -> str:
        if len(self.target) < 3:
            self.target[len(self.target)] = "added"
        return "adds"


added: dict[object, object] = {}
added["a"] = Adds(added)
show("a dict an entry's repr adds to", lambda: repr(added))


class AddsToSet:
    def __init__(self, target: set[object]) -> None:
        self.target = target

    def __repr__(self) -> str:
        self.target.add("late")
        return "adds"


grown: set[object] = set()
grown.add(AddsToSet(grown))
show("a set an item's repr adds to", lambda: repr(grown))
show("and the set after", lambda: sorted(repr(x) for x in grown))


# ---- what a subclass says is not asked
class Long(list[int]):
    def __len__(self) -> int:
        return 99

    def __iter__(self):  # type: ignore[no-untyped-def]  # a generator of nothing
        return iter(())


class Named(set[int]):
    pass


class FrozenNamed(frozenset[int]):
    pass


class FdNamed(frozendict[str, int]):
    pass


class DictNamed(dict[str, int]):
    pass


show("a list subclass with its own __len__ and __iter__", lambda: repr(Long([1, 2])))
show("set and frozenset subclasses", lambda: (repr(Named({1})), repr(Named()), repr(FrozenNamed({2})), repr(FrozenNamed())))
show("frozendict and dict subclasses", lambda: (repr(FdNamed(a=1)), repr(FdNamed()), repr(DictNamed(a=1)), repr(frozendict())))


class Shown(int):
    def __repr__(self) -> str:
        return "Shown!"


show("ints, a bool and an int subclass", lambda: repr([1, 2**70, True, Shown(3), -0]))


# ---- an item whose repr raises
class Fails:
    def __repr__(self) -> str:
        raise ValueError("no")


bad: list[object] = [Fails()]
nest = [bad, (bad,), {"k": bad}, {frozenset({Fails()})}]
for container in nest:
    show("a raising item in " + type(container).__name__, lambda: repr(container))  # noqa: B023  # called at once
bad[0] = "fine"
show("and the same list after", lambda: repr(nest[:3]))


class NotText:
    def __repr__(self) -> str:
        return 5  # type: ignore[return-value]  # the row: a repr that is no str


show("an item whose repr is no str", lambda: repr([NotText()]))
show("the views of a dict", lambda: (repr({1: 2}.keys()), repr({1: 2}.values()), repr({1: 2}.items()), repr({}.items())))
show("the empty ones", lambda: (repr([]), repr(()), repr({}), repr(set()), repr(frozenset()), repr((1,))))


# ---- deep
def lists(depth: int) -> list[object]:
    out: list[object] = []
    for _ in range(depth):
        out = [out]
    return out


def dicts(depth: int) -> dict[int, object]:
    out: dict[int, object] = {}
    for _ in range(depth):
        out = {0: out}
    return out


def frozensets(depth: int) -> frozenset[object]:
    out: frozenset[object] = frozenset()
    for _ in range(depth):
        out = frozenset({out})
    return out


show("a list nested 20 000 deep", lambda: len(repr(lists(20_000))))
show("a dict nested 20 000 deep", lambda: len(repr(dicts(20_000))))
show("a frozenset nested 10 000 deep", lambda: len(repr(frozensets(10_000))))


# ---- the slot wrappers
pairs: list[tuple[type, object]] = [(list, 5), (set, frozenset()), (frozenset, {1}), (dict, frozendict()), (frozendict, {}),
                                     (tuple, [1]), (type({}.keys()), {}.values()), (type({}.items()), {})]
for owner, receiver in pairs:
    show(owner.__name__ + ".__repr__ of a " + type(receiver).__name__, lambda: owner.__repr__(receiver))  # type: ignore[call-arg]  # noqa: B023  # called at once
show("[].__repr__(1)", lambda: [].__repr__(1))  # type: ignore[call-arg]
show("().__repr__(x=1)", lambda: ().__repr__(x=1))  # type: ignore[call-arg]
show("what they are", lambda: (repr(list.__repr__), repr(frozenset.__repr__), repr(type({}.values()).__repr__), repr({}.__repr__)[:36]))
